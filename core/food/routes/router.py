from fastapi import APIRouter
router = APIRouter(prefix="/food", tags=["restaurant"])

from .restaurant.create_update_routes import router as create_update_router
from .restaurant.get_routes import router as get_router
router.include_router(create_update_router)
router.include_router(get_router)

from .menu.update_routes import router as menu_update_router
from .menu.get_routes import router as menu_get_router
router.include_router(menu_update_router)
router.include_router(menu_get_router)

from .categories.update_routes import router as categories_update_router
from .categories.get_routes import router as categories_get_router
router.include_router(categories_update_router)
router.include_router(categories_get_router)

from .tableBooking.update_routes import router as table_booking_update_router
from .tableBooking.get_routes import router as table_booking_get_router
router.include_router(table_booking_update_router)
router.include_router(table_booking_get_router)