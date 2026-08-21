from fastapi import APIRouter, Depends
from ...models.globals import Config
from ...models.auth import Role
from ....services.audit import log_admin_action
from ....services.auth_dependencies import require_role

router = APIRouter()

@router.put("/config")
async def update_config(updated_config: Config, user=Depends(require_role(Role.SUPER_ADMIN, message="Only super admins can update config."))):
    config = await Config.get_instance()

    # App settings
    config.app_name = updated_config.app_name
    config.app_logo = updated_config.app_logo
    config.food_delivery_allowed = updated_config.food_delivery_allowed
    config.grocery_delivery_allowed = updated_config.grocery_delivery_allowed
    config.pharmacy_delivery_allowed = updated_config.pharmacy_delivery_allowed
    config.take_away_allowed = updated_config.take_away_allowed
    config.table_booking_allowed = updated_config.table_booking_allowed
    config.theme = updated_config.theme
    config.payment_gateway = updated_config.payment_gateway
    config.razorpay_key_id = updated_config.razorpay_key_id
    config.razorpay_key_secret = updated_config.razorpay_key_secret
    config.razorpay_webhook_secret = updated_config.razorpay_webhook_secret
    config.stripe_key_id = updated_config.stripe_key_id
    config.stripe_key_secret = updated_config.stripe_key_secret
    config.stripe_webhook_secret = updated_config.stripe_webhook_secret
    config.paypal_key_id = updated_config.paypal_key_id
    config.paypal_key_secret = updated_config.paypal_key_secret
    config.paypal_webhook_id = updated_config.paypal_webhook_id
    config.support_email = updated_config.support_email
    config.support_phone = updated_config.support_phone
    config.whatsapp_number = updated_config.whatsapp_number
    config.currency = updated_config.currency
    config.timezone = updated_config.timezone
    config.enabled_languages = updated_config.enabled_languages
    config.default_language = updated_config.default_language
    config.youtube_link = updated_config.youtube_link
    config.instagram_link = updated_config.instagram_link
    config.facebook_link = updated_config.facebook_link
    config.twitter_link = updated_config.twitter_link
    config.maintenance_mode = updated_config.maintenance_mode
    config.min_order_value = updated_config.min_order_value
    config.max_delivery_distance_km = updated_config.max_delivery_distance_km

    # Redis / Celery
    config.redis_location = updated_config.redis_location
    config.redis_host = updated_config.redis_host
    config.redis_port = updated_config.redis_port
    config.redis_password = updated_config.redis_password
    config.redis_username = updated_config.redis_username
    config.redis_ssl = updated_config.redis_ssl
    config.celery_location = updated_config.celery_location
    config.celery_broker_url = updated_config.celery_broker_url

    # LLM
    config.llm_location = updated_config.llm_location
    config.llm_provider = updated_config.llm_provider
    config.llm_api_key = updated_config.llm_api_key
    config.llm_base_url = updated_config.llm_base_url
    config.llm_text_model = updated_config.llm_text_model
    config.llm_image_model = updated_config.llm_image_model

    # File storage
    config.file_storage_location = updated_config.file_storage_location
    config.file_storage_cloud_provider = updated_config.file_storage_cloud_provider
    config.cloud_provider_api_key = updated_config.cloud_provider_api_key
    config.cloud_provider_secret_key = updated_config.cloud_provider_secret_key
    config.cloud_provider_bucket_name = updated_config.cloud_provider_bucket_name
    config.cloud_provider_region = updated_config.cloud_provider_region
    config.cloud_provider_endpoint_url = updated_config.cloud_provider_endpoint_url
    config.gcp_service_account_json = updated_config.gcp_service_account_json
    config.gcp_project_id = updated_config.gcp_project_id
    config.azure_account_name = updated_config.azure_account_name
    config.azure_account_key = updated_config.azure_account_key
    config.azure_connection_string = updated_config.azure_connection_string
    config.azure_container_name = updated_config.azure_container_name
    config.cloudinary_cloud_name = updated_config.cloudinary_cloud_name

    # Email
    config.email_provider = updated_config.email_provider
    config.email_from_address = updated_config.email_from_address
    config.email_from_name = updated_config.email_from_name
    config.smtp_host = updated_config.smtp_host
    config.smtp_port = updated_config.smtp_port
    config.smtp_username = updated_config.smtp_username
    config.smtp_password = updated_config.smtp_password
    config.smtp_use_tls = updated_config.smtp_use_tls
    config.sendgrid_api_key = updated_config.sendgrid_api_key
    config.ses_access_key = updated_config.ses_access_key
    config.ses_secret_key = updated_config.ses_secret_key
    config.ses_region = updated_config.ses_region

    # OTP / SMS
    config.otp_provider = updated_config.otp_provider
    config.default_country_code = updated_config.default_country_code
    config.twilio_account_sid = updated_config.twilio_account_sid
    config.twilio_auth_token = updated_config.twilio_auth_token
    config.twilio_phone_number = updated_config.twilio_phone_number
    config.msg91_auth_key = updated_config.msg91_auth_key
    config.msg91_template_id = updated_config.msg91_template_id
    config.msg91_sender_id = updated_config.msg91_sender_id

    await config.save()
    await log_admin_action(
        user, action="config.update", entity_type="config", entity_id=config.id,
        description="Updated global platform configuration"
    )
    return config