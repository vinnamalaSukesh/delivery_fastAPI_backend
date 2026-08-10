from fastapi import APIRouter

from .common.routes.router import router as common_routes
from .food.routes.router import router as food_routes
from .agent.routes.entry import router as agent_routes
from .agent.routes.embeddings import router as embeddings_routes
router = APIRouter()

router.include_router(common_routes)
router.include_router(food_routes)
router.include_router(agent_routes)
router.include_router(embeddings_routes)
