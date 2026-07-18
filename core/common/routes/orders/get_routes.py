from fastapi import APIRouter, Depends, Query
from typing import List, Optional
from ...models.order import Order, RestaurantOrder, OrderStatus, TableReservation
from ...models.auth import User
from ....services.jwt import getCurrentUserId
from ....services.http import *
from bson import DBRef
from beanie import PydanticObjectId
from beanie.operators import In
from datetime import datetime, timezone
router = APIRouter()

@router.get("/customer")
async def get_orders(user: User = Depends(getCurrentUserId), limit: int = Query(10, ge=0), offset: int = Query(0, ge=0)):
    if not user:
        return UnauthorizedError('User not authenticated')
    orders = await Order.find(Order.user == DBRef('users', PydanticObjectId(user['id']))).limit(limit).skip(offset).to_list()
    restaurant_orders = await RestaurantOrder.find(In(RestaurantOrder.order, [DBRef('orders', PydanticObjectId(order.id)) for order in orders])).to_list()
    reservations = await TableReservation.find(TableReservation.user == DBRef('users', PydanticObjectId(user['id']))).to_list()
    return { "orders": orders,"sub_orders": restaurant_orders,  "reservations": reservations }

@router.get("/customer/{order_id}")
async def get_order_details(order_id: str, user: User = Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError('User not authenticated')
    order = await Order.find_one(Order.id == PydanticObjectId(order_id), Order.user == DBRef('users', PydanticObjectId(user['id'])))
    if not order:
        return NotFoundError(f'Order with id {order_id} not found')
    sub_orders = await RestaurantOrder.find(RestaurantOrder.order == DBRef('orders', PydanticObjectId(order_id))).to_list()
    return { "order": order, "sub_orders": sub_orders }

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

    orders = await RestaurantOrder.find(
        RestaurantOrder.restaurant == DBRef('restaurants', PydanticObjectId(restaurant_id)),
        # RestaurantOrder.created_at >= today_start,
        In(RestaurantOrder.status, query_status)
    ).to_list()
    table_reservations = await TableReservation.find(TableReservation.restaurant == DBRef('restaurants', PydanticObjectId(restaurant_id))).to_list()
    return { "orders": orders, "reservations": table_reservations }
