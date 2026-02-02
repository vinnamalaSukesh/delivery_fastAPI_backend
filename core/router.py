from fastapi import APIRouter

from .common.routes.router import router as common_routes
from .food.routes.router import router as food_routes

router = APIRouter()

router.include_router(common_routes)
router.include_router(food_routes)