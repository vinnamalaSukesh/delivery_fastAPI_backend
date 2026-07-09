from fastapi import APIRouter, Depends
from ...models.globals import Config
from ....services.jwt import getCurrentUserId
from pydantic import BaseModel
from typing import Optional

router = APIRouter()

class PublicConfig(BaseModel):
    app_name: str
    app_logo: str
    theme: str
    food_delivery_allowed: bool
    grocery_delivery_allowed: bool
    pharmacy_delivery_allowed: bool
    take_away_allowed: bool
    table_booking_allowed: bool
    payment_gateway: str
    support_email: str
    support_phone: str
    whatsapp_number: str
    currency: str
    timezone: str
    youtube_link: Optional[str]
    instagram_link: Optional[str]
    facebook_link: Optional[str]
    twitter_link: Optional[str]
    maintenance_mode: bool
    min_order_value: float
    max_delivery_distance_km: float

@router.get("/config")
async def get_config(user=Depends(getCurrentUserId)):
    config = await Config.get_instance()
    if user and 'super_admin' in (user.get('roles') or []):
        return config
    return PublicConfig(**config.model_dump())