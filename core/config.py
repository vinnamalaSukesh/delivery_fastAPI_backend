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

    # Redis Configuration - Docker-mode connection info (bootstrap infra; admin panel
    # config.redis_* takes over when redis_location is EXTERNAL, see redis_service.py)
    redis_host: str = "redis"  # "redis" for Docker, "localhost" for local dev
    redis_port: int = 6379
    redis_password: str = ""
    redis_username: str = ""
    redis_ssl: bool = False

    # Web app base URL, used to build restaurant/menu-item detail-page links in chat responses
    web_app_base_url: str = "http://localhost:3000"

    # Vector DB Configuration (Qdrant)
    vector_db_host: str = "localhost"
    vector_db_port: int = 6333
    vector_db_grpc_port: int = 6334
    vector_db_api_key: str = ""
    vector_db_https: bool = False
    vector_db_prefer_grpc: bool = False

    # Celery Configuration - Docker-mode broker URL (bootstrap infra; admin panel
    # config.celery_broker_url takes over when celery_location is EXTERNAL, see celery_service.py)
    celery_broker_url: str = ""  # If empty, will build from redis_* settings
    celery_result_backend: str = ""  # If empty, will build from redis_* settings

    # Super Admin Configuration
    super_admin_email: str
    super_admin_password: str
    super_admin_phone: str
    super_admin_name: str
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()