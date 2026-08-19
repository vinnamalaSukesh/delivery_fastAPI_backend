from fastapi import APIRouter, Request, Header
from typing import Optional
from beanie import PydanticObjectId
import stripe
import logging

from ...models.globals import Config, PaymentGateway
from ...models.order import Order, PaymentStatus
from ..orders.update_routes import mark_order_paid
from ....services.http import *

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post('/webhooks/stripe')
async def stripe_webhook(request: Request, stripe_signature: Optional[str] = Header(None)):
    """
    Stripe calls this directly (no user session), so payment confirmation
    doesn't depend on the client staying on the page after checkout.
    Configure this URL in the Stripe Dashboard (Developers > Webhooks),
    subscribed to the "payment_intent.succeeded" event.
    """
    global_config = await Config.get_instance()

    if global_config.payment_gateway != PaymentGateway.STRIPE:
        return BadRequestError('Stripe is not the active payment gateway')

    if not global_config.stripe_webhook_secret:
        logger.error("Stripe webhook called but no webhook secret is configured.")
        return BadRequestError('Webhook secret not configured')

    if not stripe_signature:
        return BadRequestError('Missing Stripe-Signature header')

    body = await request.body()
    try:
        event = stripe.Webhook.construct_event(body, stripe_signature, global_config.stripe_webhook_secret)
    except (ValueError, stripe.error.SignatureVerificationError):
        logger.warning("Stripe webhook signature verification failed.")
        return BadRequestError('Invalid webhook signature')

    if event['type'] != 'payment_intent.succeeded':
        return {'status': 'ignored', 'event': event['type']}

    payment_intent = event['data']['object']
    # `metadata.receipt` is our own Order document id, set when the PaymentIntent was created.
    receipt = payment_intent.get('metadata', {}).get('receipt')
    payment_id = payment_intent.get('id')

    if not receipt or not payment_id:
        logger.error(f"Stripe webhook missing receipt/payment intent id: {payment_intent}")
        return {'status': 'ignored', 'reason': 'missing receipt or payment id'}

    try:
        order = await Order.get(PydanticObjectId(receipt))
    except Exception:
        logger.error(f"Stripe webhook: invalid order id in metadata: {receipt}")
        return {'status': 'ignored', 'reason': 'invalid order id'}

    if not order:
        logger.error(f"Stripe webhook: order {receipt} not found")
        return {'status': 'ignored', 'reason': 'order not found'}

    if order.payment_status == PaymentStatus.PAID:
        return {'status': 'already_processed'}

    await mark_order_paid(order, receipt, payment_id)
    return {'status': 'processed'}
