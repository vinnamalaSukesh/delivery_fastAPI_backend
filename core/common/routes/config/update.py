from fastapi import APIRouter
from ...models.globals import Config

router = APIRouter()
@router.put("/config")
async def update_config(updated_config: Config):
    config = await Config.get_instance()
    config.food_delivery_model = updated_config.food_delivery_model
    config.take_away_allowed = updated_config.take_away_allowed
    config.table_booking_allowed = updated_config.table_booking_allowed
    config.theme = updated_config.theme
    config.payment_gateway = updated_config.payment_gateway
    await config.save()
    return config