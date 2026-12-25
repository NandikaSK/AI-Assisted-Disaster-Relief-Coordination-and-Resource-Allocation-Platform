"""Great-circle distance between two records with optional coordinates."""

from math import asin, cos, radians, sin, sqrt


def distance_km(left, right):
    coords = (left.latitude, left.longitude, right.latitude, right.longitude)
    if any(coord is None for coord in coords):
        return None
    lat1, lon1, lat2, lon2 = (radians(float(coord)) for coord in coords)
    h = sin((lat2 - lat1) / 2)**2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2)**2
    return 6371.0 * 2 * asin(sqrt(min(1.0, h)))
