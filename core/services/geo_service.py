"""Redis-backed live location + availability tracking for delivery partners.

Two structures, kept separate because a Redis GEO set can only hold positions,
not arbitrary metadata:
  - `delivery:live:locations` (GEO sorted set) - every partner's last known (lng, lat).
  - `delivery:status` (Hash) - partner_id -> "online" / "offline" / "busy".

`partner_id` here is always the internal User id (string), not the
DeliveryPartner document id - see core/services/order_status.py / the delivery
routes for why (Firebase custom-token uids are minted from the User id).

A partner going offline/busy is never removed from the GEO set - their stale
position is simply skipped by the status filter in `get_nearby_online_partners`,
and overwritten the next time they ping while online. No cleanup job needed.
"""

from enum import Enum
from typing import Iterable, Optional
from redis.asyncio import Redis

GEO_KEY = "delivery:live:locations"
STATUS_KEY = "delivery:status"
OFFER_SET_KEY_FMT = "delivery:offer:{restaurant_order_id}"


class PartnerStatus(str, Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    BUSY = "busy"


async def ping_location(redis: Redis, partner_id: str, lng: float, lat: float) -> None:
    await redis.geoadd(GEO_KEY, (lng, lat, partner_id))


async def set_status(redis: Redis, partner_id: str, status: PartnerStatus) -> None:
    await redis.hset(STATUS_KEY, partner_id, status.value)


async def get_status(redis: Redis, partner_id: str) -> Optional[str]:
    return await redis.hget(STATUS_KEY, partner_id)


async def mark_online(redis: Redis, partner_id: str, lng: Optional[float] = None, lat: Optional[float] = None) -> None:
    if lng is not None and lat is not None:
        await ping_location(redis, partner_id, lng, lat)
    await set_status(redis, partner_id, PartnerStatus.ONLINE)


async def mark_busy(redis: Redis, partner_id: str) -> None:
    await set_status(redis, partner_id, PartnerStatus.BUSY)


async def mark_offline(redis: Redis, partner_id: str) -> None:
    await set_status(redis, partner_id, PartnerStatus.OFFLINE)


async def get_nearby_online_partners(
    redis: Redis,
    lng: float,
    lat: float,
    limit: int = 3,
    radii_km: tuple = (1.0, 2.0, 5.0),
    exclude: Optional[Iterable[str]] = None,
) -> list[dict]:
    """Nearest-first list of online, non-excluded partners: [{"partner_id", "distance_km"}, ...].

    Tries each radius tier in order and returns as soon as a tier yields at
    least one eligible candidate - it does not merge results across tiers.
    """
    exclude_set = set(exclude or ())
    for radius_km in radii_km:
        raw = await redis.geosearch(
            GEO_KEY,
            longitude=lng,
            latitude=lat,
            radius=radius_km,
            unit="km",
            sort="ASC",
            withdist=True,
            count=limit + len(exclude_set) + 10,
        )
        candidates = [(pid, dist) for pid, dist in raw if pid not in exclude_set]
        if not candidates:
            continue

        statuses = await redis.hmget(STATUS_KEY, [pid for pid, _ in candidates])
        online = [
            {"partner_id": pid, "distance_km": float(dist)}
            for (pid, dist), status in zip(candidates, statuses)
            if status == PartnerStatus.ONLINE.value
        ]
        if online:
            return online[:limit]

    return []


async def record_offered_partners(redis: Redis, restaurant_order_id: str, partner_ids: list[str], ttl_seconds: int) -> None:
    if not partner_ids:
        return
    key = OFFER_SET_KEY_FMT.format(restaurant_order_id=restaurant_order_id)
    await redis.sadd(key, *partner_ids)
    await redis.expire(key, ttl_seconds)


async def get_offered_partners(redis: Redis, restaurant_order_id: str) -> set:
    key = OFFER_SET_KEY_FMT.format(restaurant_order_id=restaurant_order_id)
    return await redis.smembers(key)


async def remove_offered_partner(redis: Redis, restaurant_order_id: str, partner_id: str) -> None:
    key = OFFER_SET_KEY_FMT.format(restaurant_order_id=restaurant_order_id)
    await redis.srem(key, partner_id)


async def clear_offer_tracking(redis: Redis, restaurant_order_id: str) -> None:
    key = OFFER_SET_KEY_FMT.format(restaurant_order_id=restaurant_order_id)
    await redis.delete(key)
