"""Command-line entry point for the deterministic GIS helpers.

Examples (from the repository root):

    python -m src.gis.cli resolve "Jaén"
    python -m src.gis.cli distance "Jaén" --to 38.010115,-3.364525
    python -m src.gis.cli --json distance "Jaén" --to 38.010115,-3.364525
    python -m src.gis.cli buffer --input sites.geojson --distance-km 5 --output sites_5km.gpkg

The CLI is the contract the future agent will call. It never downloads
anything; build the gazetteer once with scripts/build_gazetteer.py.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional, Tuple

from .distance import haversine_km
from .gazetteer import Gazetteer, Place, default_db_path


def _parse_point(value: str) -> Tuple[float, float]:
    parts = value.split(",")
    if len(parts) != 2:
        raise argparse.ArgumentTypeError("expected 'lat,lon'")
    try:
        return float(parts[0]), float(parts[1])
    except ValueError:
        raise argparse.ArgumentTypeError("expected numeric 'lat,lon'")


def _place_dict(place: Place) -> dict:
    return {
        "name": place.name,
        "lat": place.lat,
        "lon": place.lon,
        "fclass": place.fclass,
        "fcode": place.fcode,
        "admin1": place.admin1,
        "population": place.population,
    }


def _cmd_resolve(args: argparse.Namespace) -> int:
    gaz = Gazetteer(args.db)
    places = gaz.resolve(args.name, limit=args.limit)
    if not places:
        print("no match for %r" % args.name, file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps([_place_dict(p) for p in places], ensure_ascii=False, indent=2))
    else:
        for p in places:
            print("%-30s %s/%s lat=%.6f lon=%.6f pop=%d"
                  % (p.name, p.fclass, p.fcode, p.lat, p.lon, p.population))
    return 0


def _cmd_distance(args: argparse.Namespace) -> int:
    gaz = Gazetteer(args.db)
    place = gaz.resolve_city(args.from_place)
    if place is None:
        print("no city match for %r" % args.from_place, file=sys.stderr)
        return 1
    to_lat, to_lon = args.to
    km = haversine_km(place.lat, place.lon, to_lat, to_lon)
    result = {
        "from": _place_dict(place),
        "to": {"lat": to_lat, "lon": to_lon},
        "km": round(km, 2),
        "method": "haversine",
        "source": gaz.source,
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("%s (%.6f, %.6f) -> (%.6f, %.6f): %.2f km"
              % (place.name, place.lat, place.lon, to_lat, to_lon, km))
    return 0


def _cmd_buffer(args: argparse.Namespace) -> int:
    # Lazy import: resolve/distance must keep working without geopandas.
    try:
        from .geometry import buffer_layer
    except ImportError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    try:
        result = buffer_layer(
            args.input_path,
            args.output_path,
            args.distance_km * 1000.0,
            layer=args.layer,
            metric_crs=args.metric_crs,
            output_crs=args.output_crs,
            dissolve=args.dissolve,
        )
    except (ValueError, OSError) as exc:
        print("buffer failed: %s" % exc, file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("%s: %d features -> %d, %.1f m buffer, metric CRS %s, output CRS %s"
              % (result["output"], result["input_features"], result["output_features"],
                 result["distance_m"], result["metric_crs"], result["output_crs"]))
        for warning in result["warnings"]:
            print("warning: %s" % warning, file=sys.stderr)
    return 0


def _cmd_within(args: argparse.Namespace) -> int:
    try:
        from .geometry import within_layer
    except ImportError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    lat, lon = args.center
    try:
        result = within_layer(args.input_path, lat, lon, args.radius_km,
                              output_path=args.output_path, layer=args.layer,
                              order=args.order)
    except (ValueError, OSError) as exc:
        print("within failed: %s" % exc, file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    else:
        print("%d/%d features within %.1f km of (%.6f, %.6f)"
              % (result["matched_features"], result["input_features"],
                 result["radius_km"], lat, lon))
        for rec in result["records"]:
            name = rec.get("yacimiento_nombre") or rec.get("yacimiento") or rec.get("name") or "?"
            print("  %-38s %s km" % (name, rec.get("distance_km")))
    return 0


def _cmd_nearest(args: argparse.Namespace) -> int:
    try:
        from .geometry import nearest_layer
    except ImportError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    try:
        result = nearest_layer(args.input_path, args.target_path,
                               output_path=args.output_path, layer=args.layer,
                               target_layer=args.target_layer)
    except (ValueError, OSError) as exc:
        print("nearest failed: %s" % exc, file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    else:
        print("%d input features -> %d rows, metric CRS %s"
              % (result["input_features"], len(result["records"]), result["metric_crs"]))
        for rec in result["records"]:
            name = rec.get("yacimiento_nombre") or rec.get("yacimiento") or rec.get("name") or "?"
            target = rec.get("capital") or rec.get("yacimiento_nombre_right") or rec.get("name_right") or "?"
            print("  %-32s -> %-32s %s km" % (name, target, rec.get("distance_km")))
    return 0


def _cmd_join_admin(args: argparse.Namespace) -> int:
    try:
        from .geometry import join_admin
    except ImportError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    try:
        result = join_admin(args.input_path, args.boundaries_path,
                            output_path=args.output_path, layer=args.layer,
                            boundary_layer=args.boundary_layer,
                            max_snap_km=args.max_snap_km)
    except (ValueError, OSError) as exc:
        print("join-admin failed: %s" % exc, file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    else:
        print("%d/%d features matched a province (%d snapped within %.1f km, %d unmatched)"
              % (result["matched_features"], result["input_features"],
                 result["snapped_features"], result["max_snap_km"],
                 result["unmatched_features"]))
        for rec in result["records"]:
            name = rec.get("yacimiento_nombre") or rec.get("yacimiento") or rec.get("name") or "?"
            print("  %-38s %-24s %s" % (name, rec.get("province_name"),
                                        rec.get("province_source")))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="geo", description="Small deterministic GIS CLI")
    parser.add_argument("--db", default=default_db_path(), help="gazetteer SQLite path")
    sub = parser.add_subparsers(dest="command", required=True)

    p_resolve = sub.add_parser("resolve", help="resolve a place name")
    p_resolve.add_argument("name")
    p_resolve.add_argument("--limit", type=int, default=8)
    p_resolve.add_argument("--json", action="store_true")
    p_resolve.set_defaults(func=_cmd_resolve)

    p_distance = sub.add_parser("distance", help="distance from a city to a point")
    p_distance.add_argument("from_place", metavar="FROM")
    p_distance.add_argument("--to", required=True, type=_parse_point, metavar="LAT,LON")
    p_distance.add_argument("--json", action="store_true")
    p_distance.set_defaults(func=_cmd_distance)

    p_buffer = sub.add_parser(
        "buffer", help="buffer a vector layer in metres (requires geopandas)")
    p_buffer.add_argument("--input", required=True, dest="input_path",
                          help="input vector layer (GeoJSON, GPKG, Shapefile...)")
    p_buffer.add_argument("--output", required=True, dest="output_path",
                          help="output vector layer")
    p_buffer.add_argument("--distance-km", required=True, type=float,
                          help="buffer radius in kilometres")
    p_buffer.add_argument("--layer", default=None, help="input layer name (GPKG)")
    p_buffer.add_argument("--metric-crs", default=None,
                          help="projected CRS for the buffer (auto by default)")
    p_buffer.add_argument("--output-crs", default=None,
                          help="CRS for the output (input CRS by default)")
    p_buffer.add_argument("--dissolve", action="store_true",
                          help="union all buffers into one geometry")
    p_buffer.add_argument("--json", action="store_true")
    p_buffer.set_defaults(func=_cmd_buffer)

    p_within = sub.add_parser(
        "within", help="keep features within a radius (requires geopandas)")
    p_within.add_argument("--input", required=True, dest="input_path")
    p_within.add_argument("--center", required=True, type=_parse_point, metavar="LAT,LON")
    p_within.add_argument("--radius-km", required=True, type=float)
    p_within.add_argument("--output", default=None, dest="output_path")
    p_within.add_argument("--layer", default=None)
    p_within.add_argument("--order", choices=("asc", "desc"), default="asc",
                          help="distance order (desc for 'furthest from')")
    p_within.add_argument("--json", action="store_true")
    p_within.set_defaults(func=_cmd_within)

    p_nearest = sub.add_parser(
        "nearest", help="nearest target feature (requires geopandas)")
    p_nearest.add_argument("--input", required=True, dest="input_path")
    p_nearest.add_argument("--target", required=True, dest="target_path")
    p_nearest.add_argument("--output", default=None, dest="output_path")
    p_nearest.add_argument("--layer", default=None)
    p_nearest.add_argument("--target-layer", default=None)
    p_nearest.add_argument("--json", action="store_true")
    p_nearest.set_defaults(func=_cmd_nearest)

    p_join = sub.add_parser(
        "join-admin", help="join points with province polygons (requires geopandas)")
    p_join.add_argument("--input", required=True, dest="input_path")
    p_join.add_argument("--boundaries", required=True, dest="boundaries_path")
    p_join.add_argument("--output", default=None, dest="output_path")
    p_join.add_argument("--layer", default=None)
    p_join.add_argument("--boundary-layer", default=None)
    p_join.add_argument("--max-snap-km", type=float, default=5.0,
                        help="snap unmatched coastal points to the nearest province")
    p_join.add_argument("--json", action="store_true")
    p_join.set_defaults(func=_cmd_join_admin)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
