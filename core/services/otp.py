import secrets
from ..config import settings

def generate_otp(length=6) -> str:
    if settings.static_otp:
        return settings.static_otp
    return "".join([str(secrets.randbelow(10)) for _ in range(length)])
