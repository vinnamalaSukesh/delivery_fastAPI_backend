from fastapi import APIRouter

from .common.routes.router import router as common_routes
from .food.routes.router import router as food_routes
from .agent.routes.entry import router as agent_chat_router

router = APIRouter()

router.include_router(common_routes)
router.include_router(food_routes)

agent_router = APIRouter(prefix='/agent', tags=['Agent'])
agent_router.include_router(agent_chat_router)
router.include_router(agent_router)