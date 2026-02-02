from fastapi import APIRouter
from ...models.globals import Config

router = APIRouter()
@router.get("/config")
async def get_config():
    config = await Config.get_instance()
    return config