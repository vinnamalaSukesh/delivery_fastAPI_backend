from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional

class Settings(BaseSettings):
    # App Configuration
    debug: bool = True
    is_production: bool = False
    # When set, every OTP is this value instead of random. For environments without an SMS provider.
    static_otp: Optional[str] = None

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

    # Web app base URL, used to build restaurant/menu-item detail-page links in chat responses
    web_app_base_url: str = "http://localhost:3000"

    # Redis, Celery and the vector DB are configured from the admin panel (Config model in the DB).

    # Super Admin Configuration
    super_admin_email: str
    super_admin_password: str
    super_admin_phone: str
    super_admin_name: str
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()