from beanie import PydanticObjectId
from fastapi import APIRouter, Body, Request, Depends
from datetime import datetime, timezone
from redis.asyncio import Redis
from twilio.rest import Client
from bson import DBRef
import bcrypt
from ...models.auth import User, Role
from ...models.globals import Config
from ....services.http import ConflictError, NotFoundError, UnauthorizedError, BadRequestError
from ....services.jwt import create_access_token, create_refresh_token, getCurrentUserId
from ....services.otp import generate_otp, send_sms
from ...schemas.auth import *
from ....config import settings
from ....food.models.restaurant import Restaurant
from ....common.models.staff import StaffRoles, StoreType
from ....services.staff import is_store_staff
from ....services.celery_worker import send_gmail_task
router = APIRouter()

twilio_client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
redis_client: Redis = None

@router.put('/update')
async def update_customer_info(payload: UpdateCustomerPayload = Body(...), user_details = Depends(getCurrentUserId)):
    if not user_details:
        raise UnauthorizedError('Invalid access token.')
    if str(user_details['id']) != str(payload.user_id):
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

@router.put('/me/language')
async def update_my_language(payload: UpdateLanguagePayload, user=Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError('You must be logged in to update your language preference.')

    config = await Config.get_instance()
    if payload.language not in config.enabled_languages:
        return BadRequestError(f'Language "{payload.language}" is not enabled on this platform.')

    user_doc = await User.get(user['id'])
    if not user_doc:
        return NotFoundError('User not found.')
    user_doc.language = payload.language
    await user_doc.save()
    return user_doc

@router.post("/send-otp")
async def send_otp(payload: OTPRequest, request: Request):
    phone = payload.phone_number
    otp = generate_otp()
    redis_key = f"otp:{phone}"
    print(f"Generated OTP for {phone}: {otp}")

    redis_client: Redis = request.app.state.redis
    print(f"App is connected to Redis at: {redis_client.connection_pool.connection_kwargs}")

    await redis_client.setex(redis_key, settings.otp_expiration_seconds, otp)
    print(f"Stored OTP in Redis with key {redis_key} and expiration {settings.otp_expiration_seconds} seconds.")
    
    # msg_body = f"Your verification code is: {otp}. It expires in 5 minutes."
    # await send_sms(phone, msg_body)
    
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
    return {
        "message": "OTP verified successfully.",
        "user_id": str(user.id),
        "access_token": access_token,
        "refresh_token": refresh_token,
    }
@router.post('/{restaurant_id}/add-staff')
async def add_staff(restaurant_id: str, payload: AddStaffPayload = Body(...), user = Depends(getCurrentUserId)):
    if not user or not any(role in [Role.SELLER, Role.STORE_MANAGER, Role.STAFF] for role in user['roles']):
        raise UnauthorizedError('You are not authorized to add staff members.')

    restaurant = await Restaurant.get(PydanticObjectId(restaurant_id))
    if not restaurant:
        raise NotFoundError('Restaurant not found.')

    is_authorized = restaurant.owner.ref.id == user['id'] or await is_store_staff(
        user['id'], restaurant.id, StoreType.RESTAURANT, roles=[Role.STORE_MANAGER]
    )
    if not is_authorized:
        raise UnauthorizedError('You are not authorized to add staff members to this restaurant.')

    hashed_password = bcrypt.hashpw(payload.password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    staff_user = await User.find_one({"phone": payload.phone})
    if staff_user:
        if payload.role not in staff_user.roles:
            staff_user.roles.append(payload.role)
        staff_user.name = payload.name
        staff_user.email = payload.email
        staff_user.hashed_password = hashed_password
        await staff_user.save()
    else:
        staff_user = User(
            name=payload.name,
            email=payload.email,
            phone=payload.phone,
            hashed_password=hashed_password,
            roles=[payload.role],
            is_active=True,
            created_at=datetime.now(timezone.utc),
        )
        await staff_user.insert()

    existing_assignment = await StaffRoles.find_one({
        "user": DBRef("users", PydanticObjectId(staff_user.id)),
        "store_id": PydanticObjectId(restaurant_id),
        "store_type": StoreType.RESTAURANT,
    })
    if existing_assignment:
        raise ConflictError('User is already a staff member of this restaurant.')

    await StaffRoles(
        store_id=PydanticObjectId(restaurant_id),
        store_type=StoreType.RESTAURANT,
        user=staff_user,
        role=payload.role,
    ).insert()
    return {"message": "Staff member added successfully.", "user_id": str(staff_user.id)}

class RemoveStaffPayload(BaseModel):
    phone: str
@router.post('/{restaurant_id}/remove-staff')
async def remove_staff(restaurant_id: str, payload: RemoveStaffPayload = Body(...), user = Depends(getCurrentUserId)):
    if not user or not any(role in [Role.SELLER, Role.STORE_MANAGER, Role.STAFF] for role in user['roles']):
        raise UnauthorizedError('You are not authorized to remove staff members.')
    
    restaurant = await Restaurant.get(PydanticObjectId(restaurant_id))
    if not restaurant:
        raise NotFoundError('Restaurant not found.')

    is_authorized = restaurant.owner.ref.id == user['id'] or await is_store_staff(
        user['id'], restaurant.id, StoreType.RESTAURANT, roles=[Role.STORE_MANAGER]
    )
    if not is_authorized:
        raise UnauthorizedError('You are not authorized to remove staff members from this restaurant.')

    user = await User.find_one({ "phone": payload.phone })
    if not user:
        raise NotFoundError('User not found.')
    store_role = await StaffRoles.find_one({
        "user": DBRef("users", PydanticObjectId(user.id)),
        "store_id": PydanticObjectId(restaurant_id),
        "store_type": StoreType.RESTAURANT,
    })
    if not store_role:
        raise NotFoundError('Staff role not found.')
    await store_role.delete()
    return {"message": "Staff member removed successfully."}

class SendEmailPayload(BaseModel):
    email_to: str
    subject: str
    body_content: str
@router.get('/send-email')
async def send_email(payload: SendEmailPayload = Body(...)):
    send_gmail_task.delay(payload.email_to, payload.subject, payload.body_content)
    return {"message": "Email sent successfully."}
