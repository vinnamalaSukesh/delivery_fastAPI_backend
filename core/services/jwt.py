from beanie import PydanticObjectId
from fastapi import Request
from jose import jwt, JWTError
from datetime import datetime, timedelta, timezone
from ..config import settings
from ..common.models.auth import User
from ..utils import translator
from .i18n import current_lang

def create_access_token(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()
    now = datetime.now(timezone.utc)
    future_time = now + (expires_delta or timedelta(minutes=15))
    expire_timestamp = int(future_time.timestamp()) 

    if "roles" in to_encode and isinstance(to_encode["roles"], list):
        to_encode["roles"] = [r.value if hasattr(r, 'value') else r for r in to_encode["roles"]]
    to_encode.update({"exp": expire_timestamp})
    
    token = jwt.encode(to_encode, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token

def create_refresh_token(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()
    now = datetime.now(timezone.utc)
    future_time = now + (expires_delta or timedelta(days=30))

    expire_timestamp = int(future_time.timestamp()) 
    if "roles" in to_encode and isinstance(to_encode["roles"], list):
        to_encode["roles"] = [r.value if hasattr(r, 'value') else r for r in to_encode["roles"]]
    to_encode.update({"exp": expire_timestamp})
    
    token = jwt.encode(to_encode, settings.jwt_refresh_secret_key, algorithm=settings.jwt_algorithm)
    return token

def verify_access_token(token: str):
    try:
        now = datetime.now(timezone.utc)
        payload = jwt.decode(
            token, 
            settings.jwt_secret_key, 
            algorithms=[settings.jwt_algorithm]
        )
        if payload.get("exp") < now.timestamp():
            print("Token expired based on timestamp check")
            return None
            
        return payload
    except JWTError as e:
        print(f"JWT Decoding Error: {str(e)}") 
        return None
    
def verify_refresh_token(token: str):
    try:
        now = datetime.now(timezone.utc)
        payload = jwt.decode(
            token, 
            settings.jwt_refresh_secret_key, 
            algorithms=[settings.jwt_algorithm]
        )
        if payload.get("exp") < now.timestamp():
            print("Refresh Token expired based on timestamp check")
            return None
            
        return payload
    except JWTError as e:
        print(f"JWT Decoding Error: {str(e)}") 
        return None
    
def get_bearer_token(request: Request) -> str | None:
    auth = request.headers.get("authorization")
    if not auth or not auth.lower().startswith("bearer "):
        return None
    return auth.split(" ", 1)[1]

async def getCurrentUserId(request: Request):
    token = get_bearer_token(request)
    if not token:
        return None
    payload = verify_access_token(token)
    if not payload:
        return None
    user = await User.get(PydanticObjectId(payload.get("id"))) if payload else None
    # No Accept-Language header: fall back to the language the user saved on their profile
    if user and not getattr(request.state, "lang_from_header", False) and user.language in translator.translations:
        current_lang.set(user.language)
    return { "id": PydanticObjectId(payload.get("id")), "roles": payload.get("roles"), "email": user.email, "phone": user.phone, "name": user.name } if user else None