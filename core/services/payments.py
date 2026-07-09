from ..config import settings
from ..common.models.globals import Config, PaymentGateway
import razorpay
import stripe
import logging
import httpx
logger = logging.getLogger(__name__)

async def create_order(amount: int, currency: str, receipt: str):
    global_config = await Config.get_instance()
    if global_config.payment_gateway == PaymentGateway.RAZORPAY:
        if not global_config.razorpay_key_id or not global_config.razorpay_key_secret:
            raise ValueError("Razorpay keys are not configured.")
        client = razorpay.Client(auth=(global_config.razorpay_key_id, global_config.razorpay_key_secret))
        order_data = {
            "amount": amount * 100,  # Amount in paise
            "currency": currency,
            "receipt": receipt,
            "payment_capture": 1
        }
        order = client.order.create(data=order_data)
        return order

    elif global_config.payment_gateway == PaymentGateway.STRIPE:
        if not global_config.stripe_key_secret:
            raise ValueError("Stripe secret key is not configured.")
        try:
            # Stripe uses PaymentIntents. The amount is in the smallest currency unit (e.g., paise for INR).
            payment_intent = stripe.PaymentIntent.create(
                amount=amount * 100,  # Amount in paise
                currency=currency.lower(),
                metadata={'receipt': receipt},
                api_key=global_config.stripe_key_secret
            )
            # Return a dictionary that is compatible with your frontend needs
            return {
                'id': payment_intent.id,
                'client_secret': payment_intent.client_secret,
                'amount': payment_intent.amount,
                'currency': payment_intent.currency
            }
        except Exception as e:
            raise e

    elif global_config.payment_gateway == PaymentGateway.PAYPAL:
        if not global_config.paypal_key_id or not global_config.paypal_key_secret:
            raise ValueError("PayPal keys are not configured.")

        base_url = "https://api-m.paypal.com" if settings.is_production else "https://api-m.sandbox.paypal.com"

        async with httpx.AsyncClient() as client:
            auth = httpx.BasicAuth(global_config.paypal_key_id, global_config.paypal_key_secret)
            token_resp = await client.post(
                f"{base_url}/v1/oauth2/token",
                data={"grant_type": "client_credentials"},
                auth=auth
            )
            try:
                token_resp.raise_for_status()
            except httpx.HTTPStatusError as e:
                logger.error(f"PayPal Auth failed: {e.response.text}")
                raise ValueError(f"PayPal Auth error: {e.response.text}")
            
            access_token = token_resp.json()["access_token"]
            
            payload = {
                "intent": "CAPTURE",
                "purchase_units": [{
                    "amount": {"currency_code": currency.upper(), "value": f"{amount:.2f}"},
                    "custom_id": receipt
                }]
            }
            order_resp = await client.post(
                f"{base_url}/v2/checkout/orders",
                json=payload,
                headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
            )
            
            try:
                order_resp.raise_for_status()
                return order_resp.json()
            except httpx.HTTPStatusError as e:
                error_detail = e.response.text
                logger.error(f"PayPal order creation failed: {error_detail}")
                raise ValueError(f"PayPal API error: {error_detail}")
    else:
        raise ValueError("Unsupported payment gateway")
    
async def verify_payment(payment_id: str, order_id: str, signature: str):
    global_config = await Config.get_instance()
    if global_config.payment_gateway == PaymentGateway.RAZORPAY:
        if not global_config.razorpay_key_id or not global_config.razorpay_key_secret:
            raise ValueError("Razorpay keys are not configured.")
        client = razorpay.Client(auth=(global_config.razorpay_key_id, global_config.razorpay_key_secret))
        params_dict = {
            'razorpay_order_id': order_id,
            'razorpay_payment_id': payment_id,
            'razorpay_signature': signature
        }
        try:
            client.utility.verify_payment_signature(params_dict)
            return True
        except razorpay.errors.SignatureVerificationError:
            return False

    elif global_config.payment_gateway == PaymentGateway.STRIPE:
        if not global_config.stripe_key_secret:
            raise ValueError("Stripe secret key is not configured.")
        try:
            payment_intent = stripe.PaymentIntent.retrieve(
                payment_id,
                api_key=global_config.stripe_key_secret
            )
            return payment_intent.status == 'succeeded'
        except stripe.error.StripeError as e:
            logger.error(f"Stripe API error during payment verification for {payment_id}: {e}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error during Stripe payment verification for {payment_id}: {e}")
            return False

    elif global_config.payment_gateway == PaymentGateway.PAYPAL:
        if not global_config.paypal_key_id or not global_config.paypal_key_secret:
            raise ValueError("PayPal keys are not configured.")

        base_url = "https://api-m.paypal.com" if settings.is_production else "https://api-m.sandbox.paypal.com"

        try:
            async with httpx.AsyncClient() as client:
                auth = httpx.BasicAuth(global_config.paypal_key_id, global_config.paypal_key_secret)
                token_resp = await client.post(
                    f"{base_url}/v1/oauth2/token",
                    data={"grant_type": "client_credentials"},
                    auth=auth
                )
                token_resp.raise_for_status()
                access_token = token_resp.json()["access_token"]
                headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}

                # The buyer has only approved the order so far; it must be captured
                # to actually move funds before it's considered paid.
                capture_resp = await client.post(
                    f"{base_url}/v2/checkout/orders/{payment_id}/capture",
                    headers=headers
                )
                if capture_resp.status_code == 422:
                    # Already captured (e.g. a retried verification) - treat as success
                    # if the order shows COMPLETED, rather than failing idempotent retries.
                    order_resp = await client.get(
                        f"{base_url}/v2/checkout/orders/{payment_id}",
                        headers=headers
                    )
                    order_resp.raise_for_status()
                    return order_resp.json().get("status") == "COMPLETED"

                capture_resp.raise_for_status()
                return capture_resp.json().get("status") == "COMPLETED"
        except httpx.HTTPError as e:
            logger.error(f"PayPal API error during payment verification for {payment_id}: {e}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error during PayPal payment verification for {payment_id}: {e}")
            return False
    
    else:
        raise ValueError("Unsupported payment gateway")