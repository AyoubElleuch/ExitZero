import pytest
from solution import cluster_points, haversine_km


def test_known_distance_and_zero():
    assert haversine_km(0.0, 0.0, 0.0, 0.0) == 0.0
    # 1 degree along equator = pi/180 * 6371.0088 ~= 111.19508 km
    d = haversine_km(0.0, 0.0, 0.0, 1.0)
    assert abs(d - 111.19508023) < 1e-4


def test_antimeridian_short_arc():
    d = haversine_km(0.0, 179.9, 0.0, -179.9)
    expected = haversine_km(0.0, 0.0, 0.0, 0.2)
    assert abs(d - expected) < 1e-6
    assert d < 25.0


def test_greedy_clustering_and_inclusive_boundary():
    d01 = haversine_km(0.0, 0.0, 0.0, 1.0)
    pts = [(0.0, 0.0), (0.0, 1.0), (0.0, 5.0), (0.0, 5.5)]
    # Exact boundary radius=d01 must include point 1 in cluster 0
    assert cluster_points(pts, radius_km=d01) == [[0, 1], [2, 3]]
    # Point 2 is closer to seed 1, but seed 0 is the first match.
    assert cluster_points([(0, 0), (0, 1.5), (0, 0.9)], 112) == [[0, 2], [1]]
    # Proximity to a non-seed member does not extend the cluster.
    assert cluster_points([(0, 0), (0, 0.9), (0, 1.5)], 112) == [[0, 1], [2]]


def test_invalid_coordinates_and_radius():
    with pytest.raises(ValueError):
        haversine_km(91.0, 0.0, 0.0, 0.0)
    with pytest.raises(ValueError):
        haversine_km(0.0, -181.0, 0.0, 0.0)
    with pytest.raises(ValueError):
        cluster_points([(0.0, 0.0)], radius_km=-1.0)
