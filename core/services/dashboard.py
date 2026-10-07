"""Aggregation helpers behind the admin-panel dashboards (core/common/routes/dashboard).

Every role's dashboard is the same order analytics computed over a different
set of restaurants:
  super_admin   -> every restaurant
  admin         -> restaurants inside the regions the admin manages (H3 cells)
  seller        -> restaurants the user owns
  store_manager -> restaurants the user is assigned to via StaffRoles

So the role routes only decide the restaurant scope + a few role-specific
extras, and `build_order_analytics` does the shared work in one $facet query.
"""

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

import h3
from beanie import PydanticObjectId
from pydantic import BaseModel, Field

from ..common.models.globals import Config
from ..common.models.order import OrderStatus, Order
from ..common.models.auth import Region
from ..food.models.restaurant import Restaurant

# awaiting_payment orders were never confirmed, so they don't count as orders.
NOT_PLACED = [OrderStatus.AWAITING_PAYMENT.value]
LOST = [OrderStatus.REJECTED.value, OrderStatus.CANCELLED.value, OrderStatus.FAILED.value, OrderStatus.REFUNDED.value]
ACTIVE = [
    OrderStatus.PENDING.value, OrderStatus.ACCEPTED.value, OrderStatus.PREPARING.value,
    OrderStatus.READY_FOR_PICKUP.value, OrderStatus.DRIVER_ASSIGNED.value, OrderStatus.OUT_FOR_DELIVERY.value,
]
DELIVERED = OrderStatus.DELIVERED.value


class RestaurantLite(BaseModel):
    id: PydanticObjectId = Field(alias="_id")
    name: str
    status: Optional[str] = None
    h3_index: Optional[str] = None
    is_open: Optional[bool] = None
    rating: Optional[float] = 0.0
    review_count: Optional[int] = 0
    commission_rate: Optional[float] = 0.0
    city: Optional[str] = None
    created_at: Optional[datetime] = None


async def restaurants_for_ids(ids: Optional[List[PydanticObjectId]] = None) -> List[RestaurantLite]:
    query = Restaurant.find({"_id": {"$in": ids}}) if ids is not None else Restaurant.find_all()
    return await query.project(RestaurantLite).to_list()


async def restaurants_in_regions(regions: List[Region]) -> Dict[str, List[RestaurantLite]]:
    """Map region id -> the restaurants whose H3 cell falls inside that region.

    Restaurants store a res-9 cell while a region stores cells at its own
    `resolution` (default 7), so each restaurant cell is lifted to the region's
    resolution before the membership test.
    """
    all_restaurants = await restaurants_for_ids()
    mapping: Dict[str, List[RestaurantLite]] = {}
    for region in regions:
        cells = set(region.h3_indices)
        matched = []
        for r in all_restaurants:
            if not r.h3_index:
                continue
            try:
                parent = h3.cell_to_parent(r.h3_index, region.resolution) if h3.get_resolution(r.h3_index) > region.resolution else r.h3_index
            except Exception:
                continue
            if parent in cells:
                matched.append(r)
        mapping[str(region.id)] = matched
    return mapping


async def app_timezone() -> str:
    try:
        return (await Config.get_instance()).timezone or "UTC"
    except Exception:
        return "UTC"


def _date_range(days: int):
    now = datetime.now(timezone.utc)
    start = (now - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    prev_start = start - timedelta(days=days)
    return now, start, prev_start


def _scope_match(restaurant_ids: Optional[List[PydanticObjectId]]) -> dict:
    return {} if restaurant_ids is None else {"restaurant.$id": {"$in": restaurant_ids}}


def _summarise_statuses(rows: List[dict], restaurants_rate: float = 0.0) -> dict:
    by_status = {r["_id"]: r for r in rows}
    placed = sum(r["count"] for s, r in by_status.items() if s not in NOT_PLACED)
    delivered = by_status.get(DELIVERED, {}).get("count", 0)
    lost = sum(by_status.get(s, {}).get("count", 0) for s in LOST)
    revenue = round(by_status.get(DELIVERED, {}).get("revenue", 0.0), 2)
    return {
        "orders": placed,
        "delivered": delivered,
        "cancelled": lost,
        "active": sum(by_status.get(s, {}).get("count", 0) for s in ACTIVE),
        "revenue": revenue,
        "avg_order_value": round(revenue / delivered, 2) if delivered else 0.0,
        "cancel_rate": round(lost / placed * 100, 1) if placed else 0.0,
    }


async def build_order_analytics(restaurant_ids: Optional[List[PydanticObjectId]], days: int = 7) -> dict:
    """Shared analytics for a set of restaurants (None = every restaurant)."""
    tz = await app_timezone()
    now, start, prev_start = _date_range(days)
    scope = _scope_match(restaurant_ids)
    collection = Order.get_pymongo_collection()

    # Restaurant revenue is the food total (items_price), not total_price, which
    # also includes tax / delivery / platform fees.
    current_pipeline = [
        {"$match": {**scope, "created_at": {"$gte": start}}},
        {"$facet": {
            "by_status": [{"$group": {"_id": "$status", "count": {"$sum": 1}, "revenue": {"$sum": "$items_price"}}}],
            "daily": [
                {"$match": {"status": {"$nin": NOT_PLACED}}},
                {"$group": {
                    "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at", "timezone": tz}},
                    "orders": {"$sum": 1},
                    "revenue": {"$sum": {"$cond": [{"$eq": ["$status", DELIVERED]}, "$items_price", 0]}},
                }},
            ],
            "by_restaurant": [
                {"$match": {"status": {"$nin": NOT_PLACED}}},
                {"$group": {
                    "_id": "$restaurant.$id",
                    "orders": {"$sum": 1},
                    "delivered": {"$sum": {"$cond": [{"$eq": ["$status", DELIVERED]}, 1, 0]}},
                    "revenue": {"$sum": {"$cond": [{"$eq": ["$status", DELIVERED]}, "$items_price", 0]}},
                }},
                {"$sort": {"revenue": -1}},
                {"$limit": 1000},
            ],
            "top_items": [
                {"$match": {"status": DELIVERED}},
                {"$unwind": "$items"},
                {"$group": {
                    "_id": "$items.name",
                    "quantity": {"$sum": "$items.quantity"},
                    "revenue": {"$sum": {"$multiply": ["$items.price", "$items.quantity"]}},
                }},
                {"$sort": {"quantity": -1}},
                {"$limit": 5},
            ],
            "hourly": [
                {"$match": {"status": {"$nin": NOT_PLACED}}},
                {"$group": {"_id": {"$hour": {"date": "$created_at", "timezone": tz}}, "orders": {"$sum": 1}}},
            ],
            "recent": [
                {"$match": {"status": {"$nin": NOT_PLACED}}},
                {"$sort": {"created_at": -1}},
                {"$limit": 8},
                {"$project": {"status": 1, "total_price": "$items_price", "created_at": 1, "restaurant": "$restaurant.$id", "item_count": {"$size": {"$ifNull": ["$items", []]}}}},
            ],
            "partners": [
                {"$match": {"status": DELIVERED, "delivery_partner": {"$ne": None}}},
                {"$group": {"_id": "$delivery_partner.$id", "deliveries": {"$sum": 1}}},
                {"$sort": {"deliveries": -1}},
                {"$limit": 200},
            ],
        }},
    ]
    previous_pipeline = [
        {"$match": {**scope, "created_at": {"$gte": prev_start, "$lt": start}}},
        {"$group": {"_id": "$status", "count": {"$sum": 1}, "revenue": {"$sum": "$items_price"}}},
    ]
    live_pipeline = [
        {"$match": {**scope, "status": {"$in": ACTIVE}}},
        {"$group": {"_id": "$status", "count": {"$sum": 1}}},
    ]

    facets = (await _aggregate(collection, current_pipeline))[0]
    previous_rows = await _aggregate(collection, previous_pipeline)
    live_rows = await _aggregate(collection, live_pipeline)

    # fill days with no orders so the chart axis is continuous
    daily_map = {row["_id"]: row for row in facets["daily"]}
    local_today = now.astimezone(_zone(tz)).date()
    series = []
    for offset in range(days - 1, -1, -1):
        day = (local_today - timedelta(days=offset)).isoformat()
        row = daily_map.get(day)
        series.append({"date": day, "orders": row["orders"] if row else 0, "revenue": round(row["revenue"], 2) if row else 0.0})

    hourly_map = {row["_id"]: row["orders"] for row in facets["hourly"]}

    return {
        "range_days": days,
        "kpis": _summarise_statuses(facets["by_status"]),
        "previous_kpis": _summarise_statuses(previous_rows),
        "live_orders": {row["_id"]: row["count"] for row in live_rows},
        "timeseries": series,
        "status_breakdown": [
            {"status": row["_id"], "count": row["count"]}
            for row in sorted(facets["by_status"], key=lambda r: -r["count"])
            if row["_id"] not in NOT_PLACED
        ],
        "hourly_orders": [{"hour": h, "orders": hourly_map.get(h, 0)} for h in range(24)],
        "top_items": [{"name": r["_id"], "quantity": r["quantity"], "revenue": round(r["revenue"], 2)} for r in facets["top_items"]],
        "_by_restaurant": facets["by_restaurant"],
        "_recent": facets["recent"],
        "_partners": facets["partners"],
    }


async def _aggregate(collection, pipeline: List[dict]) -> List[dict]:
    cursor = await collection.aggregate(pipeline)
    return await cursor.to_list(length=None)


def _zone(tz: str):
    from zoneinfo import ZoneInfo
    try:
        return ZoneInfo(tz)
    except Exception:
        return timezone.utc


def restaurant_leaderboard(by_restaurant: List[dict], names: Dict[str, RestaurantLite], limit: int = 5) -> List[dict]:
    board = []
    for row in by_restaurant[:limit]:
        info = names.get(str(row["_id"]))
        board.append({
            "restaurant_id": str(row["_id"]),
            "name": info.name if info else "Unknown",
            "orders": row["orders"],
            "delivered": row["delivered"],
            "revenue": round(row["revenue"], 2),
        })
    return board


def commission_earned(by_restaurant: List[dict], names: Dict[str, RestaurantLite]) -> float:
    total = 0.0
    for row in by_restaurant:
        info = names.get(str(row["_id"]))
        rate = (info.commission_rate or 0.0) if info else 0.0
        total += row["revenue"] * rate / 100
    return round(total, 2)


def recent_orders(rows: List[dict], names: Dict[str, RestaurantLite]) -> List[dict]:
    result = []
    for row in rows:
        info = names.get(str(row.get("restaurant")))
        result.append({
            "id": str(row["_id"]),
            "restaurant": info.name if info else "Unknown",
            "status": row["status"],
            "total": round(row.get("total_price", 0.0), 2),
            "items": row.get("item_count", 0),
            "created_at": row["created_at"],
        })
    return result


def restaurant_status_counts(restaurants: List[RestaurantLite]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for r in restaurants:
        counts[r.status or "unknown"] = counts.get(r.status or "unknown", 0) + 1
    return counts
