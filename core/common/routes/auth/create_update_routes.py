from beanie import PydanticObjectId
from fastapi import APIRouter, Body, Request, Depends
from datetime import datetime, timezone
from redis.asyncio import Redis
from bson import DBRef
import bcrypt
from ...models.auth import User, Role
from ...models.globals import Config
from ....services.http import ConflictError, NotFoundError, UnauthorizedError, BadRequestError
from ....services.i18n import t
from ....services.jwt import create_access_token, create_refresh_token, getCurrentUserId
from ....services.otp import generate_otp
from ....services.otp_service import get_otp_service
from ...schemas.auth import *
from ....food.models.restaurant import Restaurant
from ....common.models.staff import StaffRoles, StoreType
from ....services.staff import is_store_staff
from ....services.auth_dependencies import require_role
router = APIRouter()

redis_client: Redis = None

@router.put('/update')
async def update_customer_info(payload: UpdateCustomerPayload = Body(...), user_details = Depends(getCurrentUserId)):
    if not user_details:
        return UnauthorizedError('errors.invalid_access_token')
    if str(user_details['id']) != str(payload.user_id):
        return UnauthorizedError('errors.not_authorized_update_user')

    user = await User.get(payload.user_id)
    if not user:
        return NotFoundError('errors.user_not_found')
    if payload.name is not None:
        user.name = payload.name
    if payload.email is not None:
        user.email = payload.email
    if payload.profile_pic is not None:
        user.profile_pic = payload.profile_pic
    await user.save()
    return {"message": t('success.customer_updated')}

@router.put('/me/language')
async def update_my_language(payload: UpdateLanguagePayload, user=Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError('errors.login_required_language')

    config = await Config.get_instance()
    if payload.language not in config.enabled_languages:
        return BadRequestError('errors.language_not_enabled', language=payload.language)

    user_doc = await User.get(user['id'])
    if not user_doc:
        return NotFoundError('errors.user_not_found')
    user_doc.language = payload.language
    await user_doc.save()
    return user_doc

@router.post("/send-otp")
async def send_otp(payload: OTPRequest, request: Request):
    phone = payload.phone_number
    otp = generate_otp()
    redis_key = f"otp:{phone}"

    config = await Config.get_instance()
    redis_client: Redis = request.app.state.redis
    await redis_client.setex(redis_key, config.otp_expiration_seconds, otp)
    print(f"phone: {phone} otp: {otp}")
    # otp_service = get_otp_service(config)
    # await otp_service.send_otp(phone, otp, config.otp_expiration_seconds)

    return {"message": t('success.otp_sent'), "expires_in": config.otp_expiration_seconds}

@router.post("/verify-otp")
async def verify_otp(payload: OTPVerify, request: Request):
    phone = payload.phone_number
    input_otp = payload.otp_code
    redis_key = f"otp:{phone}"

    redis_client: Redis = request.app.state.redis
    stored_otp = await redis_client.get(redis_key)
    if not stored_otp:
        return NotFoundError('errors.otp_not_found')
    if stored_otp != input_otp:
        return ConflictError('errors.otp_mismatch')
    await redis_client.delete(redis_key)
    user = await User.find_one({ "phone": phone })
    if not user:
        user = User( phone=phone, roles=[Role.CUSTOMER],is_active=True, created_at=datetime.now(timezone.utc) )
        await user.insert()
    return {"message": t('success.otp_verified')}

@router.post('/customer/verify-otp')
async def verify_otp_and_login(payload: OTPVerify, request: Request):
    phone = payload.phone_number
    input_otp = payload.otp_code
    redis_key = f"otp:{phone}"

    redis_client: Redis = request.app.state.redis
    stored_otp = await redis_client.get(redis_key)
    if not stored_otp:
        return NotFoundError('errors.otp_not_found')
    if stored_otp != input_otp:
        return ConflictError('errors.otp_mismatch')
    await redis_client.delete(redis_key)
    user = await User.find_one({ "phone": phone })
    if not user:
        user = User( phone=phone, roles=[Role.CUSTOMER],is_active=True, created_at=datetime.now(timezone.utc) )
        await user.insert()
    access_token = create_access_token({"id": str(user.id)})
    refresh_token = create_refresh_token({"id": str(user.id)})
    return {
        "message": t('success.otp_verified'),
        "user_id": str(user.id),
        "access_token": access_token,
        "refresh_token": refresh_token,
    }

@router.post('/{restaurant_id}/add-staff')
async def add_staff(
    restaurant_id: str,
    payload: AddStaffPayload = Body(...),
    user = Depends(require_role(Role.SELLER, Role.STORE_MANAGER, message="errors.not_authorized_add_staff")),
):
    restaurant = await Restaurant.get(PydanticObjectId(restaurant_id))
    if not restaurant:
        return NotFoundError('errors.restaurant_not_found')

    is_authorized = restaurant.owner.ref.id == user['id'] or await is_store_staff(
        user['id'], restaurant.id, StoreType.RESTAURANT, roles=[Role.STORE_MANAGER]
    )
    if not is_authorized:
        return UnauthorizedError('errors.not_authorized_add_staff_restaurant')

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
    }, include_deleted=True)
    if existing_assignment and not existing_assignment.is_deleted:
        return ConflictError('errors.staff_already_member')
    if existing_assignment:
        # Previously removed (soft-deleted): bring that row back rather than inserting a
        # second one, which the unique (store, user) index would reject. Starts clean -
        # new role, no old PIN, not blocked.
        existing_assignment.role = payload.role
        existing_assignment.pin_hash = None
        existing_assignment.blocked = False
        existing_assignment.failed_attempts = 0
        await existing_assignment.restore()
        return {"message": t('success.staff_added'), "user_id": str(staff_user.id)}

    await StaffRoles(
        store_id=PydanticObjectId(restaurant_id),
        store_type=StoreType.RESTAURANT,
        user=staff_user,
        role=payload.role,
    ).insert()
    return {"message": t('success.staff_added'), "user_id": str(staff_user.id)}

class RemoveStaffPayload(BaseModel):
    phone: str
@router.post('/{restaurant_id}/remove-staff')
async def remove_staff(
    restaurant_id: str,
    payload: RemoveStaffPayload = Body(...),
    user = Depends(require_role(Role.SELLER, Role.STORE_MANAGER, message="errors.not_authorized_remove_staff")),
):
    restaurant = await Restaurant.get(PydanticObjectId(restaurant_id))
    if not restaurant:
        return NotFoundError('errors.restaurant_not_found')

    is_authorized = restaurant.owner.ref.id == user['id'] or await is_store_staff(
        user['id'], restaurant.id, StoreType.RESTAURANT, roles=[Role.STORE_MANAGER]
    )
    if not is_authorized:
        return UnauthorizedError('errors.not_authorized_remove_staff_restaurant')

    staff_user = await User.find_one({ "phone": payload.phone })
    if not staff_user:
        return NotFoundError('errors.user_not_found')
    store_role = await StaffRoles.find_one({
        "user": DBRef("users", PydanticObjectId(staff_user.id)),
        "store_id": PydanticObjectId(restaurant_id),
        "store_type": StoreType.RESTAURANT,
    })
    if not store_role:
        return NotFoundError('errors.staff_role_not_found')
    # Soft delete (the role row stays), recording who removed them.
    await store_role.soft_delete(by=PydanticObjectId(user['id']))
    return {"message": t('success.staff_removed')}
