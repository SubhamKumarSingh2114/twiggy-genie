import math
from dataclasses import dataclass
from app.core.config import settings

EARTH_RADIUS_KM = 6371.0


@dataclass
class EtaBreakdown:
    distance_km: float
    prep_minutes: int
    travel_minutes: int
    total_eta_minutes: int


def validate_coordinates(lat: float, lng: float) -> None:
    if not (-90.0 <= lat <= 90.0):
        raise ValueError(f"Invalid latitude: {lat}. Must be between -90 and 90.")
    if not (-180.0 <= lng <= 180.0):
        raise ValueError(f"Invalid longitude: {lng}. Must be between -180 and 180.")


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    validate_coordinates(lat1, lng1)
    validate_coordinates(lat2, lng2)

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return round(EARTH_RADIUS_KM * c, 2)


def calculate_eta(
    rest_lat: float,
    rest_lng: float,
    delivery_lat: float,
    delivery_lng: float,
    prep_minutes: int,
    speed_kmh: float | None = None,
) -> EtaBreakdown:
    speed = speed_kmh if speed_kmh is not None else settings.AVG_DELIVERY_SPEED_KMH
    if speed <= 0:
        raise ValueError("Delivery speed must be positive.")
    dist_km = haversine_km(rest_lat, rest_lng, delivery_lat, delivery_lng)
    travel_mins = math.ceil((dist_km / speed) * 60)
    return EtaBreakdown(
        distance_km=dist_km,
        prep_minutes=prep_minutes,
        travel_minutes=travel_mins,
        total_eta_minutes=prep_minutes + travel_mins,
    )
