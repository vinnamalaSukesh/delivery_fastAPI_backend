"""Shared order-status helpers used by both the restaurant-facing status route
(core/common/routes/orders/update_routes.py) and the delivery-partner-facing
routes (core/common/routes/delivery/routes.py) - both need to recompute the
parent Order's aggregate status after moving a RestaurantOrder forward.
"""

from datetime import datetime, timezone

from bson import DBRef
from beanie import PydanticObjectId

from ..common.models.order import Order, OrderStatus, RestaurantOrder

TERMINAL_NEGATIVE_STATUSES = {
    OrderStatus.REJECTED, OrderStatus.CANCELLED, OrderStatus.REFUNDED, OrderStatus.FAILED,
}

# Used to derive the parent Order's overall status from its sub-orders: the
# least-progressed still-active sub-order status wins.
ORDER_STATUS_PROGRESSION = [
    OrderStatus.AWAITING_PAYMENT, OrderStatus.PENDING, OrderStatus.ACCEPTED,
    OrderStatus.PREPARING, OrderStatus.READY_FOR_PICKUP, OrderStatus.DRIVER_ASSIGNED,
    OrderStatus.OUT_FOR_DELIVERY, OrderStatus.DELIVERED,
]


async def sync_parent_order_status(order_id: PydanticObjectId):
    """Recompute the parent Order's status from its RestaurantOrder sub-orders.

    A sub-order that was individually rejected/cancelled shouldn't block the
    rest of a multi-restaurant cart from progressing, so it's excluded from
    the aggregate; if every sub-order ends up rejected/cancelled, the whole
    order is cancelled.
    """
    sub_orders = await RestaurantOrder.find(
        RestaurantOrder.order == DBRef('orders', order_id)
    ).to_list()
    if not sub_orders:
        return

    parent_order = await Order.get(order_id)
    if not parent_order:
        return

    active_statuses = [so.status for so in sub_orders if so.status not in TERMINAL_NEGATIVE_STATUSES]
    if not active_statuses:
        parent_order.status = OrderStatus.CANCELLED
    else:
        parent_order.status = min(active_statuses, key=ORDER_STATUS_PROGRESSION.index)

    parent_order.updated_at = datetime.now(timezone.utc)
    await parent_order.save()
