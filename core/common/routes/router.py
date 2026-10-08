from fastapi import APIRouter
router = APIRouter()

from .auth.create_update_routes import router as auth_update_router
from .auth.get_routes import router as auth_get_router
from .auth.delivery_routes import router as auth_delivery_router
auth_router = APIRouter(prefix='/auth', tags=['Authentication'])
auth_router.include_router(auth_update_router)
auth_router.include_router(auth_get_router)
auth_router.include_router(auth_delivery_router)

from .admin.create_update_routes import router as admin_update_router
from .admin.get_routes import router as admin_get_router
from .admin.delivery_kyc_routes import router as admin_delivery_kyc_router
admin_router = APIRouter(prefix='/admin', tags=['Admin Operations'])
admin_router.include_router(admin_update_router)
admin_router.include_router(admin_get_router)
admin_router.include_router(admin_delivery_kyc_router)

from .config.get_routes import router as config_get_router
from .config.update import router as config_update_router
router.include_router(config_get_router)
router.include_router(config_update_router)

from .test_routes import router as test_router
router.include_router(test_router)

from .cart.get_routes import router as cart_get_router
from .cart.update_routes import router as cart_update_router
cart_router = APIRouter(prefix='/cart', tags=['Cart Operations'])
cart_router.include_router(cart_get_router)
cart_router.include_router(cart_update_router)
router.include_router(cart_router)

from .orders.get_routes import router as orders_get_router
from .orders.update_routes import router as orders_update_router
orders_router = APIRouter(prefix='/orders', tags=['Order Operations'])
orders_router.include_router(orders_get_router)
orders_router.include_router(orders_update_router)
router.include_router(orders_router)

from .address.get_routes import router as address_get_router
from .address.update_routes import router as address_update_router
address_router = APIRouter(prefix='/address', tags=['Address Operations'])
address_router.include_router(address_get_router)
address_router.include_router(address_update_router)
router.include_router(address_router)

from .delivery.routes import router as delivery_ops_router
delivery_router = APIRouter(prefix='/delivery', tags=['Delivery Partner Operations'])
delivery_router.include_router(delivery_ops_router)
from .delivery.onboarding_routes import router as delivery_onboarding_router
delivery_router.include_router(delivery_onboarding_router)
from .delivery.history_routes import router as delivery_history_router
delivery_router.include_router(delivery_history_router)
router.include_router(delivery_router)

from .global_catalog.routes import router as global_catalog_router
router.include_router(global_catalog_router)

from .search.get_routes import router as search_router
router.include_router(search_router)

router.include_router(auth_router)
router.include_router(admin_router)

from .dashboard.routes import router as dashboard_router
router.include_router(dashboard_router, tags=['Dashboards'])

from .coupons.get_routes import router as coupons_get_router
from .coupons.update_routes import router as coupons_update_router
coupons_router = APIRouter(prefix='/coupons', tags=['Coupons'])
coupons_router.include_router(coupons_get_router)
coupons_router.include_router(coupons_update_router)
router.include_router(coupons_router)

from .file.routes import router as file_router
router.include_router(file_router)

from .reviews.get_routes import router as reviews_get_router
from .reviews.update_routes import router as reviews_update_router
router.include_router(reviews_get_router)
router.include_router(reviews_update_router)

from .webhooks.razorpay_routes import router as razorpay_webhook_router
router.include_router(razorpay_webhook_router)

from .webhooks.stripe_routes import router as stripe_webhook_router
router.include_router(stripe_webhook_router)

from .webhooks.paypal_routes import router as paypal_webhook_router
router.include_router(paypal_webhook_router)