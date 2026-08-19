from beanie import Document, Link
from pydantic import Field
from enum import Enum
from typing import Optional, List
from ...food.models.menu import MenuCategories, SpiceLevel
class PaymentGateway(str, Enum):
    RAZORPAY = "razorpay"
    STRIPE = "stripe"
    PAYPAL = "paypal"

class ServerLocation(str, Enum):
    DOCKER = "docker"
    EXTERNAL = "external"

class CloudProvider(str, Enum):
    AWS_S3 = "aws_s3"
    GOOGLE_CLOUD = "google_cloud"
    AZURE_BLOB = "azure_blob"
    CLOUDFLARE_R2 = "cloudflare_r2"
    DIGITAL_OCEAN = "digital_ocean"
    CLOUDINARY = "cloudinary"

class LLMProvider(str, Enum):
    GROQ = "groq"
    OPENROUTER = "openrouter"
    GEMINI = "gemini"
    OPENAI = "openai"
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
    razorpay_key_id: Optional[str] = None
    razorpay_key_secret: Optional[str] = None
    razorpay_webhook_secret: Optional[str] = None
    stripe_key_id: Optional[str] = None
    stripe_key_secret: Optional[str] = None
    stripe_webhook_secret: Optional[str] = None
    paypal_key_id: Optional[str] = None
    paypal_key_secret: Optional[str] = None
    paypal_webhook_id: Optional[str] = None

    support_email: str = ""
    support_phone: str = ""
    whatsapp_number: str = ""

    currency: str = "INR"
    timezone : str = "Asia/Kolkata"

    enabled_languages: List[str] = ["en", "es", "ar"]
    default_language: str = "en"

    youtube_link: Optional[str] = None
    instagram_link: Optional[str] = None
    facebook_link: Optional[str] = None
    twitter_link: Optional[str] = None

    maintenance_mode: bool = False
    min_order_value: float = 0.0
    max_delivery_distance_km: float = 5

    # Redis and Celery Configuration
    redis_location: ServerLocation = ServerLocation.DOCKER
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: Optional[str] = None
    redis_username: Optional[str] = None
    redis_ssl: bool = False

    celery_location: ServerLocation = ServerLocation.DOCKER
    celery_broker_url: Optional[str] = None  # Full broker URL for external (e.g. rediss://:pass@host:6380/0)

    # LLM Configuration - DOCKER uses a local self-hosted OpenAI-compatible endpoint (e.g. Ollama),
    # no API key needed. EXTERNAL uses a hosted provider - set llm_provider + llm_api_key below,
    # so the key can be rotated from the admin panel without touching code or .env.
    llm_location: ServerLocation = ServerLocation.DOCKER
    llm_provider: Optional[LLMProvider] = None  # which hosted provider, only used when llm_location is EXTERNAL
    llm_api_key: Optional[str] = None  # provider API key, only used when llm_location is EXTERNAL
    llm_base_url: Optional[str] = None  # override the provider's default base URL if needed
    llm_text_model: str = "qwen2.5:7b-instruct"
    llm_image_model: str = "qwen2.5vl:7b"

    file_storage_location: ServerLocation = ServerLocation.DOCKER
    file_storage_cloud_provider: Optional[CloudProvider] = None  # Which cloud provider to use
    
    # AWS S3 / S3-Compatible (Cloudflare R2, DigitalOcean Spaces, MinIO)
    cloud_provider_api_key: Optional[str] = None  # AWS Access Key ID or equivalent
    cloud_provider_secret_key: Optional[str] = None  # AWS Secret Access Key or equivalent
    cloud_provider_bucket_name: Optional[str] = None  # Bucket/Container name
    cloud_provider_region: Optional[str] = None  # AWS region (e.g., "us-east-1")
    cloud_provider_endpoint_url: Optional[str] = None  # Custom endpoint for S3-compatible services
    
    # Google Cloud Storage
    gcp_service_account_json: Optional[str] = None  # Full JSON content of service account key
    gcp_project_id: Optional[str] = None  # GCP Project ID
    
    # Azure Blob Storage
    azure_account_name: Optional[str] = None  # Azure Storage Account Name
    azure_account_key: Optional[str] = None  # Azure Storage Account Key
    azure_connection_string: Optional[str] = None  # Alternative to account_name + account_key
    azure_container_name: Optional[str] = None  # Azure Container Name

    # Cloudinary (cloud_provider_api_key = api_key, cloud_provider_secret_key = api_secret)
    cloudinary_cloud_name: Optional[str] = None  # Cloudinary cloud name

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