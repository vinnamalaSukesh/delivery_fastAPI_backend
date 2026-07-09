from fastapi import APIRouter, Request, Header
from typing import Optional
from beanie import PydanticObjectId
import razorpay
import logging

from ...models.globals import Config, PaymentGateway
from ...models.order import Order, PaymentStatus
from ..orders.update_routes import mark_order_paid
from ....services.http import *

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post('/webhooks/razorpay')
async def razorpay_webhook(request: Request, x_razorpay_signature: Optional[str] = Header(None)):
    """
    Razorpay calls this directly (no user session), so payment confirmation
    doesn't depend on the client staying on the page after checkout.
    Configure this URL + a webhook secret in the Razorpay Dashboard
    (Settings > Webhooks), subscribed to the "order.paid" event.
    """
    global_config = await Config.get_instance()

    if global_config.payment_gateway != PaymentGateway.RAZORPAY:
        return BadRequestError('Razorpay is not the active payment gateway')

    if not global_config.razorpay_webhook_secret:
        logger.error("Razorpay webhook called but no webhook secret is configured.")
        return BadRequestError('Webhook secret not configured')

    if not x_razorpay_signature:
        return BadRequestError('Missing X-Razorpay-Signature header')

    body = await request.body()
    client = razorpay.Client(auth=(global_config.razorpay_key_id or '', global_config.razorpay_key_secret or ''))
    try:
        client.utility.verify_webhook_signature(
            body.decode('utf-8'), x_razorpay_signature, global_config.razorpay_webhook_secret
        )
    except razorpay.errors.SignatureVerificationError:
        logger.warning("Razorpay webhook signature verification failed.")
        return BadRequestError('Invalid webhook signature')

    payload = await request.json()
    event = payload.get('event')

    if event != 'order.paid':
        return {'status': 'ignored', 'event': event}

    order_entity = payload.get('payload', {}).get('order', {}).get('entity', {})
    payment_entity = payload.get('payload', {}).get('payment', {}).get('entity', {})

    # `receipt` is our own Order document id, set when the Razorpay order was created.
    receipt = order_entity.get('receipt')
    payment_id = payment_entity.get('id')

    if not receipt or not payment_id:
        logger.error(f"Razorpay webhook missing receipt/payment id: {payload}")
        return {'status': 'ignored', 'reason': 'missing receipt or payment id'}

    try:
        order = await Order.get(PydanticObjectId(receipt))
    except Exception:
        logger.error(f"Razorpay webhook: invalid order id in receipt: {receipt}")
        return {'status': 'ignored', 'reason': 'invalid order id'}

    if not order:
        logger.error(f"Razorpay webhook: order {receipt} not found")
        return {'status': 'ignored', 'reason': 'order not found'}

    if order.payment_status == PaymentStatus.PAID:
        return {'status': 'already_processed'}

    await mark_order_paid(order, receipt, payment_id)
    return {'status': 'processed'}
