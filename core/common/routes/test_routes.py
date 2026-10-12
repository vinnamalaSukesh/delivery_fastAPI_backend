import asyncio
from fastapi import APIRouter, Depends

from ..models.globals import Config, EmailProvider, OTPProvider
from ..models.auth import Role
from ...services.auth_dependencies import require_role
from ...services.redis_service import get_redis_service
from ...services.celery_service import get_celery_service
from ...services.celery_worker import celery_app
from ...services.vectorDB import build_vector_client

router = APIRouter(prefix="/system", tags=["System Health"])


async def check_redis(config: Config) -> dict:
    try:
        client = get_redis_service(config).create_client()
        await client.ping()
        await client.close()
        return {"connected": True}
    except Exception as e:
        return {"connected": False, "error": str(e)}


async def check_qdrant(config: Config) -> dict:
    # Fresh client built from the saved config, so the check reflects what the admin just
    # entered rather than whatever the server booted with.
    try:
        client = build_vector_client(config, timeout=5)
        try:
            await client.get_collections()
        finally:
            await client.close()
        return {"connected": True}
    except Exception as e:
        return {"connected": False, "error": str(e)}


async def check_celery(config: Config) -> dict:
    def _ping():
        get_celery_service(config).apply_to_app(celery_app)
        with celery_app.connection_for_write() as conn:
            conn.ensure_connection(max_retries=1, timeout=3)

    try:
        await asyncio.to_thread(_ping)
        return {"connected": True}
    except Exception as e:
        return {"connected": False, "error": str(e)}


async def check_email(config: Config) -> dict:
    try:
        if config.email_provider == EmailProvider.SMTP:
            if not (config.smtp_host and config.smtp_username and config.smtp_password):
                raise ValueError("SMTP host/username/password not configured")
            import aiosmtplib

            smtp = aiosmtplib.SMTP(
                hostname=config.smtp_host, port=config.smtp_port,
                start_tls=config.smtp_use_tls, timeout=5,
            )
            await smtp.connect()
            try:
                await smtp.login(config.smtp_username, config.smtp_password)
            finally:
                await smtp.quit()

        elif config.email_provider == EmailProvider.SENDGRID:
            if not config.sendgrid_api_key:
                raise ValueError("sendgrid_api_key not configured")
            import httpx

            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.get(
                    "https://api.sendgrid.com/v3/user/account",
                    headers={"Authorization": f"Bearer {config.sendgrid_api_key}"},
                )
            if resp.status_code >= 400:
                raise ValueError(f"SendGrid auth check failed ({resp.status_code})")

        elif config.email_provider == EmailProvider.SES:
            if not (config.ses_access_key and config.ses_secret_key and config.ses_region):
                raise ValueError("SES credentials not configured")

            def _check():
                import boto3

                boto3.client(
                    "ses",
                    aws_access_key_id=config.ses_access_key,
                    aws_secret_access_key=config.ses_secret_key,
                    region_name=config.ses_region,
                ).get_send_quota()

            await asyncio.to_thread(_check)
        else:
            raise ValueError(f"Unsupported email provider: {config.email_provider}")

        return {"connected": True}
    except Exception as e:
        return {"connected": False, "error": str(e)}


async def check_otp(config: Config) -> dict:
    try:
        if config.otp_provider == OTPProvider.TWILIO:
            if not (config.twilio_account_sid and config.twilio_auth_token):
                raise ValueError("Twilio credentials not configured")

            def _check():
                from twilio.rest import Client

                Client(config.twilio_account_sid, config.twilio_auth_token).api.accounts(
                    config.twilio_account_sid
                ).fetch()

            await asyncio.to_thread(_check)

        elif config.otp_provider == OTPProvider.MSG91:
            if not config.msg91_auth_key:
                raise ValueError("msg91_auth_key not configured")
            import httpx

            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.get(
                    "https://control.msg91.com/api/balance.php",
                    params={"authkey": config.msg91_auth_key, "type": "4"},
                )
            if resp.status_code >= 400:
                raise ValueError(f"MSG91 auth check failed ({resp.status_code})")
        else:
            raise ValueError(f"Unsupported OTP provider: {config.otp_provider}")

        return {"connected": True}
    except Exception as e:
        return {"connected": False, "error": str(e)}


@router.get("/test-connections")
async def test_connections(
    user=Depends(require_role(Role.SUPER_ADMIN, message="Only super admins can test service connections.")),
):
    config = await Config.get_instance()

    redis_result, qdrant_result, celery_result, email_result, otp_result = await asyncio.gather(
        check_redis(config),
        check_qdrant(config),
        check_celery(config),
        check_email(config),
        check_otp(config),
    )

    results = {
        "redis": redis_result,
        "qdrant": qdrant_result,
        "celery": celery_result,
        "email": email_result,
        "otp": otp_result,
    }
    results["all_ok"] = all(r["connected"] for r in results.values())
    return results