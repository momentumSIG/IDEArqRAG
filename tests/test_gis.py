"""Unit tests for the first GIS slice: gazetteer + distance.

No network, no geopandas, no model load. Runnable with pytest when available
or, because pytest is not installed in env_rag, directly with plain Python:

    python tests/test_gis.py

The fixture database mirrors the GeoNames rows for Jaén (city and province)
and Úbeda, so the Q1 case is deterministic.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import sqlite3
import sys
import tempfile
import zipfile

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)
_SCRIPTS = os.path.join(_REPO_ROOT, "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import build_gazetteer
from src.gis import cli
from src.gis.distance import haversine_km
from src.gis.gazetteer import Gazetteer, fold

# Q1: Eras del Alcázar, from data/ingesta/geojson/c14_v2.geojson
SITE_LAT, SITE_LON = 38.010115119339105, -3.364525258986248
# IGN API-Features (NGBE núcleo de población), Jaén city, 2026-10-26
JAEN_LAT, JAEN_LON = 37.7645763, -3.790869297
EXPECTED_KM = 46.32

SCHEMA = (
    "CREATE TABLE places ("
    "id INTEGER PRIMARY KEY, name TEXT, ascii TEXT, alts TEXT, "
    "lat REAL, lon REAL, fclass TEXT, fcode TEXT, admin1 TEXT, "
    "population INTEGER, norm_name TEXT, norm_ascii TEXT)"
)


def _row(gid, name, ascii_name, lat, lon, fclass, fcode, pop, admin1="51"):
    return (
        gid, name, ascii_name, "", lat, lon, fclass, fcode, admin1, pop,
        fold(name), fold(ascii_name),
    )


def _make_db(path: str) -> None:
    con = sqlite3.connect(path)
    con.execute(SCHEMA)
    con.executemany(
        "INSERT INTO places VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        [
            _row(1, "Jaén", "Jaen", JAEN_LAT, JAEN_LON, "P", "PPLA2", 113457),
            _row(2, "Jaén", "Jaen", 37.825850, -3.733160, "A", "ADM3", 116731),
            _row(3, "Úbeda", "Ubeda", 38.013, -3.370, "P", "PPLA3", 34000),
        ],
    )
    con.commit()
    con.close()


@contextlib.contextmanager
def _temp_db():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "gazetteer.db")
        _make_db(path)
        yield path


def test_resolve_jaen_returns_city_and_province():
    with _temp_db() as db:
        places = Gazetteer(db).resolve("Jaén")
    assert len(places) == 2
    assert {p.fclass for p in places} == {"P", "A"}


def test_resolve_city_picks_the_populated_place():
    with _temp_db() as db:
        city = Gazetteer(db).resolve_city("Jaén")
    assert city is not None
    assert city.fclass == "P"
    assert city.fcode == "PPLA2"
    assert abs(city.lat - JAEN_LAT) < 1e-6
    assert abs(city.lon - JAEN_LON) < 1e-6


def test_q1_distance_matches_the_known_value():
    with _temp_db() as db:
        city = Gazetteer(db).resolve_city("Jaén")
    assert city is not None
    km = haversine_km(city.lat, city.lon, SITE_LAT, SITE_LON)
    assert abs(km - EXPECTED_KM) < 0.05, "Q1 distance drifted: %.4f" % km


def test_unknown_place_returns_empty():
    with _temp_db() as db:
        gaz = Gazetteer(db)
        assert gaz.resolve("NoExiste") == []
        assert gaz.resolve_city("NoExiste") is None


def test_cli_distance_json():
    with _temp_db() as db:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = cli.main(
                ["--db", db, "distance", "Jaén",
                 "--to", "%.15f,%.15f" % (SITE_LAT, SITE_LON), "--json"]
            )
    assert rc == 0
    payload = json.loads(out.getvalue())
    assert payload["from"]["name"] == "Jaén"
    assert payload["method"] == "haversine"
    assert payload["km"] == EXPECTED_KM


def test_build_gazetteer_parses_the_dump_without_network():
    header = ["1", "Jaén", "Jaen", "", str(JAEN_LAT), str(JAEN_LON), "P", "PPLA",
              "ES", "", "51", "", "", "", "113457", "", "", "", "2026-10-23"]
    province = ["2", "Jaén", "Jaen", "", "37.825850", "-3.733160", "A", "ADM3",
                "ES", "", "51", "", "", "", "116731", "", "", "", "2026-10-23"]
    spot = ["3", "Cortijo", "Cortijo", "", "37.0", "-3.0", "S", "FRM",
            "ES", "", "51", "", "", "", "0", "", "", "", "2026-10-23"]
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = os.path.join(tmp, "ES.zip")
        db_path = os.path.join(tmp, "gazetteer.db")
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("ES.txt", "\n".join("\t".join(r) for r in (header, province, spot)))
        rows = build_gazetteer.build_geonames(zip_path, db_path)
        assert rows == 2  # the spot (fclass S) is skipped
        con = sqlite3.connect(db_path)
        names = {row[0] for row in con.execute("SELECT name FROM places")}
        con.close()
    assert names == {"Jaén"}


def test_ign_name_variants_and_population_codes():
    assert build_gazetteer._variants("Alacant/Alicante") == ["Alacant", "Alicante"]
    assert build_gazetteer._fcode(107056) == "PPLA"
    assert build_gazetteer._fcode(34000) == "PPLA2"
    assert build_gazetteer._fcode(1500) == "PPLA3"
    assert build_gazetteer._fcode(200) == "PPL"


def _run_all() -> int:
    tests = [obj for name, obj in sorted(globals().items())
             if name.startswith("test_") and callable(obj)]
    failures = []
    for test in tests:
        try:
            test()
            print("PASS %s" % test.__name__)
        except Exception as exc:  # noqa: BLE001 - plain runner
            print("FAIL %s -> %r" % (test.__name__, exc))
            failures.append(test.__name__)
    print("\n%d/%d tests passed" % (len(tests) - len(failures), len(tests)))
    if failures:
        print("failures: %s" % ", ".join(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(_run_all())
