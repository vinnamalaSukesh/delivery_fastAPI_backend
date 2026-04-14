from beanie import Document, Link
from pydantic import Field
from enum import Enum
from typing import Optional, List
from ...food.models.menu import MenuCategories, SpiceLevel
class DeliveryModel(str, Enum):
    MARKETPLACE= 'market_place'
    INVENTORY= 'inventory'
class PaymentGateway(str, Enum):
    RAZORPAY = "razorpay"
    STRIPE = "stripe"
    PAYPAL = "paypal"

class ServerLocation(str, Enum):
    LOCALHOST = "localhost"
    DOCKER = "docker"
    EXTERNAL = "external"

class Config(Document):
    id: str = Field(default="global_config", alias="_id")
    app_name: str = "Sattvic foods"
    app_logo: str = ""
    food_delivery_allowed: bool = True
    grocery_delivery_allowed: bool = False
    pharmacy_delivery_allowed: bool = False

    take_away_allowed: bool = True
    table_booking_allowed: bool = True
    theme: str = "#00796B"
    payment_gateway: PaymentGateway = PaymentGateway.RAZORPAY

    support_email: str = ""
    support_phone: str = ""
    whatsapp_number: str = ""

    currency: str = "INR"
    timezone : str = "Asia/Kolkata"

    youtube_link: Optional[str] = None
    instagram_link: Optional[str] = None
    facebook_link: Optional[str] = None
    twitter_link: Optional[str] = None

    maintenance_mode: bool = False
    min_order_value: float = 0.0
    max_delivery_distance_km: float = 5

    # Redis and Celery Configuration
    redis_location: ServerLocation = ServerLocation.LOCALHOST
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: Optional[str] = None
    
    celery_location: ServerLocation = ServerLocation.LOCALHOST
    celery_broker_url: Optional[str] = None  # Custom broker URL if external

    @classmethod
    async def get_instance(cls) -> "Config":
        config = await cls.get("global_config")
        if config:
            return config
        new_config = cls(id="global_config")
        await new_config.insert()
        return new_config
 
class Counters(Document):
    id: str = Field(default="global_counters", alias="_id")
    
    user_counter: int = 0
    delivery_partner_counter: int = 0
    order_counter: int = 0
    restaurant_counter: int = 0

    class Settings:
        name = "global_counters"

    @classmethod
    async def get_instance(cls):
        """Helper to get the counters, creating it if it doesn't exist."""
        doc = await cls.get("global_counters")
        if not doc:
            doc = cls(id="global_counters")
            await doc.insert()
        return doc
    
class CatalogType(str, Enum):
    FOOD = "food"
    GROCERY = "grocery"
    PHARMACY = "pharmacy"
class GlobalCatalog(Document):
    name : str
    description : Optional[str] = ""
    category: Link[MenuCategories]
    is_veg : bool = True
    is_contains_egg : bool = False
    spice_level : SpiceLevel = SpiceLevel.NONE
    images : Optional[List[str]] = []
    tax_rate : float = 0.0
    type: CatalogType = CatalogType.FOOD
    class Settings:
        name = "global_catalog"