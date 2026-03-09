from ..config import settings
from ..common.models.globals import Config
import razorpay

async def create_order(amount: int, currency: str, receipt: str):
    global_config = await Config.get_instance()
    if global_config.payment_gateway == Config.PaymentGateway.RAZORPAY:
        client = razorpay.Client(auth=(settings.razorpay_key_id, settings.razorpay_key_secret))
        order_data = {
            "amount": amount * 100,  # Amount in paise
            "currency": currency,
            "receipt": receipt,
            "payment_capture": 1
        }
        order = client.order.create(data=order_data)
        return order
    elif global_config.payment_gateway == Config.PaymentGateway.STRIPE:
        # Implement Stripe order creation logic here
        pass
    elif global_config.payment_gateway == Config.PaymentGateway.PAYPAL:
        # Implement PayPal order creation logic here
        pass
    else:
        raise ValueError("Unsupported payment gateway")
    
async def verify_payment(payment_id: str, order_id: str, signature: str):
    global_config = await Config.get_instance()
    if global_config.payment_gateway == Config.PaymentGateway.RAZORPAY:
        client = razorpay.Client(auth=(settings.razorpay_key_id, settings.razorpay_key_secret))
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
    elif global_config.payment_gateway == Config.PaymentGateway.STRIPE:
        # Implement Stripe payment verification logic here
        pass
    elif global_config.payment_gateway == Config.PaymentGateway.PAYPAL:
        # Implement PayPal payment verification logic here
        pass
    else:
        raise ValueError("Unsupported payment gateway")