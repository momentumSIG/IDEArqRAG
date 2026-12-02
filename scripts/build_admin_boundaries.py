"""Build the province boundary cache for `geo join-admin`.

Source: Eurostat GISCO NUTS 2024, level 3 (1:1M GeoJSON). NUTS3 matches
Spanish provinces, except that Baleares and Canarias are split by island; this
script aggregates them back to the province:

- ES531/ES532/ES533 -> Illes Balears
- ES704/ES705/ES708 -> Las Palmas
- ES703/ES706/ES707/ES709 -> Santa Cruz de Tenerife
- ES630 -> Ceuta, ES640 -> Melilla

The IGN INSPIRE WFS was the first choice, but its `au:AdministrativeUnit`
page/level model returns a mixed set (municipalities, communities, country)
and misses several provinces when filtered; it is kept as a future refinement.
The GISCO layer is complete, versioned and small enough to cache.

Usage (from the repository root, with env_gis):

    env_gis/bin/python scripts/build_admin_boundaries.py
    env_gis/bin/python scripts/build_admin_boundaries.py --force

License: Eurostat GISCO data, free reuse with attribution (© European Union).
The cache is gitignored.
"""
from __future__ import annotations

import argparse
import json
import os
import ssl
import sys
import urllib.request
from datetime import date

import geopandas as gpd

try:
    import certifi
except ImportError:  # pragma: no cover
    certifi = None

NUTS3_URL = (
    "https://gisco-services.ec.europa.eu/distribution/v2/nuts/geojson/"
    "NUTS_RG_01M_2024_4326_LEVL_3.geojson"
)
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CACHE = os.path.join(_REPO_ROOT, "data", "geo", "cache")
DEFAULT_GEOJSON = os.path.join(DEFAULT_CACHE, "nuts3_2024.geojson")
DEFAULT_GPKG = os.path.join(DEFAULT_CACHE, "provincias.gpkg")

_ISLAND_TO_PROVINCE = {
    "ES531": "Illes Balears", "ES532": "Illes Balears", "ES533": "Illes Balears",
    "ES704": "Las Palmas", "ES705": "Las Palmas", "ES708": "Las Palmas",
    "ES703": "Santa Cruz de Tenerife", "ES706": "Santa Cruz de Tenerife",
    "ES707": "Santa Cruz de Tenerife", "ES709": "Santa Cruz de Tenerife",
    "ES630": "Ceuta", "ES640": "Melilla",
}


def _download(url: str, dest: str) -> None:
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    context = ssl.create_default_context(cafile=certifi.where() if certifi else None)
    tmp = dest + ".part"
    with urllib.request.urlopen(url, timeout=120, context=context) as resp, \
            open(tmp, "wb") as fh:
        while True:
            chunk = resp.read(1024 * 256)
            if not chunk:
                break
            fh.write(chunk)
    os.replace(tmp, dest)


def build(geojson_path: str, gpkg_path: str) -> dict:
    gdf = gpd.read_file(geojson_path)
    gdf = gdf[gdf["CNTR_CODE"] == "ES"].copy()
    if gdf.empty:
        raise ValueError("no Spanish NUTS3 features found")
    gdf["province_name"] = gdf.apply(
        lambda row: _ISLAND_TO_PROVINCE.get(row["NUTS_ID"], row["NUTS_NAME"]),
        axis=1,
    )
    provinces = gdf[["province_name", "NUTS_ID", "geometry"]].dissolve(
        by="province_name", as_index=False
    )
    provinces["nuts_ids"] = gdf.groupby("province_name")["NUTS_ID"].apply(
        lambda s: ",".join(sorted(s))
    ).reindex(provinces["province_name"]).values
    provinces = provinces.to_crs("EPSG:4258")
    os.makedirs(os.path.dirname(gpkg_path), exist_ok=True)
    if os.path.exists(gpkg_path):
        os.remove(gpkg_path)
    provinces.to_file(gpkg_path, layer="provincias", driver="GPKG")
    manifest = {
        "source": NUTS3_URL,
        "dataset": "Eurostat GISCO NUTS 2024, LEVL_3, 1:1M",
        "license": "Eurostat GISCO; free reuse with attribution (© European Union)",
        "downloaded": date.today().isoformat(),
        "crs": str(provinces.crs),
        "features": int(len(provinces)),
        "island_mapping": _ISLAND_TO_PROVINCE,
        "columns": ["province_name", "nuts_ids", "geometry"],
    }
    with open(os.path.join(os.path.dirname(gpkg_path), "provincias.manifest.json"),
              "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)
    return manifest


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--geojson", default=DEFAULT_GEOJSON)
    parser.add_argument("--out", default=DEFAULT_GPKG)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    if args.force or not os.path.exists(args.geojson):
        print("downloading %s" % NUTS3_URL)
        _download(NUTS3_URL, args.geojson)
    if os.path.exists(args.out) and not args.force:
        print("boundaries already exist: %s (use --force to rebuild)" % args.out)
        return 0
    manifest = build(args.geojson, args.out)
    print("wrote %s (%d provinces, %s)"
          % (args.out, manifest["features"], manifest["crs"]))
    print("source: %s" % manifest["source"])
    print("license: %s" % manifest["license"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
