from abc import ABC, abstractmethod
from ..common.models.globals import Config, OTPProvider


def normalize_phone(phone: str, default_country_code: str) -> str:
    return phone if phone.startswith("+") else f"{default_country_code}{phone}"


class OTPService(ABC):
    """Abstract base class for OTP/SMS providers."""

    @abstractmethod
    async def send_otp(self, phone: str, otp: str, expires_in_seconds: int) -> None:
        pass


class TwilioOTPService(OTPService):
    def __init__(self, config: Config):
        if not config.twilio_account_sid or not config.twilio_auth_token or not config.twilio_phone_number:
            raise ValueError("twilio_account_sid, twilio_auth_token and twilio_phone_number must be set in admin config when otp_provider is TWILIO")
        self.config = config

    async def send_otp(self, phone: str, otp: str, expires_in_seconds: int) -> None:
        from twilio.rest import Client
        from twilio.base.exceptions import TwilioRestException
        from fastapi import HTTPException, status

        to_number = normalize_phone(phone, self.config.default_country_code)
        body = f"Your verification code is: {otp}. It expires in {expires_in_seconds // 60} minutes."
        client = Client(self.config.twilio_account_sid, self.config.twilio_auth_token)
        try:
            client.messages.create(body=body, from_=self.config.twilio_phone_number, to=to_number)
        except TwilioRestException as e:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to send SMS: {str(e)}")


class Msg91OTPService(OTPService):
    def __init__(self, config: Config):
        if not config.msg91_auth_key:
            raise ValueError("msg91_auth_key must be set in admin config when otp_provider is MSG91")
        self.config = config

    async def send_otp(self, phone: str, otp: str, expires_in_seconds: int) -> None:
        import httpx
        from fastapi import HTTPException, status

        to_number = normalize_phone(phone, self.config.default_country_code).lstrip("+")
        params = {
            "authkey": self.config.msg91_auth_key,
            "mobile": to_number,
            "otp": otp,
        }
        if self.config.msg91_template_id:
            params["template_id"] = self.config.msg91_template_id
        if self.config.msg91_sender_id:
            params["sender"] = self.config.msg91_sender_id

        async with httpx.AsyncClient() as client:
            response = await client.post("https://control.msg91.com/api/v5/otp", params=params)

        if response.status_code >= 400:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to send SMS via MSG91: {response.text}")


def get_otp_service(config: Config) -> OTPService:
    """Factory - returns the correct OTPService based on admin config."""
    if config.otp_provider == OTPProvider.TWILIO:
        return TwilioOTPService(config)
    elif config.otp_provider == OTPProvider.MSG91:
        return Msg91OTPService(config)
    raise ValueError(f"Unsupported OTP provider: {config.otp_provider}")
