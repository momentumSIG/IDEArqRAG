"""Unit tests for the optional geometry layer (buffers).

These tests need geopandas/shapely. They run in the dedicated ``env_gis``
environment; in ``env_rag`` (no geopandas) every test reports SKIP instead of
failing, so the stdlib slice stays runnable there.

    env_gis/bin/python tests/test_gis_geometry.py
"""
from __future__ import annotations

import contextlib
import io
import json
import math
import os
import sys
import tempfile

import pandas as pd

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

try:
    import geopandas as gpd
    from shapely.geometry import Point

    HAVE_GEO = True
except ImportError:  # pragma: no cover - the env_rag path
    HAVE_GEO = False

if HAVE_GEO:
    from src.gis import cli
    from src.gis.geometry import (
        buffer_layer,
        join_admin,
        metric_crs_for,
        nearest_layer,
        within_layer,
    )

# Q1 and the nearest known site, used as inside/outside probes.
JAEN_LAT, JAEN_LON = 37.769220, -3.790280
ERAS_LAT, ERAS_LON = 38.010115119339105, -3.364525258986248
MARROQUIES_LAT, MARROQUIES_LON = 37.78275, -3.78359


def _skip():
    return "SKIP"


def _point_layer(path: str) -> None:
    gdf = gpd.GeoDataFrame(
        {"name": ["Jaén"]},
        geometry=[Point(JAEN_LON, JAEN_LAT)],
        crs="EPSG:4326",
    )
    gdf.to_file(path, driver="GeoJSON")


def test_metric_crs_heuristic():
    if not HAVE_GEO:
        return _skip()
    assert metric_crs_for(-3.79, 37.77) == "EPSG:25830"   # Jaén
    assert metric_crs_for(2.17, 41.39) == "EPSG:25831"    # Barcelona
    assert metric_crs_for(-15.43, 28.12) == "EPSG:4083"   # Las Palmas


def test_buffer_10km_contains_marroquies_and_excludes_eras():
    if not HAVE_GEO:
        return _skip()
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "jaen.geojson")
        out = os.path.join(tmp, "jaen_10km.geojson")
        _point_layer(src)
        result = buffer_layer(src, out, 10_000)
        buffered = gpd.read_file(out)
    assert result["metric_crs"] == "EPSG:25830"
    assert result["input_features"] == 1
    assert result["output_features"] == 1
    geom = buffered.geometry.iloc[0]
    assert geom.contains(Point(MARROQUIES_LON, MARROQUIES_LAT))
    assert not geom.contains(Point(ERAS_LON, ERAS_LAT))


def test_buffer_area_is_about_pi_r_squared():
    if not HAVE_GEO:
        return _skip()
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "jaen.geojson")
        out = os.path.join(tmp, "jaen_10km.geojson")
        _point_layer(src)
        buffer_layer(src, out, 10_000)
        projected = gpd.read_file(out).to_crs("EPSG:25830")
    area = projected.geometry.iloc[0].area
    expected = math.pi * 10_000 ** 2
    assert abs(area - expected) / expected < 0.01


def test_dissolve_unions_every_buffer():
    if not HAVE_GEO:
        return _skip()
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "two.geojson")
        out = os.path.join(tmp, "two_dissolved.geojson")
        gdf = gpd.GeoDataFrame(
            {"name": ["Jaén", "Úbeda"]},
            geometry=[Point(JAEN_LON, JAEN_LAT), Point(-3.37, 38.013)],
            crs="EPSG:4326",
        )
        gdf.to_file(src, driver="GeoJSON")
        result = buffer_layer(src, out, 5_000, dissolve=True)
        buffered = gpd.read_file(out)
    assert result["input_features"] == 2
    assert result["output_features"] == 1
    assert result["dissolved"] is True


def test_cli_buffer_json():
    if not HAVE_GEO:
        return _skip()
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "jaen.geojson")
        out = os.path.join(tmp, "jaen_10km.geojson")
        _point_layer(src)
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            rc = cli.main([
                "buffer", "--input", src, "--output", out,
                "--distance-km", "10", "--json",
            ])
        payload = json.loads(stdout.getvalue())
        assert os.path.exists(out)
    assert rc == 0
    assert payload["metric_crs"] == "EPSG:25830"
    assert payload["output_features"] == 1


def test_within_keeps_near_sites_and_adds_distance():
    if not HAVE_GEO:
        return _skip()
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "sites.geojson")
        out = os.path.join(tmp, "within.geojson")
        gdf = gpd.GeoDataFrame(
            {"name": ["Jaén", "Marroquíes", "Eras"]},
            geometry=[
                Point(JAEN_LON, JAEN_LAT),
                Point(MARROQUIES_LON, MARROQUIES_LAT),
                Point(ERAS_LON, ERAS_LAT),
            ],
            crs="EPSG:4326",
        )
        gdf.to_file(src, driver="GeoJSON")
        result = within_layer(src, JAEN_LAT, JAEN_LON, 10, out)
        kept = gpd.read_file(out)
    assert result["matched_features"] == 2
    assert set(kept["name"]) == {"Jaén", "Marroquíes"}
    assert list(kept["distance_km"]) == sorted(kept["distance_km"])


def test_within_desc_puts_the_farthest_first():
    if not HAVE_GEO:
        return _skip()
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "sites.geojson")
        out = os.path.join(tmp, "furthest.geojson")
        gpd.GeoDataFrame(
            {"name": ["Jaén", "Marroquíes", "Eras"]},
            geometry=[
                Point(JAEN_LON, JAEN_LAT),
                Point(MARROQUIES_LON, MARROQUIES_LAT),
                Point(ERAS_LON, ERAS_LAT),
            ],
            crs="EPSG:4326",
        ).to_file(src, driver="GeoJSON")
        within_layer(src, JAEN_LAT, JAEN_LON, 10000, out, order="desc")
        kept = gpd.read_file(out)
    assert kept.iloc[0]["name"] == "Eras"
    assert kept["distance_km"].is_monotonic_decreasing


def test_nearest_attaches_the_closest_target():
    if not HAVE_GEO:
        return _skip()
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "src.geojson")
        target = os.path.join(tmp, "target.geojson")
        out = os.path.join(tmp, "nearest.geojson")
        gpd.GeoDataFrame(
            {"name": ["A", "B"]},
            geometry=[Point(0.0, 0.0), Point(0.0, 10.0)],
            crs="EPSG:4326",
        ).to_file(src, driver="GeoJSON")
        gpd.GeoDataFrame(
            {"target": ["T1", "T2"]},
            geometry=[Point(0.0, 0.5), Point(0.0, 9.5)],
            crs="EPSG:4326",
        ).to_file(target, driver="GeoJSON")
        result = nearest_layer(src, target, out)
        joined = gpd.read_file(out)
    assert result["input_features"] == 2
    assert list(joined.sort_values("name")["target"]) == ["T1", "T2"]
    assert joined["distance_km"].max() < 60  # ~55 km, not degrees


def test_join_admin_assigns_provinces_and_snaps_coastal_points():
    if not HAVE_GEO:
        return _skip()
    from shapely.geometry import box

    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "sites.geojson")
        bnd = os.path.join(tmp, "provinces.geojson")
        out = os.path.join(tmp, "joined.geojson")
        gpd.GeoDataFrame(
            {"name": ["inside-A", "inside-B", "coastal-A", "far"]},
            geometry=[
                Point(0.5, 0.5), Point(1.5, 0.5),
                Point(0.5, 1.001),  # ~111 m outside A -> snapped
                Point(3.0, 3.0),    # far from both -> unmatched
            ],
            crs="EPSG:4326",
        ).to_file(src, driver="GeoJSON")
        gpd.GeoDataFrame(
            {"province_name": ["A", "B"]},
            geometry=[box(0, 0, 1, 1), box(1, 0, 2, 1)],
            crs="EPSG:4326",
        ).to_file(bnd, driver="GeoJSON")
        result = join_admin(src, bnd, out, max_snap_km=5)
        joined = gpd.read_file(out).set_index("name")
    assert result["matched_features"] == 3
    assert result["snapped_features"] == 1
    assert joined.loc["inside-A", "province_name"] == "A"
    assert joined.loc["inside-B", "province_name"] == "B"
    assert joined.loc["coastal-A", "province_name"] == "A"
    assert joined.loc["coastal-A", "province_source"] == "nearest"
    assert pd.isna(joined.loc["far", "province_name"])


def _run_all() -> int:
    tests = [obj for name, obj in sorted(globals().items())
             if name.startswith("test_") and callable(obj)]
    failures, skipped = [], []
    for test in tests:
        try:
            outcome = test()
            if outcome == "SKIP":
                skipped.append(test.__name__)
                print("SKIP %s" % test.__name__)
            else:
                print("PASS %s" % test.__name__)
        except Exception as exc:  # noqa: BLE001 - plain runner
            print("FAIL %s -> %r" % (test.__name__, exc))
            failures.append(test.__name__)
    print("\n%d/%d tests passed (%d skipped)"
          % (len(tests) - len(failures) - len(skipped), len(tests), len(skipped)))
    if failures:
        print("failures: %s" % ", ".join(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(_run_all())
