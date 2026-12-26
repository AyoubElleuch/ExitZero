import math

EARTH_RADIUS_KM = 6371.0088


def _check_coord(lat: float, lon: float) -> None:
    if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lon <= 180.0):
        raise ValueError(f"invalid coordinates ({lat}, {lon})")


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    _check_coord(lat1, lon1)
    _check_coord(lat2, lon2)
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(((lon2 - lon1 + 180.0) % 360.0) - 180.0)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
    a = min(1.0, max(0.0, a))
    return 2.0 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def cluster_points(points: list[tuple[float, float]], radius_km: float) -> list[list[int]]:
    if radius_km < 0:
        raise ValueError("radius_km must be >= 0")
    clusters: list[list[int]] = []
    seeds: list[tuple[float, float]] = []
    for idx, (lat, lon) in enumerate(points):
        _check_coord(lat, lon)
        placed = False
        for c_idx, (slat, slon) in enumerate(seeds):
            if haversine_km(slat, slon, lat, lon) <= radius_km + 1e-9:
                clusters[c_idx].append(idx)
                placed = True
                break
        if not placed:
            seeds.append((lat, lon))
            clusters.append([idx])
    return clusters
