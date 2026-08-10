from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional

class Settings(BaseSettings):
    # App Configuration
    app_name: str = "Sattvic Foods"
    debug: bool = True
    is_production: bool = False
    
    # Database Configuration
    database_url: str
    database_name: str
    max_connections_count: int = 10
    min_connections_count: int = 10
    
    # CORS Configuration
    allow_origins: list[str]
    allow_credentials: bool = True
    allow_methods: list[str] = ["GET", "POST", "PUT", "DELETE", "OPTIONS"]
    
    # JWT Configuration
    jwt_expire: int = 86400
    jwt_secret_key: str
    jwt_refresh_secret_key: str
    jwt_algorithm: str = "HS256"
    
    # Twilio Configuration (OTP)
    twilio_account_sid: str
    twilio_auth_token: str
    twilio_phone_number: str
    otp_expiration_seconds: int = 300
    
    # Redis Configuration (defaults for Docker, can be overridden)
    redis_host: str = "redis"  # "redis" for Docker, "localhost" for local dev
    redis_port: int = 6379
    redis_password: str = ""
    redis_username: str = ""
    redis_ssl: bool = False

    groq_api_key: str = ""
    openrouter_api_key: str = ""

    # Web app base URL, used to build restaurant/menu-item detail-page links in chat responses
    web_app_base_url: str = "http://localhost:3000"

    # Vector DB Configuration (Qdrant)
    vector_db_host: str = "localhost"
    vector_db_port: int = 6333
    vector_db_grpc_port: int = 6334
    vector_db_api_key: str = ""
    vector_db_https: bool = False
    vector_db_prefer_grpc: bool = False

    # Celery Configuration
    celery_broker_url: str = ""  # If empty, will build from redis_* settings
    celery_result_backend: str = ""  # If empty, will build from redis_* settings
    
    # File Storage Configuration (S3-compatible: MinIO, AWS S3, GCP, Azure, DO Spaces, Cloudflare R2, etc.)
    storage_provider: str = "minio"  # Options: "minio", "s3", "gcp", "azure", "digitalocean", "cloudflare"
    storage_endpoint: str = "minio:9000"  # For Docker MinIO. AWS S3: "s3.amazonaws.com", DO: "nyc3.digitaloceanspaces.com"
    storage_access_key: str = "minioadmin"  # Access Key ID
    storage_secret_key: str = "minioadmin123"  # Secret Access Key
    storage_region: str = "us-east-1"  # Region (used by AWS, DO, etc. Ignored by MinIO)
    storage_bucket_name: str = "uploads"  # Bucket/Container name
    storage_secure: bool = False  # Use HTTPS (True for production, False for local MinIO)
    storage_public_url: str = ""  # Optional CDN/public URL for serving files
    
    # Super Admin Configuration
    super_admin_email: str
    super_admin_password: str
    super_admin_phone: str
    super_admin_name: str
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()