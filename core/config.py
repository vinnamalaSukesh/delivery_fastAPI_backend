from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name : str
    debug : bool
    database_url : str
    database_name : str
    allow_origins : list[str]
    allow_credentials : bool
    allow_methods : list[str]
    jwt_expire : int
    jwt_secret_key : str
    jwt_refresh_secret_key : str
    jwt_algorithm : str
    is_production : bool
    twilio_account_sid : str
    twilio_auth_token : str
    twilio_phone_number : str
    otp_expiration_seconds : int
    redis_host: str
    redis_port: int
    redis_password: str = ""  # Optional password for Redis
    super_admin_email: str
    super_admin_password: str
    super_admin_phone: str
    super_admin_name: str
    max_connections_count: int
    min_connections_count: int
    stripe_key_id: str
    stripe_key_secret: str
    razorpay_key_id: str
    razorpay_key_secret: str
    paypal_key_id: str
    paypal_key_secret: str

    model_config = SettingsConfigDict(env_file=".env")

settings = Settings()