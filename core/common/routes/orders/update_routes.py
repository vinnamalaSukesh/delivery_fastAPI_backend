from fastapi import APIRouter, Depends, Body
from typing import Optional
from pydantic import BaseModel
from core.common.models.address import Address as AddressDoc
from ...models.order import Order, OrderStatus, PaymentStatus, RestaurantOrder, OrderItem, OrderType, StatusUpdate
from ...models.globals import Config, PaymentGateway
from ...models.coupons import (
    Wallet, Coupon, DiscountType, Transaction, TransactionType,
    TransactionStatus, TransactionTo, TransactionSource, TransactionDestination,
)
from ...models.auth import User, Role
from ...models.staff import StoreType
from ....food.models.restaurant import Restaurant
from ....food.models.menu import MenuItem
from ....services.jwt import getCurrentUserId
from ....services.http import *
from ....services.staff import is_store_staff
from ....services.audit import log_admin_action
from ....services.auth_dependencies import require_role
from ...schemas.orders import OrderCreate
from ....services.payments import create_order as create_payment_order, verify_payment
from bson import DBRef
from beanie import PydanticObjectId
from datetime import datetime, timezone
import random
import logging

logger = logging.getLogger(__name__)
router = APIRouter()

# Money is compared with a small tolerance to absorb float rounding from the client.
PRICE_TOLERANCE = 0.01


async def mark_order_paid(order: Order, order_id: str, transaction_id: str):
    """Shared by the client-driven /verify-payment route and the Razorpay webhook."""
    order.payment_status = PaymentStatus.PAID
    order.transaction_id = transaction_id
    order.status = OrderStatus.PENDING
    order.updated_at = datetime.now(timezone.utc)
    await order.save()

    restaurant_orders = await RestaurantOrder.find(
        RestaurantOrder.order == DBRef('orders', PydanticObjectId(order_id))
    ).to_list()

    for restaurant_order in restaurant_orders:
        restaurant_order.status = OrderStatus.PENDING
        await restaurant_order.save()

    # Send payment confirmation email in the background
    try:
        user_doc = await order.user.fetch()
        if user_doc and user_doc.email:
            # send_payment_confirmation_email.delay(
            #     user_email=user_doc.email,
            #     user_name=user_doc.full_name or user_doc.email.split('@')[0],
            #     order_id=str(order.id),
            #     order_total=float(order.final_price)
            # )
            logger.info(f"Payment confirmation email task queued for order {order.id}")
    except Exception as e:
        # Log error but don't fail the payment verification
        logger.error(f"Failed to queue payment confirmation email: {str(e)}")


# Status changes a restaurant/seller can make directly on their sub-order.
# Driver assignment / out-for-delivery / final delivery for delivery orders are
# owned by the delivery-partner flow, not the restaurant.
RESTAURANT_ORDER_TRANSITIONS = {
    OrderStatus.PENDING: {OrderStatus.ACCEPTED, OrderStatus.REJECTED},
    OrderStatus.ACCEPTED: {OrderStatus.PREPARING, OrderStatus.CANCELLED},
    OrderStatus.PREPARING: {OrderStatus.READY_FOR_PICKUP, OrderStatus.CANCELLED},
    # Take-away orders are picked up by the customer directly from the restaurant.
    OrderStatus.READY_FOR_PICKUP: {OrderStatus.DELIVERED},
}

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


class OrderStatusUpdate(BaseModel):
    status: OrderStatus


async def _sync_parent_order_status(order_id: PydanticObjectId):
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


def _matches(a: float, b: float) -> bool:
    return abs(float(a) - float(b)) <= PRICE_TOLERANCE


def _to_utc(dt):
    """Treat naive datetimes as UTC so coupon date checks never blow up on tz mismatch."""
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _resolve_unit_price(variant) -> float:
    """The authoritative unit price of a variant: discounted price when set, else list price."""
    if variant.discount_price and variant.discount_price > 0:
        return variant.discount_price
    return variant.price


def _compute_coupon_discount(coupon: Coupon, items_price: float, delivery_fee: float) -> float:
    if coupon.discount_type == DiscountType.PERCENTAGE:
        discount = items_price * (coupon.discount_value / 100.0)
        if coupon.max_discount_amount:
            discount = min(discount, coupon.max_discount_amount)
    elif coupon.discount_type == DiscountType.FLAT_AMOUNT:
        discount = coupon.discount_value
        if coupon.max_discount_amount:
            discount = min(discount, coupon.max_discount_amount)
        discount = min(discount, items_price)  # never discount more than the cart is worth
    elif coupon.discount_type == DiscountType.FREE_DELIVERY:
        discount = delivery_fee
    else:
        discount = 0.0
    return round(max(discount, 0.0), 2)


async def _apply_wallet_and_coupon(order_doc: Order, user_id: str):
    """Debit the customer's wallet and increment coupon usage at order placement.

    Applied for every order (COD and online) the moment it's placed, so the
    reserved wallet balance can't be spent elsewhere while an online payment is
    pending. Abandoned awaiting-payment orders are cancelled and refunded later
    by a scheduled job (to be added).
    Idempotent per order via the wallet transaction's unique idempotency key.
    Best-effort: failures are logged, never raised, so they can't undo a placed order.
    """
    now = datetime.now(timezone.utc)
    user_ref = DBRef('users', PydanticObjectId(user_id))

    # ---- wallet debit ----
    if order_doc.wallet_amount_used and order_doc.wallet_amount_used > 0:
        idem_key = f"wallet-debit-{order_doc.id}"
        try:
            already = await Transaction.find_one(Transaction.idempotency_key == idem_key)
            if already is None:
                wallet = await Wallet.find_one({"user": user_ref})
                available = wallet.balance if wallet else 0.0
                debit = order_doc.wallet_amount_used
                if available + PRICE_TOLERANCE < debit:
                    # Balance dropped since the order was placed (concurrent spend).
                    logger.warning(
                        f"Wallet balance {available} < requested debit {debit} "
                        f"for order {order_doc.id}; capping debit to available."
                    )
                    debit = available
                if wallet and debit > 0:
                    wallet.balance = round(wallet.balance - debit, 2)
                    wallet.last_updated = now
                    await wallet.save()
                    await Transaction(
                        user=user_ref,
                        amount=debit,
                        currency=order_doc.currency,
                        transaction_type=TransactionType.DEBIT,
                        transaction_to=TransactionTo.SELLER,
                        source=TransactionSource.ORDER_PAYMENT,
                        destination=TransactionDestination.ORDER,
                        status=TransactionStatus.SUCCESSFUL,
                        idempotency_key=idem_key,
                        transaction_id=idem_key,
                        gateway="wallet",
                        reference_id=str(order_doc.id),
                        description=f"Wallet debit for order {order_doc.id}",
                        created_at=now,
                        updated_at=now,
                    ).insert()
        except Exception as e:
            logger.error(f"Wallet debit failed for order {order_doc.id}: {e}")

    # ---- coupon usage increment ----
    if order_doc.coupon_code:
        try:
            coupon = await Coupon.find_one(Coupon.code == order_doc.coupon_code)
            if coupon:
                coupon.total_used += 1
                await coupon.save()
        except Exception as e:
            logger.error(f"Coupon usage increment failed for order {order_doc.id}: {e}")

@router.post('/create')
async def create_order(user: User = Depends(getCurrentUserId), order: OrderCreate = Body(...)):
    if not user:
        return UnauthorizedError('User not authenticated')
    
    # ------------------------------------------------------------------
    # 1) MENU validation — recompute every line from the DB, never trust
    #    the client's prices. Any drift => MENU_MISMATCH (frontend should
    #    refetch the menu and rebuild the cart).
    # ------------------------------------------------------------------
    items_restaurant_map = {}
    server_items_price = 0.0
    for item in order.items:
        menu_item = await MenuItem.get(item.item)
        if not menu_item:
            return NotFoundError(f'Menu item with id {item.item} not found')

        if not menu_item.is_available:
            return ValidationMismatchError(
                f'"{menu_item.name}" is no longer available.',
                'MENU_MISMATCH',
                {'item': str(menu_item.id)},
            )

        # Price lives on the variant, so a matching, in-stock variant is required.
        variant = next((v for v in menu_item.variants if v.name == item.variant), None)
        if variant is None:
            return ValidationMismatchError(
                f'The selected option for "{menu_item.name}" is no longer available.',
                'MENU_MISMATCH',
                {'item': str(menu_item.id), 'variant': item.variant},
            )
        if not variant.in_stock:
            return ValidationMismatchError(
                f'"{menu_item.name} ({variant.name})" is out of stock.',
                'MENU_MISMATCH',
                {'item': str(menu_item.id), 'variant': item.variant},
            )

        unit_price = _resolve_unit_price(variant)
        if not _matches(item.price, unit_price):
            return ValidationMismatchError(
                f'The price of "{menu_item.name}" has changed.',
                'MENU_MISMATCH',
                {'item': str(menu_item.id), 'variant': item.variant, 'price': unit_price},
            )

        # Validate every add-on against the variant's real add-on catalogue.
        addon_unit_total = 0.0
        for group in item.addons:
            menu_group = next((g for g in (variant.addon_groups or []) if g.name == group.name), None)
            if menu_group is None:
                return ValidationMismatchError(
                    f'An add-on for "{menu_item.name}" is no longer available.',
                    'MENU_MISMATCH',
                    {'item': str(menu_item.id), 'addon_group': group.name},
                )
            for addon in group.addons:
                menu_addon = next((a for a in menu_group.addons if a.name == addon.name), None)
                if menu_addon is None or not _matches(addon.price, menu_addon.price):
                    return ValidationMismatchError(
                        f'An add-on for "{menu_item.name}" has changed.',
                        'MENU_MISMATCH',
                        {'item': str(menu_item.id), 'addon': addon.name},
                    )
                addon_unit_total += menu_addon.price

        # Cart convention: (unit + add-ons) charged per quantity.
        server_items_price += (unit_price + addon_unit_total) * item.quantity

        restaurant_id = menu_item.restaurant.ref.id
        if restaurant_id not in items_restaurant_map:
            items_restaurant_map[restaurant_id] = []
        items_restaurant_map[restaurant_id].append({
            'item': DBRef('menu_items', PydanticObjectId(menu_item.id)),
            'name': menu_item.name,
            'variant': item.variant,
            'price': unit_price,          # server-authoritative
            'addon_unit_total': addon_unit_total,
            'quantity': item.quantity,
            'addons': item.addons,
            'metadata': {},
        })

    server_items_price = round(server_items_price, 2)
    if not _matches(order.items_price, server_items_price):
        return ValidationMismatchError(
            'Your cart total has changed. Please review your items.',
            'MENU_MISMATCH',
            {'items_price': server_items_price},
        )

    # ------------------------------------------------------------------
    # 2) COUPON validation — recompute the discount server-side.
    # ------------------------------------------------------------------
    server_coupon_discount = 0.0
    if order.coupon_code:
        coupon = await Coupon.find_one(Coupon.code == order.coupon_code)
        now = datetime.now(timezone.utc)
        if (
            coupon is None
            or not coupon.is_active
            or _to_utc(coupon.start_date) > now
            or _to_utc(coupon.end_date) < now
            or coupon.total_used >= coupon.total_usage_limit
        ):
            return ValidationMismatchError(
                'This coupon is no longer valid.',
                'COUPON_MISMATCH',
                {'coupon_code': order.coupon_code},
            )
        if server_items_price < coupon.min_order_value:
            return ValidationMismatchError(
                f'This coupon needs a minimum order of {coupon.min_order_value}.',
                'COUPON_MISMATCH',
                {'coupon_code': order.coupon_code, 'min_order_value': coupon.min_order_value},
            )
        server_coupon_discount = _compute_coupon_discount(coupon, server_items_price, order.delivery_fee)

    if not _matches(order.coupon_discount, server_coupon_discount):
        return ValidationMismatchError(
            'The coupon discount has changed.',
            'COUPON_MISMATCH',
            {'coupon_code': order.coupon_code, 'coupon_discount': server_coupon_discount},
        )

    # ------------------------------------------------------------------
    # 3) WALLET validation — cannot exceed the balance or the payable amount.
    # ------------------------------------------------------------------
    total_price = round(
        server_items_price + order.tax_fee + order.delivery_fee + order.platform_fee, 2
    )
    payable_before_wallet = round(total_price - server_coupon_discount, 2)

    wallet = await Wallet.find_one({"user": DBRef('users', PydanticObjectId(user['id']))})
    wallet_balance = wallet.balance if wallet else 0.0
    if order.wallet_amount_used < 0 or order.wallet_amount_used > wallet_balance + PRICE_TOLERANCE:
        return ValidationMismatchError(
            'Insufficient wallet balance.',
            'WALLET_MISMATCH',
            {'wallet_balance': wallet_balance},
        )
    if order.wallet_amount_used > payable_before_wallet + PRICE_TOLERANCE:
        return ValidationMismatchError(
            'Wallet amount exceeds the payable amount.',
            'WALLET_MISMATCH',
            {'max_wallet_usable': payable_before_wallet},
        )

    final_price = round(payable_before_wallet - order.wallet_amount_used, 2)

    address_doc = await AddressDoc.get(PydanticObjectId(order.address_id)) if order.address_id else None

    # Determine order status based on payment method
    is_cod = order.payment_method.lower() == 'cod' or order.payment_method.lower() == 'cash'
    order_status = OrderStatus.PENDING if is_cod else OrderStatus.AWAITING_PAYMENT

    parent_order = Order(
        user = DBRef('users', PydanticObjectId(user['id'])),
        items_price = server_items_price,
        tax_fee = order.tax_fee,
        delivery_fee = order.delivery_fee,
        platform_fee = order.platform_fee,
        coupons_discount = server_coupon_discount,
        coupon_code = order.coupon_code,
        wallet_amount_used = order.wallet_amount_used,
        total_price = total_price,
        final_price = final_price,
        payment_method = 'cash' if is_cod else order.payment_method,
        payment_status = PaymentStatus.PENDING,
        transaction_id = None,
        order_type = order.order_type,
        order_for = order.order_for,
        status = order_status,
        instructions = order.instructions,
        created_at = datetime.now(timezone.utc),
        updated_at = datetime.now(timezone.utc),
    )
    await parent_order.insert()

    try:
        for restaurant_id, items in items_restaurant_map.items():
            restaurant = await Restaurant.get(restaurant_id)
            if not restaurant:
                await parent_order.delete()
                return NotFoundError(f'Restaurant with id {restaurant_id} not found')

            order_items = []
            restaurant_total = 0.0
            
            for item_data in items:
                line_price = item_data['price'] + item_data['addon_unit_total']
                restaurant_total += line_price * item_data['quantity']

                order_items.append(OrderItem(
                    item=item_data['item'],
                    name=item_data['name'],
                    variant=item_data['variant'],
                    price=item_data['price'],
                    quantity=item_data['quantity'],
                    addons=item_data['addons'],
                    metadata=item_data['metadata']
                ))

            restaurant_order = RestaurantOrder(
                restaurant = DBRef('restaurants', restaurant_id),
                order = DBRef('orders', parent_order.id),
                status = order_status,
                items = order_items,
                total_price = restaurant_total,
                delivery_address = {
                    "full_address": address_doc.full_address,
                    "landmark": address_doc.landmark,
                    "city": address_doc.city,
                    "state": address_doc.state,
                    "pincode": address_doc.pincode,
                    "location": address_doc.location,
                } if address_doc else None,
                pickup_time = order.pickup_time if order.order_type == OrderType.TAKE_AWAY else None,
                otp = str(random.randint(1000, 9999)),
                created_at = datetime.now(timezone.utc),
            )
            await restaurant_order.insert()
    except Exception as e:
        await parent_order.delete()
        raise e

    # Reserve wallet + coupon at placement time (for online orders too), so the
    # balance can't be spent elsewhere while the payment gateway is open.
    # Abandoned awaiting-payment orders are cancelled+refunded later by a cron job.
    await _apply_wallet_and_coupon(parent_order, user['id'])

    # If payment method is not COD, create payment order
    if not is_cod:
        try:
            global_config = await Config.get_instance()
            gateway = global_config.payment_gateway

            # PayPal doesn't support INR (our default store currency) for
            # checkout, so route PayPal orders through USD instead. This is a
            # testing-only stand-in, not a real FX conversion.
            payment_currency = 'USD' if gateway == PaymentGateway.PAYPAL else parent_order.currency

            payment_order = await create_payment_order(
                amount=int(parent_order.final_price),
                currency=payment_currency,
                receipt=str(parent_order.id)
            )

            base_response = {
                'message': 'Order created successfully. Please complete the payment.',
                'order_id': str(parent_order.id),
                'payment_required': True,
                'gateway': gateway.value,
            }

            if gateway == PaymentGateway.STRIPE:
                base_response.update({
                    'checkout_url': payment_order['url'],
                    'session_id': payment_order['id'],
                    'amount': payment_order['amount'],  # already in the smallest unit
                    'currency': payment_order['currency'],
                })
            elif gateway == PaymentGateway.PAYPAL:
                # PayPal's order response has no flat amount/currency fields (they're
                # nested under purchase_units), so use the authoritative order totals.
                base_response.update({
                    'client_id': global_config.paypal_key_id,
                    'paypal_order_id': payment_order['id'],
                    'amount': parent_order.final_price,
                    'currency': payment_currency,
                })
            else:  # RAZORPAY
                base_response.update({
                    'key_id': global_config.razorpay_key_id,
                    'razorpay_order_id': payment_order['id'],
                    'amount': payment_order['amount'],  # already in the smallest unit (paise)
                    'currency': payment_order['currency'],
                })

            base_response['payment_order'] = payment_order
            return base_response
        except Exception as e:
            # If payment order creation fails, delete the order
            await parent_order.delete()
            logger.error(f'Failed to create payment order: {e}')
            return InternalServerError(f'Failed to create payment order: {str(e)}')
    
    return {
        'message': 'Order created successfully',
        'order_id': str(parent_order.id),
        'payment_required': False
    }

@router.post('/create-payment-order')
async def create_payment_order_endpoint():
    #end point to test payment order creation
    try:
        payment_order = await create_payment_order(
            amount=100,  # Example amount
            currency='USD', # Standard PayPal Sandbox accounts typically only support USD natively
            receipt='test_receipt_123'
        )
        return {
            'message': 'Payment order created successfully',
            'payment_order': payment_order
        }
    except Exception as e:
        return {'error': f'Failed to create payment order: {str(e)}'}

@router.post('/verify-payment')
async def verify_order_payment(
    order_id: str = Body(...),
    razorpay_payment_id: Optional[str] = Body(None),
    razorpay_order_id: Optional[str] = Body(None),
    razorpay_signature: Optional[str] = Body(None),
    stripe_session_id: Optional[str] = Body(None),
    paypal_order_id: Optional[str] = Body(None),
    user: User = Depends(getCurrentUserId)
):
    """
    Verify payment and send confirmation email
    """
    if not user:
        return UnauthorizedError('User not authenticated')

    try:
        # Get the order (order_id is our internal Order id)
        order = await Order.find_one(
            Order.id == PydanticObjectId(order_id),
            Order.user == DBRef('users', PydanticObjectId(user['id']))
        )
        if not order:
            return NotFoundError(f'Order with id {order_id} not found')

        # Idempotency: if this order was already marked paid, don't process again
        if order.payment_status == PaymentStatus.PAID:
            return {
                'message': 'Payment already verified',
                'order_id': str(order.id),
                'status': 'paid'
            }

        global_config = await Config.get_instance()
        gateway = global_config.payment_gateway

        if gateway == PaymentGateway.STRIPE:
            if not stripe_session_id:
                return BadRequestError('stripe_session_id is required')
            transaction_id = stripe_session_id
            payment_verified = await verify_payment(
                payment_id=stripe_session_id,
                order_id=None,
                signature=None
            )
        elif gateway == PaymentGateway.PAYPAL:
            if not paypal_order_id:
                return BadRequestError('paypal_order_id is required')
            transaction_id = paypal_order_id
            payment_verified = await verify_payment(
                payment_id=paypal_order_id,
                order_id=None,
                signature=None
            )
        else:  # RAZORPAY
            if not (razorpay_payment_id and razorpay_order_id and razorpay_signature):
                return BadRequestError('razorpay_payment_id, razorpay_order_id and razorpay_signature are required')
            transaction_id = razorpay_payment_id
            # Verify signature against the gateway (Razorpay) order id, not our Mongo id
            payment_verified = await verify_payment(
                payment_id=razorpay_payment_id,
                order_id=razorpay_order_id,
                signature=razorpay_signature
            )

        if not payment_verified:
            return BadRequestError('Payment verification failed')

        await mark_order_paid(order, order_id, transaction_id)

        return {
            'message': 'Payment verified successfully',
            'order_id': str(order.id),
            'status': 'paid'
        }
        
    except Exception as e:
        logger.error(f"Error verifying payment: {str(e)}")
        return InternalServerError(f'Payment verification failed: {str(e)}')

@router.put('/restaurant-order/{restaurant_order_id}/status')
async def update_restaurant_order_status(
    restaurant_order_id: str,
    payload: OrderStatusUpdate = Body(...),
    user: User = Depends(require_role(
        Role.SELLER, Role.STORE_MANAGER, Role.STAFF, Role.ADMIN,
        message="You are not authorized to update order status.",
    )),
):
    """Restaurant/seller staff move a sub-order through its fulfillment states
    (accept, reject, preparing, ready_for_pickup, cancel; take-away orders can
    also be marked delivered directly once ready). Delivery-partner-owned
    states (driver_assigned, out_for_delivery) are out of scope here.
    """
    restaurant_order = await RestaurantOrder.get(PydanticObjectId(restaurant_order_id))
    if not restaurant_order:
        return NotFoundError(f'Order with id {restaurant_order_id} not found')

    restaurant = await Restaurant.get(restaurant_order.restaurant.ref.id)
    if not restaurant:
        return NotFoundError('Restaurant not found for this order')

    is_authorized = Role.ADMIN in user['roles'] or restaurant.owner.ref.id == user['id'] or await is_store_staff(
        user['id'], restaurant.id, StoreType.RESTAURANT, roles=[Role.STORE_MANAGER, Role.STAFF]
    )
    if not is_authorized:
        return UnauthorizedError('You are not authorized to update orders for this restaurant.')

    current_status = restaurant_order.status
    new_status = payload.status

    if new_status == OrderStatus.DELIVERED and current_status == OrderStatus.READY_FOR_PICKUP:
        parent_order = await Order.get(restaurant_order.order.ref.id)
        if not parent_order or parent_order.order_type != OrderType.TAKE_AWAY:
            return ValidationMismatchError(
                'Only take-away orders can be marked delivered directly by the restaurant.',
                'STATUS_TRANSITION_INVALID',
                {'current_status': current_status.value, 'requested_status': new_status.value},
            )
    elif new_status not in RESTAURANT_ORDER_TRANSITIONS.get(current_status, set()):
        return ValidationMismatchError(
            f'Cannot move order from "{current_status.value}" to "{new_status.value}".',
            'STATUS_TRANSITION_INVALID',
            {
                'current_status': current_status.value,
                'allowed_next': [s.value for s in RESTAURANT_ORDER_TRANSITIONS.get(current_status, set())],
            },
        )

    now = datetime.now(timezone.utc)
    restaurant_order.status = new_status
    restaurant_order.update_status.append(StatusUpdate(status=new_status, timestamp=now))
    await restaurant_order.save()

    await _sync_parent_order_status(restaurant_order.order.ref.id)

    if Role.ADMIN in user['roles']:
        await log_admin_action(
            user, action="order.status.override", entity_type="restaurant_order", entity_id=restaurant_order.id,
            description=f"Overrode order status from {current_status} to {new_status}"
        )

    return {
        'message': 'Order status updated successfully',
        'restaurant_order_id': str(restaurant_order.id),
        'status': new_status.value,
    }