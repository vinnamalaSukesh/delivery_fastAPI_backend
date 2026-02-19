from fastapi import APIRouter, Body, Request
from fastapi.responses import JSONResponse
from datetime import datetime, timezone
from redis.asyncio import Redis
from twilio.rest import Client

from ...models.auth import User, Role
from ....services.http import UnprocessableEntityError, APIException, ConflictError, InternalServerError, NotFoundError, UnauthorizedError
from ....services.jwt import create_access_token, create_refresh_token, getCurrentUserId
from ....services.otp import generate_otp, send_sms
from ...schemas.auth import *
from ....config import settings

router = APIRouter()

twilio_client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
redis_client: Redis = None

@router.put('/update')
async def update_customer_info(payload: UpdateCustomerPayload = Body(...), request: Request = None):
    token = request.cookies.get("access_token")
    if not token:
        raise UnauthorizedError('Access token is missing.')
    user_details = await getCurrentUserId(token)
    if not user_details:
        raise UnauthorizedError('Invalid access token.')
    if user_details['id'] != str(payload.user_id):
        raise UnauthorizedError('You are not authorized to update this user information.')
    
    user = await User.get(payload.user_id)
    if not user:
        return {"message": "User not found."}
    if payload.name is not None:
        user.name = payload.name
    if payload.email is not None:
        user.email = payload.email
    if payload.profile_pic is not None:
        user.profile_pic = payload.profile_pic
    await user.save()
    return {"message": "Customer information updated successfully."}

@router.post("/send-otp")
async def send_otp(payload: OTPRequest, request: Request):
    phone = payload.phone_number
    otp = generate_otp()
    redis_key = f"otp:{phone}"
    
    redis_client: Redis = request.app.state.redis
    await redis_client.setex(redis_key, settings.otp_expiration_seconds, otp)
    
    msg_body = f"Your verification code is: {otp}. It expires in 5 minutes."
    await send_sms(phone, msg_body)
    
    return {"message": "OTP sent successfully", "expires_in": settings.otp_expiration_seconds}

@router.post("/verify-otp")
async def verify_otp(payload: OTPVerify, request: Request):
    phone = payload.phone_number
    input_otp = payload.otp_code
    redis_key = f"otp:{phone}"

    redis_client: Redis = request.app.state.redis
    stored_otp = await redis_client.get(redis_key)
    if not stored_otp:
        return NotFoundError('Otp not found to the specified phone no:')
    if stored_otp != input_otp:
        raise ConflictError('Otp not match!')
    # await redis_client.delete(redis_key)
    user = await User.find_one({ "phone": phone })
    if not user:
        user = User( phone=phone, roles=[Role.CUSTOMER],is_active=True, created_at=datetime.now(timezone.utc) )
        await user.insert()
    return {"message": "OTP verified successfully."}

@router.post('/customer/verify-otp')
async def verify_otp_and_login(payload: OTPVerify, request: Request):
    phone = payload.phone_number
    input_otp = payload.otp_code
    redis_key = f"otp:{phone}"

    redis_client: Redis = request.app.state.redis
    stored_otp = await redis_client.get(redis_key)
    if not stored_otp:
        return NotFoundError('Otp not found to the specified phone no:')
    if stored_otp != input_otp:
        raise ConflictError('Otp not match!')
    # await redis_client.delete(redis_key)
    user = await User.find_one({ "phone": phone })
    if not user:
        user = User( phone=phone, roles=[Role.CUSTOMER],is_active=True, created_at=datetime.now(timezone.utc) )
        await user.insert()
    access_token = create_access_token({"id": str(user.id)})
    refresh_token = create_refresh_token({"id": str(user.id)})
    response = JSONResponse(content={"message": "OTP verified successfully.", "user_id": str(user.id)})
    
    response.set_cookie(key="access_token", value=access_token, httponly=True)
    response.set_cookie(key="refresh_token", value=refresh_token, httponly=True)
    
    return response