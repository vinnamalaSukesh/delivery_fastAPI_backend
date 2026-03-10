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
    config.support_email = updated_config.support_email
    config.support_phone = updated_config.support_phone
    config.whatsapp_number = updated_config.whatsapp_number
    config.currency = updated_config.currency
    config.timezone = updated_config.timezone
    config.youtube_link = updated_config.youtube_link
    config.instagram_link = updated_config.instagram_link
    config.facebook_link = updated_config.facebook_link
    config.twitter_link = updated_config.twitter_link
    config.maintenance_mode = updated_config.maintenance_mode
    config.min_order_value = updated_config.min_order_value
    config.max_delivery_distance_km = updated_config.max_delivery_distance_km
    await config.save()
    return config