from fastapi import APIRouter, Request, Header
from typing import Optional
from beanie import PydanticObjectId
import httpx
import logging

from ...models.globals import Config, PaymentGateway
from ...models.order import Order, PaymentStatus
from ..orders.update_routes import mark_order_paid
from ....config import settings
from ....services.http import *

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post('/webhooks/paypal')
async def paypal_webhook(
    request: Request,
    paypal_transmission_id: Optional[str] = Header(None),
    paypal_transmission_time: Optional[str] = Header(None),
    paypal_transmission_sig: Optional[str] = Header(None),
    paypal_cert_url: Optional[str] = Header(None),
    paypal_auth_algo: Optional[str] = Header(None),
):
    """
    PayPal calls this directly (no user session), so payment confirmation
    doesn't depend on the client staying on the page after checkout.
    Configure this URL in the PayPal Developer Dashboard (your app > Webhooks),
    subscribed to the "PAYMENT.CAPTURE.COMPLETED" event, and paste the webhook
    ID it gives you into `paypal_webhook_id` in the global config.

    Unlike Razorpay/Stripe, PayPal doesn't sign webhooks with a shared secret -
    verification requires calling PayPal's own verify-webhook-signature API.
    """
    global_config = await Config.get_instance()

    if global_config.payment_gateway != PaymentGateway.PAYPAL:
        return BadRequestError('PayPal is not the active payment gateway')

    if not global_config.paypal_key_id or not global_config.paypal_key_secret or not global_config.paypal_webhook_id:
        logger.error("PayPal webhook called but credentials/webhook id are not fully configured.")
        return BadRequestError('PayPal webhook is not fully configured')

    if not all([paypal_transmission_id, paypal_transmission_time, paypal_transmission_sig, paypal_cert_url, paypal_auth_algo]):
        return BadRequestError('Missing PayPal transmission headers')

    payload = await request.json()
    base_url = "https://api-m.paypal.com" if settings.is_production else "https://api-m.sandbox.paypal.com"

    async with httpx.AsyncClient() as client:
        auth = httpx.BasicAuth(global_config.paypal_key_id, global_config.paypal_key_secret)
        token_resp = await client.post(
            f"{base_url}/v1/oauth2/token",
            data={"grant_type": "client_credentials"},
            auth=auth,
        )
        try:
            token_resp.raise_for_status()
        except httpx.HTTPStatusError as e:
            logger.error(f"PayPal Auth failed while verifying webhook: {e.response.text}")
            return BadRequestError('Could not authenticate with PayPal')
        access_token = token_resp.json()["access_token"]

        verify_resp = await client.post(
            f"{base_url}/v1/notifications/verify-webhook-signature",
            json={
                "transmission_id": paypal_transmission_id,
                "transmission_time": paypal_transmission_time,
                "cert_url": paypal_cert_url,
                "auth_algo": paypal_auth_algo,
                "transmission_sig": paypal_transmission_sig,
                "webhook_id": global_config.paypal_webhook_id,
                "webhook_event": payload,
            },
            headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"},
        )
        try:
            verify_resp.raise_for_status()
        except httpx.HTTPStatusError as e:
            logger.error(f"PayPal webhook signature verification request failed: {e.response.text}")
            return BadRequestError('Could not verify webhook signature')

        if verify_resp.json().get("verification_status") != "SUCCESS":
            logger.warning("PayPal webhook signature verification failed.")
            return BadRequestError('Invalid webhook signature')

    event_type = payload.get('event_type')
    if event_type != 'PAYMENT.CAPTURE.COMPLETED':
        return {'status': 'ignored', 'event': event_type}

    resource = payload.get('resource', {})
    # `custom_id` is our own Order document id, set on the purchase_unit when the PayPal order was created.
    receipt = resource.get('custom_id')
    capture_id = resource.get('id')

    if not receipt or not capture_id:
        logger.error(f"PayPal webhook missing custom_id/capture id: {payload}")
        return {'status': 'ignored', 'reason': 'missing receipt or capture id'}

    try:
        order = await Order.get(PydanticObjectId(receipt))
    except Exception:
        logger.error(f"PayPal webhook: invalid order id in custom_id: {receipt}")
        return {'status': 'ignored', 'reason': 'invalid order id'}

    if not order:
        logger.error(f"PayPal webhook: order {receipt} not found")
        return {'status': 'ignored', 'reason': 'order not found'}

    if order.payment_status == PaymentStatus.PAID:
        return {'status': 'already_processed'}

    await mark_order_paid(order, receipt, capture_id)
    return {'status': 'processed'}
