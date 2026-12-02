"""Optional geometry layer: buffers with geopandas/shapely.

This module is imported lazily by the CLI, so ``resolve`` and ``distance``
keep working in an environment without geopandas (for example ``env_rag``).
Buffers are always computed in a projected CRS: buffering in EPSG:4326 would
produce degrees, not metres.
"""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

try:
    import geopandas as gpd
except ImportError as exc:  # pragma: no cover - exercised only without the extra env
    raise ImportError(
        "geopandas is required for buffers. Use the env_gis environment "
        "(see docs/gis-subagent.md)."
    ) from exc

import pandas as pd

from .distance import haversine_km


def metric_crs_for(lon: float, lat: float) -> str:
    """Pick a metre-based CRS for a point in Spain.

    - Canarias: REGCAN95 / UTM 28N (EPSG:4083).
    - Mainland and Balearics: ETRS89 / UTM zone 28N-31N (EPSG:25828-25831).
    - Wider Europe: ETRS89-extended / LAEA Europe (EPSG:3035).
    """
    if lon < -12.0 and lat < 30.5:
        return "EPSG:4083"
    zone = int((lon + 180.0) / 6.0) + 1
    if 28 <= zone <= 31:
        return "EPSG:258%02d" % zone
    if -25.0 <= lon <= 45.0 and 34.0 <= lat <= 72.0:
        return "EPSG:3035"
    raise ValueError(
        "no metric CRS heuristic for lon=%r lat=%r; pass --metric-crs" % (lon, lat)
    )


def _driver_for(path: str) -> Optional[str]:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".gpkg":
        return "GPKG"
    if ext in (".geojson", ".json"):
        return "GeoJSON"
    if ext == ".shp":
        return "ESRI Shapefile"
    return None


def buffer_layer(
    input_path: str,
    output_path: str,
    distance_m: float,
    layer: Optional[str] = None,
    metric_crs: Optional[str] = None,
    output_crs: Optional[str] = None,
    dissolve: bool = False,
    quad_segs: int = 16,
) -> Dict[str, Any]:
    """Buffer every geometry of a vector layer by ``distance_m`` metres.

    The input CRS is honoured; when it is missing, the layer is assumed to be
    EPSG:4326 and a warning is returned. The buffer is computed in a projected
    CRS, then written back to the input CRS unless ``output_crs`` is given.
    """
    if distance_m <= 0:
        raise ValueError("distance_m must be positive")

    gdf = gpd.read_file(input_path, layer=layer)
    warnings = []
    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4326")
        warnings.append("input has no CRS; assumed EPSG:4326")
    if gdf.empty:
        raise ValueError("input layer has no features")

    valid = gdf[gdf.geometry.notna() & ~gdf.geometry.is_empty].copy()
    if valid.empty:
        raise ValueError("input layer has no non-empty geometries")
    if len(valid) != len(gdf):
        warnings.append("%d empty/null geometries dropped" % (len(gdf) - len(valid)))

    # One metric CRS per layer. For mixed archipelagos/mainland layers the
    # caller should pass --metric-crs explicitly.
    centre = valid.to_crs("EPSG:4326").geometry.union_all().centroid
    metric = metric_crs or metric_crs_for(centre.x, centre.y)

    projected = valid.to_crs(metric)
    projected["geometry"] = projected.geometry.buffer(distance_m, quad_segs=quad_segs)

    if dissolve:
        buffered = gpd.GeoDataFrame(
            geometry=[projected.geometry.union_all()], crs=metric
        )
    else:
        buffered = projected

    target_crs = output_crs or gdf.crs
    if target_crs:
        buffered = buffered.to_crs(target_crs)

    driver = _driver_for(output_path)
    kwargs: Dict[str, Any] = {}
    if driver:
        kwargs["driver"] = driver
    if driver == "GPKG":
        kwargs["layer"] = layer or "buffers"
    buffered.to_file(output_path, **kwargs)

    return {
        "output": output_path,
        "input_features": int(len(valid)),
        "output_features": int(len(buffered)),
        "distance_m": float(distance_m),
        "metric_crs": metric,
        "output_crs": str(buffered.crs),
        "dissolved": bool(dissolve),
        "warnings": warnings,
    }


# ── Shared layer helpers ─────────────────────────────────────────────────────

def _read_layer(path: str, layer: Optional[str] = None):
    gdf = gpd.read_file(path, layer=layer)
    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4326")
    return gdf


def _write_layer(gdf, path: str, layer: Optional[str] = None) -> None:
    driver = _driver_for(path)
    kwargs: Dict[str, Any] = {}
    if driver:
        kwargs["driver"] = driver
    if driver == "GPKG":
        kwargs["layer"] = layer or "output"
    gdf.to_file(path, **kwargs)


def _preview(gdf, limit: int = 20) -> List[Dict[str, Any]]:
    preferred = [
        "yacimiento_id", "yacimiento_nombre", "yacimiento", "name", "capital",
        "province_name", "province_source", "distance_km", "distance_m",
        "target", "target_right", "name_right", "yacimiento_nombre_right",
    ]
    cols = [c for c in preferred if c in gdf.columns]
    if not cols:
        cols = [c for c in gdf.columns if c != "geometry"][:8]
    rows = []
    for _, row in gdf.head(limit).iterrows():
        rows.append({c: (None if row[c] is None else row[c]) for c in cols})
    return rows


# ── Option 2: within, nearest, administrative join ───────────────────────────

def within_layer(
    input_path: str,
    center_lat: float,
    center_lon: float,
    radius_km: float,
    output_path: Optional[str] = None,
    layer: Optional[str] = None,
    order: str = "asc",
) -> Dict[str, Any]:
    """Keep the features whose representative point is within ``radius_km``.

    Distances are haversine (straight line), the same method as `geo distance`.
    For polygons the representative point is used; this is a proximity filter,
    not a full polygon-distance calculation. ``order="desc"`` puts the farthest
    feature first (useful for "furthest from X" questions).
    """
    if radius_km <= 0:
        raise ValueError("radius_km must be positive")
    if order not in ("asc", "desc"):
        raise ValueError("order must be 'asc' or 'desc'")
    gdf = _read_layer(input_path, layer)
    if gdf.empty:
        raise ValueError("input layer has no features")
    points = gdf.to_crs("EPSG:4326").geometry.representative_point()
    distances = [haversine_km(center_lat, center_lon, p.y, p.x) for p in points]
    result = gdf.copy()
    result["distance_km"] = [round(d, 3) for d in distances]
    result = result[result["distance_km"] <= radius_km]
    result = result.sort_values("distance_km", ascending=(order != "desc"))
    if output_path:
        _write_layer(result, output_path, layer)
    return {
        "input_features": int(len(gdf)),
        "matched_features": int(len(result)),
        "radius_km": float(radius_km),
        "order": order,
        "center": {"lat": center_lat, "lon": center_lon},
        "output": output_path,
        "records": _preview(result),
    }


def nearest_layer(
    input_path: str,
    target_path: str,
    output_path: Optional[str] = None,
    layer: Optional[str] = None,
    target_layer: Optional[str] = None,
) -> Dict[str, Any]:
    """Attach the nearest target feature to every input feature (k=1).

    Both layers are projected to a metre-based CRS before `sjoin_nearest`;
    the distance column is returned in kilometres. The output keeps the input
    geometry and the target attributes (with pandas' ``_right`` suffix when a
    name collides).
    """
    src = _read_layer(input_path, layer)
    target = _read_layer(target_path, target_layer)
    if src.empty or target.empty:
        raise ValueError("input and target layers must both have features")
    centre = src.to_crs("EPSG:4326").geometry.union_all().centroid
    metric = metric_crs_for(centre.x, centre.y)
    joined = gpd.sjoin_nearest(
        src.to_crs(metric), target.to_crs(metric),
        how="left", distance_col="distance_m",
    )
    joined["distance_km"] = (joined["distance_m"] / 1000.0).round(3)
    joined = joined.drop(columns=[c for c in ("index_right",) if c in joined.columns])
    if output_path:
        _write_layer(joined.to_crs(src.crs), output_path, layer)
    return {
        "input_features": int(len(src)),
        "target_features": int(len(target)),
        "metric_crs": metric,
        "output": output_path,
        "records": _preview(joined),
    }


def join_admin(
    input_path: str,
    boundaries_path: str,
    output_path: Optional[str] = None,
    layer: Optional[str] = None,
    boundary_layer: Optional[str] = None,
    max_snap_km: float = 5.0,
) -> Dict[str, Any]:
    """Spatial join of points with administrative polygons.

    The boundaries layer must carry a ``province_name`` column (the build
    script ``scripts/build_admin_boundaries.py`` creates it from GISCO NUTS3).
    Points on a border may match more than one polygon; the output preserves
    that, so callers can inspect it instead of silently picking one.

    Coastal and small-island sites often fall a few metres outside the
    generalized coastline. When ``max_snap_km > 0``, unmatched points are
    assigned to the nearest province within that distance and marked with
    ``province_source = "nearest"``; otherwise they stay ``NaN``.
    """
    src = _read_layer(input_path, layer)
    boundaries = _read_layer(boundaries_path, boundary_layer)
    if "province_name" not in boundaries.columns:
        raise ValueError("boundaries layer needs a 'province_name' column")
    boundaries = boundaries[["province_name", "geometry"]]
    joined = gpd.sjoin(src.to_crs(boundaries.crs), boundaries,
                       how="left", predicate="intersects")
    joined = joined.drop(columns=[c for c in ("index_right",) if c in joined.columns])

    snapped: Dict[Any, str] = {}
    unmatched_index = joined.index[joined["province_name"].isna()]
    if max_snap_km > 0 and len(unmatched_index):
        centre = src.to_crs("EPSG:4326").geometry.union_all().centroid
        metric = metric_crs_for(centre.x, centre.y)
        nearest = gpd.sjoin_nearest(
            src.to_crs(metric).loc[unmatched_index],
            boundaries.to_crs(metric),
            how="left", distance_col="snap_m",
        )
        nearest = nearest[nearest["snap_m"] <= max_snap_km * 1000.0]
        nearest = nearest[~nearest.index.duplicated(keep="first")]
        snapped = nearest["province_name"].to_dict()

    joined["province_name"] = [
        snapped.get(idx, value) if pd.isna(value) else value
        for idx, value in zip(joined.index, joined["province_name"])
    ]
    joined["province_source"] = [
        "nearest" if idx in snapped else ("polygon" if pd.notna(value) else "none")
        for idx, value in zip(joined.index, joined["province_name"])
    ]

    if output_path:
        _write_layer(joined, output_path, layer)
    matched = int(joined["province_name"].notna().sum())
    return {
        "input_features": int(len(src)),
        "matched_features": matched,
        "unmatched_features": int(len(src) - matched),
        "snapped_features": int(len(snapped)),
        "max_snap_km": float(max_snap_km),
        "output": output_path,
        "records": _preview(joined),
    }
