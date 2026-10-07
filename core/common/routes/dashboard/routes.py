"""Role-scoped dashboard APIs for the admin panel.

  GET /dashboard/super-admin    platform-wide numbers
  GET /dashboard/admin          the regions the caller administers
  GET /dashboard/seller         restaurants the caller owns
  GET /dashboard/store-manager  restaurants the caller manages

All accept `?days=` (1-90, default 7) and return the shared order analytics
from services/dashboard.py plus role-specific sections.
"""

from datetime import datetime, timedelta, timezone
from typing import Dict, List

from beanie import PydanticObjectId
from bson import DBRef
from fastapi import APIRouter, Depends, Query

from ...models.audit_log import AuditLog
from ...models.auth import DeliveryPartner, KycStatus, Region, Role, User
from ...models.review import Review
from ...models.staff import StoreType
from ....food.models.restaurant import Restaurant
from ....services import dashboard as svc
from ....services.auth_dependencies import require_role
from ....services.staff import get_staff_store_ids

router = APIRouter(prefix="/dashboard")

Days = Query(7, ge=1, le=90)


def _names(restaurants: List[svc.RestaurantLite]) -> Dict[str, svc.RestaurantLite]:
    return {str(r.id): r for r in restaurants}


async def _partner_leaderboard(rows: List[dict], limit: int = 5) -> List[dict]:
    top = rows[:limit]
    if not top:
        return []
    partners = await DeliveryPartner.find({"_id": {"$in": [r["_id"] for r in top]}}, fetch_links=True).to_list()
    by_id = {str(p.id): p for p in partners}
    result = []
    for row in top:
        p = by_id.get(str(row["_id"]))
        user = getattr(p, "user", None) if p else None
        result.append({
            "partner_id": str(row["_id"]),
            "name": getattr(user, "name", None) or (p.partner if p else "Unknown"),
            "city": p.city if p else None,
            "rating": p.rating if p else 0.0,
            "deliveries": row["deliveries"],
        })
    return result


async def _scoped_dashboard(restaurants: List[svc.RestaurantLite], days: int) -> dict:
    ids = [r.id for r in restaurants]
    # An empty scope must stay empty - restaurant_ids=None would mean "everything".
    analytics = await svc.build_order_analytics(ids, days)
    names = _names(restaurants)
    by_restaurant = analytics.pop("_by_restaurant")
    recent = analytics.pop("_recent")
    partners = analytics.pop("_partners")
    analytics["top_restaurants"] = svc.restaurant_leaderboard(by_restaurant, names)
    analytics["recent_orders"] = svc.recent_orders(recent, names)
    analytics["top_partners"] = await _partner_leaderboard(partners)
    analytics["_by_restaurant_rows"] = by_restaurant
    return analytics


@router.get("/super-admin")
async def super_admin_dashboard(days: int = Days, user=Depends(require_role(Role.SUPER_ADMIN))):
    restaurants = await svc.restaurants_for_ids()
    names = _names(restaurants)
    analytics = await svc.build_order_analytics(None, days)
    by_restaurant = analytics.pop("_by_restaurant")
    recent = analytics.pop("_recent")
    partner_rows = analytics.pop("_partners")
    analytics["top_restaurants"] = svc.restaurant_leaderboard(by_restaurant, names)
    analytics["recent_orders"] = svc.recent_orders(recent, names)
    analytics["top_partners"] = await _partner_leaderboard(partner_rows)

    start = datetime.now(timezone.utc) - timedelta(days=days)
    regions = await Region.find_all().to_list()
    region_map = await svc.restaurants_in_regions(regions)
    revenue_by_restaurant = {str(r["_id"]): r for r in by_restaurant}
    region_board = []
    for region in regions:
        members = region_map.get(str(region.id), [])
        rows = [revenue_by_restaurant[str(m.id)] for m in members if str(m.id) in revenue_by_restaurant]
        region_board.append({
            "region_id": str(region.id),
            "name": region.name,
            "code": region.code,
            "is_active": region.is_active,
            "admins": len(region.admins),
            "restaurants": len(members),
            "orders": sum(r["orders"] for r in rows),
            "revenue": round(sum(r["revenue"] for r in rows), 2),
        })
    region_board.sort(key=lambda r: -r["revenue"])

    partners_total = await DeliveryPartner.find_all().count()
    analytics["platform"] = {
        "customers": await User.find({"roles": Role.CUSTOMER.value}).count(),
        "new_customers": await User.find({"roles": Role.CUSTOMER.value, "created_at": {"$gte": start}}).count(),
        "sellers": await User.find({"roles": Role.SELLER.value}).count(),
        "admins": await User.find({"roles": Role.ADMIN.value}).count(),
        "regions": len(regions),
        "active_regions": sum(1 for r in regions if r.is_active),
        "restaurants": len(restaurants),
        "restaurants_by_status": svc.restaurant_status_counts(restaurants),
        "restaurants_open_now": sum(1 for r in restaurants if r.is_open),
        "pending_onboarding": sum(1 for r in restaurants if r.status == "pending"),
        "commission_earned": svc.commission_earned(by_restaurant, names),
        "delivery_partners": {
            "total": partners_total,
            "available": await DeliveryPartner.find({"availability": True, "is_suspended": {"$ne": True}}).count(),
            "suspended": await DeliveryPartner.find({"is_suspended": True}).count(),
            "kyc_pending": await DeliveryPartner.find({"kyc_status": KycStatus.PENDING.value}).count(),
        },
    }
    analytics["regions"] = region_board[:8]
    logs = await AuditLog.find_all().sort("-created_at").limit(6).to_list()
    analytics["recent_activity"] = [
        {"id": str(l.id), "actor": l.actor_name or str(l.actor_id), "role": l.actor_role, "description": l.description, "created_at": l.created_at}
        for l in logs
    ]
    return analytics


@router.get("/admin")
async def admin_dashboard(days: int = Days, user=Depends(require_role(Role.ADMIN))):
    uid = str(user["id"])
    regions = await Region.find({"admins": uid}).to_list()
    region_map = await svc.restaurants_in_regions(regions)
    seen: Dict[str, svc.RestaurantLite] = {}
    for members in region_map.values():
        for r in members:
            seen[str(r.id)] = r
    restaurants = list(seen.values())

    analytics = await _scoped_dashboard(restaurants, days)
    by_restaurant = analytics.pop("_by_restaurant_rows")
    revenue_by_restaurant = {str(r["_id"]): r for r in by_restaurant}

    region_board = []
    for region in regions:
        members = region_map.get(str(region.id), [])
        rows = [revenue_by_restaurant[str(m.id)] for m in members if str(m.id) in revenue_by_restaurant]
        region_board.append({
            "region_id": str(region.id),
            "name": region.name,
            "code": region.code,
            "is_active": region.is_active,
            "restaurants": len(members),
            "orders": sum(r["orders"] for r in rows),
            "revenue": round(sum(r["revenue"] for r in rows), 2),
        })
    pending = sorted((r for r in restaurants if r.status == "pending"), key=lambda r: r.created_at or datetime.min.replace(tzinfo=timezone.utc))
    analytics["regions"] = region_board
    analytics["restaurants"] = {
        "total": len(restaurants),
        "open_now": sum(1 for r in restaurants if r.is_open),
        "by_status": svc.restaurant_status_counts(restaurants),
    }
    analytics["pending_approvals"] = [
        {"restaurant_id": str(r.id), "name": r.name, "submitted_at": r.created_at} for r in pending[:6]
    ]
    analytics["commission_earned"] = svc.commission_earned(by_restaurant, _names(restaurants))
    return analytics


async def _owner_dashboard(restaurants: List[svc.RestaurantLite], days: int) -> dict:
    analytics = await _scoped_dashboard(restaurants, days)
    by_restaurant = analytics.pop("_by_restaurant_rows")
    stats = {str(r["_id"]): r for r in by_restaurant}
    names = _names(restaurants)

    table = []
    for r in restaurants:
        s = stats.get(str(r.id), {})
        table.append({
            "restaurant_id": str(r.id),
            "name": r.name,
            "status": r.status,
            "is_open": bool(r.is_open),
            "rating": round(r.rating or 0.0, 2),
            "review_count": r.review_count or 0,
            "orders": s.get("orders", 0),
            "delivered": s.get("delivered", 0),
            "revenue": round(s.get("revenue", 0.0), 2),
        })
    table.sort(key=lambda r: -r["revenue"])

    gross = analytics["kpis"]["revenue"]
    commission = svc.commission_earned(by_restaurant, names)
    ids = [r.id for r in restaurants]
    unreplied = await Review.find({"restaurant.$id": {"$in": ids}, "merchant_reply": None, "status": "published"}).count() if ids else 0
    total_reviews = sum(r.review_count or 0 for r in restaurants)
    weighted = sum((r.rating or 0.0) * (r.review_count or 0) for r in restaurants)

    analytics["restaurants"] = table
    analytics["finance"] = {"gross_sales": gross, "commission": commission, "net_earnings": round(gross - commission, 2)}
    analytics["reviews"] = {
        "average_rating": round(weighted / total_reviews, 2) if total_reviews else 0.0,
        "total": total_reviews,
        "awaiting_reply": unreplied,
    }
    return analytics


@router.get("/seller")
async def seller_dashboard(days: int = Days, user=Depends(require_role(Role.SELLER))):
    owned = await Restaurant.find({"owner": DBRef("users", PydanticObjectId(user["id"]))}).project(svc.RestaurantLite).to_list()
    return await _owner_dashboard(owned, days)


@router.get("/store-manager")
async def store_manager_dashboard(days: int = Days, user=Depends(require_role(Role.STORE_MANAGER))):
    ids = await get_staff_store_ids(user["id"], Role.STORE_MANAGER, StoreType.RESTAURANT)
    managed = await svc.restaurants_for_ids(ids) if ids else []
    return await _owner_dashboard(managed, days)
