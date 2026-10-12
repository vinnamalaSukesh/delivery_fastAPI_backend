from beanie import Document, Link
from pydantic import BaseModel, Field
from enum import Enum
from typing import Any, ClassVar, Optional, List
from logging import getLogger
from ...food.models.menu import MenuCategories, SpiceLevel
from .soft_delete import SoftDeleteDocument
from ...config import settings

logger = getLogger(__name__)

DEV_CONFIG_ID = "global_config"
PROD_CONFIG_ID = "global_config_prod"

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

class EmailProvider(str, Enum):
    SMTP = "smtp"
    SENDGRID = "sendgrid"
    SES = "ses"

class OTPProvider(str, Enum):
    TWILIO = "twilio"
    MSG91 = "msg91"


class AppSettings(BaseModel):
    app_name: str = "Sattvic foods"
    app_logo: str = ""
    food_delivery_allowed: bool = True
    grocery_delivery_allowed: bool = False
    pharmacy_delivery_allowed: bool = False

    take_away_allowed: bool = True
    table_booking_allowed: bool = True
    theme: str = "#00796B"

    support_email: str = ""
    support_phone: str = ""
    whatsapp_number: str = ""

    currency: str = "INR"
    timezone: str = "Asia/Kolkata"

    enabled_languages: List[str] = ["en", "es", "ar"]
    default_language: str = "en"

    youtube_link: Optional[str] = None
    instagram_link: Optional[str] = None
    facebook_link: Optional[str] = None
    twitter_link: Optional[str] = None

    maintenance_mode: bool = False
    min_order_value: float = 0.0
    max_delivery_distance_km: float = 5


class PaymentConfig(BaseModel):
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


class RedisConfig(BaseModel):
    redis_location: ServerLocation = ServerLocation.DOCKER
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: Optional[str] = None
    redis_username: Optional[str] = None
    redis_ssl: bool = False


class CeleryConfig(BaseModel):
    celery_location: ServerLocation = ServerLocation.DOCKER
    celery_broker_url: Optional[str] = None  # Full broker URL for external (e.g. rediss://:pass@host:6380/0)


class VectorDBConfig(BaseModel):
    """Qdrant vector DB connection. Change from the admin panel; takes effect on next server restart."""

    vector_db_host: str = "localhost"
    vector_db_port: int = 6333
    vector_db_grpc_port: int = 6334
    vector_db_api_key: Optional[str] = None
    vector_db_https: bool = False
    vector_db_prefer_grpc: bool = False


class LLMConfig(BaseModel):
    """LLM Configuration - DOCKER uses a local self-hosted OpenAI-compatible endpoint (e.g. Ollama),
    no API key needed. EXTERNAL uses a hosted provider - set llm_provider + llm_api_key below,
    so the key can be rotated from the admin panel without touching code or .env."""

    llm_location: ServerLocation = ServerLocation.DOCKER
    llm_provider: Optional[LLMProvider] = None  # which hosted provider, only used when llm_location is EXTERNAL
    llm_api_key: Optional[str] = None  # provider API key, only used when llm_location is EXTERNAL
    llm_base_url: Optional[str] = None  # override the provider's default base URL if needed
    llm_text_model: str = "qwen2.5:7b-instruct"
    llm_image_model: str = "qwen2.5vl:7b"


class FileStorageConfig(BaseModel):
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


class EmailConfig(BaseModel):
    """Email Configuration - pick a provider and fill in only that provider's fields below,
    so credentials can be swapped/rotated from the admin panel without touching code or .env."""

    email_provider: EmailProvider = EmailProvider.SMTP
    email_from_address: Optional[str] = None
    email_from_name: Optional[str] = None

    # SMTP (covers Gmail, Outlook, Zoho, or any custom mail server)
    smtp_host: Optional[str] = None
    smtp_port: int = 587
    smtp_username: Optional[str] = None
    smtp_password: Optional[str] = None
    smtp_use_tls: bool = True

    # SendGrid
    sendgrid_api_key: Optional[str] = None

    # AWS SES
    ses_access_key: Optional[str] = None
    ses_secret_key: Optional[str] = None
    ses_region: Optional[str] = None


class FirebaseConfig(BaseModel):
    """Firebase Admin SDK - used to mint custom auth tokens and to write/clean up
    Realtime DB nodes for delivery offers + live tracking. Always an external
    project, no ServerLocation toggle needed."""

    firebase_enabled: bool = False
    firebase_service_account_json: Optional[str] = None  # Full JSON content of the service account key file
    firebase_database_url: Optional[str] = None  # e.g. https://<project>-default-rtdb.<region>.firebasedatabase.app/
    firebase_project_id: Optional[str] = None  # Optional, informational/validation only


class MapsConfig(BaseModel):
    """Google Maps - buyer-supplied key used for the delivery-partner offer map
    (Maps JavaScript API, rendered client-side in a WebView) and for computing
    the pickup->drop route/ETA (Compute Routes API) when an offer is broadcast.
    A free no-billing "Maps Demo Key" (developers.google.com/maps/demo-key)
    covers both during development; swapping to a production key later needs
    no code changes, just a new value here."""

    google_maps_api_key: Optional[str] = None


class PayoutConfig(BaseModel):
    """RazorpayX Payouts - buyer-supplied, separate from the PaymentConfig
    Razorpay keys above (RazorpayX needs its own current account and API
    keys, even if the buyer already uses regular Razorpay for collection).
    Used to pay delivery partners once their KYC/bank details are verified."""

    razorpayx_key_id: Optional[str] = None
    razorpayx_key_secret: Optional[str] = None
    razorpayx_account_number: Optional[str] = None  # the RazorpayX current account payouts are drawn from
    payout_threshold: float = 500.0  # minimum pending amount before a partner is paid


class OTPConfig(BaseModel):
    """OTP / SMS Configuration - pick a provider and fill in only that provider's fields below,
    so credentials can be swapped/rotated from the admin panel without touching code or .env."""

    otp_provider: OTPProvider = OTPProvider.TWILIO
    default_country_code: str = "+91"  # prepended to phone numbers that don't already start with "+"
    otp_expiration_seconds: int = 300

    # Twilio
    twilio_account_sid: Optional[str] = None
    twilio_auth_token: Optional[str] = None
    twilio_phone_number: Optional[str] = None

    # MSG91
    msg91_auth_key: Optional[str] = None
    msg91_template_id: Optional[str] = None
    msg91_sender_id: Optional[str] = None


class Config(
    Document,
    AppSettings,
    PaymentConfig,
    RedisConfig,
    CeleryConfig,
    VectorDBConfig,
    LLMConfig,
    FileStorageConfig,
    EmailConfig,
    OTPConfig,
    FirebaseConfig,
    MapsConfig,
    PayoutConfig,
):
    id: str = Field(default=DEV_CONFIG_ID, alias="_id")

    @classmethod
    def config_id(cls) -> str:
        # Dev keeps the original document. A production server (IS_PRODUCTION=true) reads
        # its own document, so changing its Redis/Celery/storage settings never touches dev's.
        return PROD_CONFIG_ID if settings.is_production else DEV_CONFIG_ID

    # Redis client used as a read-through cache for the config document. Set once at startup
    # (main.py) after Redis connects. None means every read goes straight to the DB.
    cache_client: ClassVar[Optional[Any]] = None
    cache_ttl_seconds: ClassVar[int] = 3600  # safety net only; update.py refreshes the cache on every save

    @classmethod
    def set_cache(cls, client: Optional[Any]) -> None:
        cls.cache_client = client

    @classmethod
    def cache_key(cls) -> str:
        return f"config:{cls.config_id()}"

    @classmethod
    async def cache_write(cls, config: "Config") -> None:
        if cls.cache_client is None:
            return
        try:
            await cls.cache_client.set(
                cls.cache_key(), config.model_dump_json(by_alias=True), ex=cls.cache_ttl_seconds
            )
        except Exception as e:
            logger.warning(f"Config cache write failed, reads will fall back to the DB: {e}")

    @classmethod
    async def get_instance(cls) -> "Config":
        """Cached read - used by almost every caller. Falls back to the DB if Redis is
        unavailable or the key is missing/expired, and repopulates the cache."""
        if cls.cache_client is not None:
            try:
                cached = await cls.cache_client.get(cls.cache_key())
                if cached:
                    return cls.model_validate_json(cached)
            except Exception as e:
                logger.warning(f"Config cache read failed, falling back to the DB: {e}")
        config = await cls.get_fresh()
        await cls.cache_write(config)
        return config

    @classmethod
    async def get_fresh(cls) -> "Config":
        """Uncached read straight from the DB. Use before modifying and saving the config."""
        config_id = cls.config_id()
        config = await cls.get(config_id)
        if config:
            return config
        # First boot of a new environment: start from a copy of the dev config.
        base = await cls.get(DEV_CONFIG_ID) if config_id != DEV_CONFIG_ID else None
        values = base.model_dump(exclude={"id"}) if base else {}
        new_config = cls(**values, id=config_id)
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
class GlobalCatalog(SoftDeleteDocument):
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