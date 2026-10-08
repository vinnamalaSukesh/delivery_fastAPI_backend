"""Delivery partner history screens: completed deliveries and the ratings customers
left for them. Read-only, gated to Role.DELIVERY_PERSON."""
from beanie import PydanticObjectId
from bson import DBRef
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from ....food.models.restaurant import Restaurant
from ....services.auth_dependencies import require_role
from ....services.http import *
from ...models.address import Address
from ...models.auth import DeliveryPartner, Role, User
from ...models.order import Order, OrderStatus
from ...models.review import Review

router = APIRouter()


class _IdOnly(BaseModel):
    """Projection so listing a partner's order ids doesn't load whole orders."""
    id: PydanticObjectId = Field(alias="_id")


async def _partner_for(user) -> DeliveryPartner | None:
    return await DeliveryPartner.find_one(DeliveryPartner.user == DBRef("users", user['id']))


def _delivered_by(partner: DeliveryPartner) -> dict:
    return {"delivery_partner.$id": partner.id, "status": OrderStatus.DELIVERED.value}


@router.get('/deliveries')
async def list_deliveries(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=50),
    user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can view their deliveries.")),
):
    """Newest first. `summary` covers every delivery, not just this page."""
    partner = await _partner_for(user)
    if not partner:
        return NotFoundError('Delivery partner profile not found')

    query = _delivered_by(partner)
    orders = await Order.find(query).sort("-delivery_time").skip(skip).limit(limit).to_list()

    restaurant_ids = {o.restaurant.ref.id for o in orders}
    address_ids = {o.delivery_address.ref.id for o in orders if o.delivery_address}
    restaurants = {r.id: r for r in await Restaurant.find({"_id": {"$in": list(restaurant_ids)}}).to_list()}
    addresses = {a.id: a for a in await Address.find({"_id": {"$in": list(address_ids)}}).to_list()}

    totals = await Order.aggregate(
        [{"$match": query}, {"$group": {"_id": None, "count": {"$sum": 1}, "earned": {"$sum": "$delivery_fee"}}}]
    ).to_list()
    total_count = totals[0]["count"] if totals else 0

    return {
        "summary": {"total_deliveries": total_count, "total_earned": totals[0]["earned"] if totals else 0.0},
        "has_more": skip + len(orders) < total_count,
        "deliveries": [
            {
                "order_id": str(o.id),
                "restaurant_name": restaurants[o.restaurant.ref.id].name if o.restaurant.ref.id in restaurants else None,
                "drop_address": addresses[o.delivery_address.ref.id].full_address
                if o.delivery_address and o.delivery_address.ref.id in addresses else None,
                "payout_amount": o.delivery_fee,
                "delivered_at": (o.delivery_time or o.updated_at).isoformat(),
                "picked_up_at": o.pickup_time.isoformat() if o.pickup_time else None,
            }
            for o in orders
        ],
    }


@router.get('/reviews')
async def list_my_reviews(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=50),
    user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can view their ratings.")),
):
    """Reviews on orders this partner delivered where the customer rated the delivery."""
    partner = await _partner_for(user)
    if not partner:
        return NotFoundError('Delivery partner profile not found')

    order_ids = [o.id for o in await Order.find(_delivered_by(partner)).project(_IdOnly).to_list()]
    query = {"order.$id": {"$in": order_ids}, "delivery_rating": {"$ne": None}, "status": "published"}

    reviews = await Review.find(query).sort("-created_at").skip(skip).limit(limit).to_list()
    user_ids = {r.user.ref.id for r in reviews}
    names = {u.id: (u.name or "Customer").split()[0] for u in await User.find({"_id": {"$in": list(user_ids)}}).to_list()}

    stats = await Review.aggregate(
        [{"$match": query}, {"$group": {"_id": "$delivery_rating", "count": {"$sum": 1}}}]
    ).to_list()
    distribution = {str(star): 0 for star in range(1, 6)}
    for row in stats:
        distribution[str(row["_id"])] = row["count"]
    total = sum(distribution.values())

    return {
        "summary": {
            "average": round(sum(int(s) * c for s, c in distribution.items()) / total, 2) if total else 0.0,
            "total": total,
            "distribution": distribution,
        },
        "has_more": skip + len(reviews) < total,
        "reviews": [
            {
                "id": str(r.id),
                "rating": r.delivery_rating,
                "text": r.text,
                "customer_name": names.get(r.user.ref.id, "Customer"),
                "created_at": r.created_at.isoformat(),
            }
            for r in reviews
        ],
    }
