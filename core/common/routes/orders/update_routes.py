from fastapi import APIRouter, Depends, Body
from typing import Optional
from core.common.models.address import Address as AddressDoc
from ...models.order import Order, OrderStatus, PaymentStatus, RestaurantOrder, OrderItem
from ...models.auth import User
from ....food.models.restaurant import Restaurant
from ....food.models.menu import MenuItem
from ....services.jwt import getCurrentUserId
from ....services.http import *
from ...schemas.orders import OrderCreate
from ....services.payments import create_order as create_payment_order, verify_payment
from bson import DBRef
from beanie import PydanticObjectId
from datetime import datetime, timezone
import random
import logging

logger = logging.getLogger(__name__)
router = APIRouter()

@router.post('/create')
async def create_order(user: User = Depends(getCurrentUserId), order: OrderCreate = Body(...)):
    if not user:
        return UnauthorizedError('User not authenticated')
    
    items_restaurant_map = {}
    for item in order.items:
        menu_item = await MenuItem.get(item.item)
        if not menu_item:
            return NotFoundError(f'Menu item with id {item.item} not found')
        restaurant_id = menu_item.restaurant.ref.id
        if restaurant_id not in items_restaurant_map:
            items_restaurant_map[restaurant_id] = []
        items_restaurant_map[restaurant_id].append({
            'item': DBRef('menu_items', PydanticObjectId(menu_item.id)),
            'name': menu_item.name,
            'variant': item.variant,
            'price': item.price,
            'quantity': item.quantity,
            'addons': item.addons,
            'metadata': {}, 
        })
    
    address_doc = await AddressDoc.get(PydanticObjectId(order.address_id)) if order.address_id else None

    # Determine order status based on payment method
    is_cod = order.payment_method.lower() == 'cod' or order.payment_method.lower() == 'cash'
    order_status = OrderStatus.PENDING if is_cod else OrderStatus.AWAITING_PAYMENT
    
    parent_order = Order(
        user = DBRef('users', PydanticObjectId(user['id'])),
        items_price = order.items_price,
        tax_fee = order.tax_fee,
        delivery_fee = order.delivery_fee,
        platform_fee = order.platform_fee,
        coupons_discount = order.coupons_discount,
        total_price = order.total_price,
        final_price = order.final_price,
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
                line_price = item_data['price']
                if item_data.get('addons'):
                    for group in item_data['addons']:
                        for addon in group.addons:
                            line_price += addon.price
                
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
                pickup_time = order.pickup_time if order.order_type == 'pickup' else None,
                otp = str(random.randint(1000, 9999)),
                created_at = datetime.now(timezone.utc),
            )
            await restaurant_order.insert()
    except Exception as e:
        await parent_order.delete()
        raise e

    # If payment method is not COD, create payment order
    if not is_cod:
        try:
            payment_order = await create_payment_order(
                amount=int(parent_order.final_price),
                currency=parent_order.currency,
                receipt=str(parent_order.id)
            )
            return {
                'message': 'Order created successfully. Please complete the payment.',
                'order_id': str(parent_order.id),
                'payment_required': True,
                'payment_order': payment_order
            }
        except Exception as e:
            # If payment order creation fails, delete the order
            await parent_order.delete()
            return {'error': f'Failed to create payment order: {str(e)}'}
    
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
    payment_id: str = Body(...),
    signature: Optional[str] = Body(None),
    user: User = Depends(getCurrentUserId)
):
    """
    Verify payment and send confirmation email
    """
    if not user:
        return UnauthorizedError('User not authenticated')
    
    try:
        # Get the order
        order = await Order.find_one(
            Order.id == PydanticObjectId(order_id),
            Order.user == DBRef('users', PydanticObjectId(user['id']))
        )
        if not order:
            return NotFoundError(f'Order with id {order_id} not found')
        
        # Verify payment
        payment_verified = await verify_payment(payment_id, order_id, signature)
        if not payment_verified:
            return BadRequestError('Payment verification failed')
        
        # Update order status and payment details
        order.payment_status = PaymentStatus.PAID
        order.transaction_id = payment_id
        order.status = OrderStatus.PENDING
        order.updated_at = datetime.now(timezone.utc)
        await order.save()
        
        # Update all restaurant orders status
        restaurant_orders = await RestaurantOrder.find(
            RestaurantOrder.order == DBRef('orders', PydanticObjectId(order_id))
        ).to_list()
        
        for restaurant_order in restaurant_orders:
            restaurant_order.status = OrderStatus.PENDING
            await restaurant_order.save()
        
        # Send payment confirmation email in the background
        try:
            user_doc = await User.get(PydanticObjectId(user['id']))
            if user_doc and user_doc.email:
                send_payment_confirmation_email.delay(
                    user_email=user_doc.email,
                    user_name=user_doc.full_name or user_doc.email.split('@')[0],
                    order_id=str(order.id),
                    order_total=float(order.final_price)
                )
                logger.info(f"Payment confirmation email task queued for order {order.id}")
        except Exception as e:
            # Log error but don't fail the payment verification
            logger.error(f"Failed to queue payment confirmation email: {str(e)}")
        
        return {
            'message': 'Payment verified successfully',
            'order_id': str(order.id),
            'status': 'paid'
        }
        
    except Exception as e:
        logger.error(f"Error verifying payment: {str(e)}")
        return InternalServerError(f'Payment verification failed: {str(e)}')