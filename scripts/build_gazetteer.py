"""Build the local gazetteer.

Default source: the IGN API-Features (NGBE / Núcleos de población), CC BY 4.0.
Fallback source: the GeoNames Spain dump, CC BY 4.0 (kept for offline/backup).

The runtime never downloads: this script is the only step that touches the
network. It writes a small SQLite database under ``data/geo/cache/``.

Usage (from the repository root):

    python scripts/build_gazetteer.py                 # IGN API (default)
    python scripts/build_gazetteer.py --source geonames
    python scripts/build_gazetteer.py --force
    python scripts/build_gazetteer.py --out /tmp/g.db
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sqlite3
import ssl
import sys
import unicodedata
import urllib.parse
import urllib.request
import zipfile
from datetime import date

try:
    import certifi
except ImportError:  # pragma: no cover
    certifi = None

IGN_API = "https://api-features.ign.es"
IGN_LICENSE = "CC BY 4.0 ign.es"
GEONAMES_URL = "https://download.geonames.org/export/dump/ES.zip"
GEONAMES_LICENSE = "CC BY 4.0 (GeoNames)"
USER_AGENT = "idearq-rag-gis/0.2"

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CACHE = os.path.join(_REPO_ROOT, "data", "geo", "cache")
DEFAULT_DB = os.path.join(DEFAULT_CACHE, "gazetteer.db")

SCHEMA = (
    "CREATE TABLE places ("
    "id INTEGER PRIMARY KEY, name TEXT, ascii TEXT, alts TEXT, "
    "lat REAL, lon REAL, fclass TEXT, fcode TEXT, admin1 TEXT, "
    "population INTEGER, norm_name TEXT, norm_ascii TEXT)"
)


def fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)
    ).lower().strip()


def _http_json(path: str, params: dict) -> dict:
    url = IGN_API + path + "?" + urllib.parse.urlencode(params)
    context = ssl.create_default_context(cafile=certifi.where() if certifi else None)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=180, context=context) as resp:
        return json.load(resp)


def _ign_provinces() -> dict:
    """Map INE province code ("23") -> IGN province name ("Jaén")."""
    data = _http_json("/collections/administrativeunit/items", {
        "f": "json", "skipGeometry": "true",
        "nationallevelname": "Provincia", "limit": "100",
    })
    out = {}
    for feature in data.get("features", []):
        props = feature.get("properties") or {}
        name = (props.get("nameunit") or "").strip()
        code = str(props.get("nationalcode") or "")
        if not name or name.startswith("Territorios no asociados"):
            continue
        if len(code) >= 6:
            out[code[4:6]] = name
    return out


def _ign_nuclei() -> list:
    """Download every population nucleus, properties only (no geometry)."""
    rows = []
    limit = 10000
    offset = 0
    while True:
        data = _http_json("/collections/nuc/items", {
            "f": "json", "skipGeometry": "true",
            "limit": str(limit), "offset": str(offset),
        })
        features = data.get("features") or []
        rows.extend(feature.get("properties") or {} for feature in features)
        matched = int(data.get("numberMatched") or 0)
        offset += len(features)
        print("  IGN nuc: %d/%d" % (offset, matched))
        if not features or offset >= matched:
            break
    return rows


def _variants(name: str) -> list:
    """Split bilingual names like 'Alacant/Alicante' into searchable variants."""
    parts = [p.strip() for p in re.split(r"/", name) if p.strip()]
    out = []
    for part in parts:
        if part not in out:
            out.append(part)
    return out or [name]


def _fcode(population: int) -> str:
    if population >= 100000:
        return "PPLA"
    if population >= 10000:
        return "PPLA2"
    if population >= 1000:
        return "PPLA3"
    return "PPL"


def _new_db(path: str) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        os.remove(path)
    con = sqlite3.connect(path)
    con.execute(SCHEMA)
    return con


def _finish_db(con: sqlite3.Connection) -> None:
    con.execute("CREATE INDEX idx_places_norm ON places(norm_name)")
    con.execute("CREATE INDEX idx_places_norm_ascii ON places(norm_ascii)")
    con.commit()
    con.close()


def _write_manifest(path: str, manifest: dict) -> None:
    with open(os.path.join(os.path.dirname(path), "gazetteer.manifest.json"),
              "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)


def build_ign(db_path: str) -> int:
    """IGN API-Features: NGBE population nuclei + province names."""
    provinces = _ign_provinces()
    nuclei = _ign_nuclei()
    con = _new_db(db_path)
    inserted = 0

    # Province reference rows: use the province capital's nucleus coordinates.
    # This lets `resolve "Jaén"` show both the city (P) and the province (A).
    capitals = {}
    for props in nuclei:
        cpro = int(props.get("cpro") or 0)
        if not cpro:
            continue
        population = int(props.get("habitantes") or 0)
        is_capital = str(props.get("capital") or "000000") != "000000"
        score = (1 if is_capital else 0, population)
        if cpro not in capitals or score > capitals[cpro][0]:
            capitals[cpro] = (score, props)
    for code, province_name in sorted(provinces.items()):
        entry = capitals.get(int(code))
        if not entry:
            continue
        props = entry[1]
        lat, lon = props.get("latitud"), props.get("longitud")
        if lat is None or lon is None:
            continue
        for variant in _variants(province_name):
            inserted += 1
            con.execute(
                "INSERT INTO places VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (inserted, variant, variant, province_name, float(lat), float(lon),
                 "A", "ADM3", province_name, 0, fold(variant), fold(variant)),
            )

    for props in nuclei:
        name = (props.get("nombre") or "").strip()
        lat, lon = props.get("latitud"), props.get("longitud")
        if not name or lat is None or lon is None:
            continue
        if name.startswith("Territorios no asociados"):
            continue
        population = int(props.get("habitantes") or 0)
        cpro = int(props.get("cpro") or 0)
        admin1 = provinces.get("%02d" % cpro, "")
        fcode = _fcode(population)
        variants = _variants(name)
        alts = "|".join(variants)
        for variant in variants:
            inserted += 1
            con.execute(
                "INSERT INTO places VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (inserted, variant, variant, alts, float(lat), float(lon),
                 "P", fcode, admin1, population, fold(variant), fold(variant)),
            )
    _finish_db(con)
    _write_manifest(db_path, {
        "source": IGN_API,
        "dataset": "IGN API-Features: NGBE núcleos de población + unidades administrativas",
        "license": IGN_LICENSE,
        "downloaded": date.today().isoformat(),
        "features": inserted,
        "crs": "EPSG:4258",
        "notes": "One row per bilingual variant; population from INE habitantes.",
    })
    return inserted


def _download_geonames(url: str, dest: str) -> None:
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as resp, open(tmp, "wb") as fh:
        while True:
            chunk = resp.read(1024 * 256)
            if not chunk:
                break
            fh.write(chunk)
    os.replace(tmp, dest)


def build_geonames(zip_path: str, db_path: str) -> int:
    con = _new_db(db_path)
    rows = 0
    with zipfile.ZipFile(zip_path) as zf, zf.open("ES.txt") as raw:
        reader = csv.reader((line.decode("utf-8") for line in raw), delimiter="\t")
        for line in reader:
            if len(line) < 19:
                continue
            gid, name, ascii_name, alts, lat, lon, fclass, fcode = line[:8]
            if fclass not in ("P", "A"):
                continue
            try:
                pop = int(line[14] or 0)
            except ValueError:
                pop = 0
            con.execute(
                "INSERT INTO places VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (int(gid), name, ascii_name, alts, float(lat), float(lon),
                 fclass, fcode, line[10], pop, fold(name), fold(ascii_name)),
            )
            rows += 1
    _finish_db(con)
    _write_manifest(db_path, {
        "source": GEONAMES_URL,
        "dataset": "GeoNames ES dump",
        "license": GEONAMES_LICENSE,
        "downloaded": date.today().isoformat(),
        "features": rows,
        "crs": "EPSG:4326",
    })
    return rows


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=("ign", "geonames"), default="ign")
    parser.add_argument("--out", default=DEFAULT_DB)
    parser.add_argument("--zip", default=os.path.join(DEFAULT_CACHE, "ES.zip"))
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    if os.path.exists(args.out) and not args.force:
        print("gazetteer already exists: %s (use --force to rebuild)" % args.out)
        return 0

    if args.source == "ign":
        print("building gazetteer from the IGN API (%s)" % IGN_API)
        rows = build_ign(args.out)
        print("wrote %s (%d place variants)" % (args.out, rows))
        print("source: %s | license: %s" % (IGN_API, IGN_LICENSE))
    else:
        if args.force or not os.path.exists(args.zip):
            print("downloading %s" % GEONAMES_URL)
            _download_geonames(GEONAMES_URL, args.zip)
        rows = build_geonames(args.zip, args.out)
        print("wrote %s (%d places)" % (args.out, rows))
        print("source: %s | license: %s" % (GEONAMES_URL, GEONAMES_LICENSE))
    return 0


if __name__ == "__main__":
    sys.exit(main())
