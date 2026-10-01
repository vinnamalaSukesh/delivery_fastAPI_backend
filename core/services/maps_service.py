"""Google Maps routing - used to attach a pickup->drop route/ETA to a delivery
offer when it's broadcast (core/services/celery_worker.py). Calls the Routes
API (Compute Routes), the modern replacement for the legacy Directions API;
a free no-billing "Maps Demo Key" (developers.google.com/maps/demo-key)
covers this during development.

Never raises - callers get None on any failure (missing key, timeout, bad
response) and are expected to fall back to a straight-line estimate, so a
Google API hiccup never blocks an offer from going out.
"""

import logging
import math
from typing import NamedTuple, Optional

import httpx

logger = logging.getLogger(__name__)

COMPUTE_ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"


class RouteResult(NamedTuple):
    duration_seconds: float
    distance_meters: float
    encoded_polyline: str


async def get_route(
    origin: tuple[float, float],
    destination: tuple[float, float],
    api_key: Optional[str],
) -> Optional[RouteResult]:
    """origin/destination are (lat, lng) pairs."""
    if not api_key:
        return None

    origin_lat, origin_lng = origin
    dest_lat, dest_lng = destination
    body = {
        "origin": {"location": {"latLng": {"latitude": origin_lat, "longitude": origin_lng}}},
        "destination": {"location": {"latLng": {"latitude": dest_lat, "longitude": dest_lng}}},
        "travelMode": "DRIVE",
    }
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": "routes.duration,routes.distanceMeters,routes.polyline.encodedPolyline",
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(COMPUTE_ROUTES_URL, json=body, headers=headers)
        response.raise_for_status()
        routes = response.json().get("routes")
        if not routes:
            return None
        route = routes[0]
        duration_str = route.get("duration", "0s")  # e.g. "930s"
        return RouteResult(
            duration_seconds=float(duration_str.rstrip("s")),
            distance_meters=float(route.get("distanceMeters", 0)),
            encoded_polyline=route.get("polyline", {}).get("encodedPolyline", ""),
        )
    except Exception as e:
        logger.warning(f"Compute Routes call failed, caller should fall back: {e}")
        return None


AVERAGE_DELIVERY_SPEED_KMH = 25.0  # rough urban average incl. stops/traffic, used only when Compute Routes is unavailable


def haversine_km(origin: tuple[float, float], destination: tuple[float, float]) -> float:
    """Straight-line distance in km - fallback when Compute Routes can't be reached."""
    lat1, lng1 = origin
    lat2, lng2 = destination
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))
