"""Point-to-point distance helpers (standard library only).

Point distances do not need a projected CRS. Buffers and spatial joins do;
those belong to the optional geometry layer, not here.
"""
from __future__ import annotations

import math

EARTH_RADIUS_KM = 6371.0


def _check_lat_lon(lat: float, lon: float) -> None:
    if not -90.0 <= lat <= 90.0:
        raise ValueError("latitude out of range: %r" % (lat,))
    if not -180.0 <= lon <= 180.0:
        raise ValueError("longitude out of range: %r" % (lon,))


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometres between two WGS84 points."""
    _check_lat_lon(lat1, lon1)
    _check_lat_lon(lat2, lon2)
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (
        math.sin(math.radians(lat2 - lat1) / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))
