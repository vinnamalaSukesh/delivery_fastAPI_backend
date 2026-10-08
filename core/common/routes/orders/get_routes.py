import asyncio
from fastapi import APIRouter, Depends, Query
from typing import List, Optional
from ...models.order import Order, OrderStatus, TableReservation
from ...models.auth import User
from ....services.jwt import getCurrentUserId
from ....services.http import *
from bson import DBRef
from beanie import PydanticObjectId
from beanie.operators import In
from datetime import datetime, timezone
router = APIRouter()


async def _expand_addresses(orders: List[Order]) -> None:
    """Orders hold their delivery address by id; resolve it so responses carry the
    address details (works for soft-deleted addresses too - they're never removed)."""
    await asyncio.gather(*(order.load_delivery_address() for order in orders))


@router.get("/customer")
async def get_orders(user: User = Depends(getCurrentUserId), limit: int = Query(10, ge=0), offset: int = Query(0, ge=0)):
    if not user:
        return UnauthorizedError('User not authenticated')
    orders = await Order.find(Order.user == DBRef('users', PydanticObjectId(user['id']))).limit(limit).skip(offset).to_list()
    await _expand_addresses(orders)
    reservations = await TableReservation.find(TableReservation.user == DBRef('users', PydanticObjectId(user['id']))).to_list()
    return { "orders": orders, "reservations": reservations }

@router.get("/customer/{order_id}")
async def get_order_details(order_id: str, user: User = Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError('User not authenticated')
    order = await Order.find_one(Order.id == PydanticObjectId(order_id), Order.user == DBRef('users', PydanticObjectId(user['id'])))
    if not order:
        return NotFoundError(f'Order with id {order_id} not found')
    await _expand_addresses([order])
    return { "order": order }

@router.get("/restaurant/{restaurant_id}")
async def get_restaurant_orders(
    restaurant_id: str,
    status: Optional[List[OrderStatus]] = Query(None),
    user: User = Depends(getCurrentUserId)
):
    if not user:
        return UnauthorizedError('User not authenticated')
    
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    
    if status:
        query_status = status
    else:
        query_status = [
            OrderStatus.PENDING, OrderStatus.ACCEPTED, OrderStatus.PREPARING,
            OrderStatus.READY_FOR_PICKUP, OrderStatus.DRIVER_ASSIGNED, OrderStatus.OUT_FOR_DELIVERY
        ]

    orders = await Order.find(
        Order.restaurant == DBRef('restaurants', PydanticObjectId(restaurant_id)),
        # Order.created_at >= today_start,
        In(Order.status, query_status)
    ).to_list()
    await _expand_addresses(orders)
    table_reservations = await TableReservation.find(TableReservation.restaurant == DBRef('restaurants', PydanticObjectId(restaurant_id))).to_list()
    return { "orders": orders, "reservations": table_reservations }
