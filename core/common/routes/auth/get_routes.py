from beanie import PydanticObjectId
from beanie.operators import In
from fastapi import APIRouter, Depends, Request, Body
from datetime import datetime, timedelta, timezone
from ....services.http import UnauthorizedError
from ...schemas.auth import LoginPayload, StaffVerifyPayload, StaffSetPinPayload, StaffPinVerifyPayload
from ....services.jwt import create_access_token, create_refresh_token, getCurrentUserId, verify_access_token, verify_refresh_token, get_bearer_token
from ...models.auth import User
from pydantic import BaseModel
import bcrypt
from ....services.http import *
from ....food.models.restaurant import Restaurant
from ....common.models.staff import StaffRoles, StoreType
from ....services.staff import is_store_staff, get_staff_store_ids
from ...models.auth import Role
from ....services.auth_dependencies import require_role
from ....services import firebase_service
router = APIRouter()
from bson import DBRef

MANAGER_ROLES = (Role.SELLER, Role.STORE_MANAGER)
STAFF_LOGIN_ROLES = (Role.SELLER, Role.STAFF)
PIN_VERIFY_TOKEN_PURPOSE = "staff_set_pin"
PIN_VERIFY_TOKEN_TTL = timedelta(minutes=5)
STAFF_PIN_ACCESS_TOKEN_TTL = timedelta(minutes=20)
PIN_LENGTH = 4
MAX_PIN_ATTEMPTS = 3


def _has_any_role(roles, allowed):
    return any(role in allowed for role in roles)


async def _get_manager_store(user_id: PydanticObjectId, roles):
    """Resolve the single store this seller/store_manager operates.
    Assumes one store per account today; revisit if multi-store accounts are introduced."""
    if Role.SELLER.value in roles or Role.SELLER in roles:
        restaurant = await Restaurant.find_one(Restaurant.owner == DBRef("users", user_id))
        if restaurant:
            return restaurant.id, StoreType.RESTAURANT
    if Role.STORE_MANAGER.value in roles or Role.STORE_MANAGER in roles:
        store_ids = await get_staff_store_ids(user_id, Role.STORE_MANAGER, StoreType.RESTAURANT)
        if store_ids:
            return store_ids[0], StoreType.RESTAURANT
    return None, None


async def _serialize_staff_roster(store_id: PydanticObjectId, store_type: StoreType):
    assignments = await StaffRoles.find(
        StaffRoles.store_id == store_id,
        StaffRoles.store_type == store_type,
    ).to_list()
    staff_ids = [PydanticObjectId(a.user.ref.id) for a in assignments]
    staff_users = await User.find(In(User.id, staff_ids)).to_list()
    users_by_id = {str(u.id): u for u in staff_users}

    roster = []
    for assignment in assignments:
        staff_user = users_by_id.get(str(assignment.user.ref.id))
        if not staff_user:
            continue
        roster.append({
            "staff_role_id": str(assignment.id),
            "name": staff_user.name,
            "email": staff_user.email,
            "blocked": bool(assignment.blocked),
            "pin_set": assignment.pin_hash is not None,
        })
    return roster


async def _get_store_details(store_id: PydanticObjectId, store_type: StoreType):
    if store_type == StoreType.RESTAURANT:
        restaurant = await Restaurant.get(store_id)
        if restaurant:
            return {"id": str(restaurant.id), "name": restaurant.name, "city": restaurant.city, "store_type": store_type.value}
    return None


async def _get_staff_assignment(email: str, store_id: PydanticObjectId, store_type: StoreType):
    staff_user = await User.find_one(User.email == email)
    if not staff_user:
        return None, None
    assignment = await StaffRoles.find_one(
        StaffRoles.user == DBRef("users", staff_user.id),
        StaffRoles.store_id == store_id,
        StaffRoles.store_type == store_type,
    )
    return staff_user, assignment

@router.post('/login')
async def login(payload: LoginPayload):
    user = await User.find_one(User.email == payload.email)

    if not user:
        return UnauthorizedError('User not found')
    if not bcrypt.checkpw(payload.password.encode('utf-8'), user.hashed_password.encode('utf-8')):
        return {"error": "Invalid password"}
    access_token = create_access_token(data={"id": str(user.id), "roles": user.roles})
    refresh_token = create_refresh_token(data={"id": str(user.id), "roles": user.roles})
    return {"message": "Login successful", "access_token": access_token, "refresh_token": refresh_token}



@router.get("/profile")
async def get_profile(user = Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError('User not authenticated')
    
    user = await User.get(user['id'])
    if not user:
        return {"error": "User not found"}
    del user.hashed_password
    del user.is_active
    del user.last_active
    del user.created_at
    if 'customer' in user.roles:
        user.roles.remove('customer')
    return user

@router.get("/refresh-token")
async def refresh_token(request: Request):
    token = get_bearer_token(request)
    if not token:
        return UnauthorizedError('Refresh token missing')
    payload = verify_refresh_token(token)
    if not payload:
        return UnauthorizedError('Invalid refresh token')
    if 'roles' not in payload:
        payload['roles'] = ['customer']

    user = await User.get(PydanticObjectId(payload['id']))
    if not user:
        return NotFoundError('User not found')
    user.last_active = datetime.now(timezone.utc)
    await user.save()

    access_token = create_access_token(data={"id": str(payload['id']), "roles": payload['roles']})
    refresh_token = create_refresh_token(data={"id": str(payload['id']), "roles": payload['roles']})
    return {"message": "Tokens refreshed", "access_token": access_token, "refresh_token": refresh_token}

@router.get('/logout')
async def logout():
    return {"message": "Logged out"}


@router.get("/firebase-token")
async def get_firebase_token(request: Request, user=Depends(getCurrentUserId)):
    """Mints a Firebase custom auth token for the current user, so the client
    app can sign into the Firebase client SDK and read/write only the RTDB
    paths its uid is allowed to (delivery offers, live tracking)."""
    if not user:
        return UnauthorizedError('User not authenticated')

    app = request.app.state.firebase_app
    if not app:
        return InternalServerError('Realtime tracking is not configured')

    token = await firebase_service.mint_custom_token(app, str(user['id']), {"roles": user['roles']})
    return {"firebase_token": token, "uid": str(user['id'])}

class SellerProfileSchema(BaseModel):
    phone: str
@router.post('/seller/profile')
async def get_seller_profile(payload: SellerProfileSchema = Body(...), user = Depends(require_role(Role.ADMIN, message="User not authorized"))):
    user = await User.find_one(User.phone == payload.phone)
    if not user:
        return {"error": "Seller not found"}
    del user.hashed_password
    del user.is_active
    del user.last_active
    del user.created_at
    return user

@router.get("/customer/profile")
async def get_customer_profile(user = Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError('User not authenticated')
    
    user = await User.get(user['id'])
    if not user:
        return {"error": "User not found"}
    del user.hashed_password
    del user.is_active
    del user.last_active
    del user.created_at
    del user.roles
    return user

@router.post('/store-manager/login')
async def store_manager_login(payload: LoginPayload):
    user = await User.find_one(User.email == payload.email)
    if not user:
        return UnauthorizedError('User not found')
    if not _has_any_role(user.roles, MANAGER_ROLES):
        return UnauthorizedError('Only sellers and store managers can use this login')
    if not user.hashed_password or not bcrypt.checkpw(payload.password.encode('utf-8'), user.hashed_password.encode('utf-8')):
        return UnauthorizedError('Invalid password')

    store_id, store_type = await _get_manager_store(user.id, user.roles)
    if not store_id:
        return NotFoundError('No store found for this account')

    staff = await _serialize_staff_roster(store_id, store_type)
    store = await _get_store_details(store_id, store_type)

    access_token = create_access_token(data={"id": str(user.id), "roles": user.roles})
    refresh_token = create_refresh_token(data={"id": str(user.id), "roles": user.roles})
    return {
        "message": "Login successful",
        "user": {"id": str(user.id), "name": user.name, "email": user.email, "phone": user.phone, "roles": user.roles},
        "access_token": access_token,
        "refresh_token": refresh_token,
        "staff": staff,
        "store": store,
    }

@router.get('/store-manager/staff')
async def store_manager_staff(manager = Depends(require_role(*MANAGER_ROLES, message="Only sellers and store managers can view staff"))):
    store_id, store_type = await _get_manager_store(manager['id'], manager['roles'])
    if not store_id:
        return NotFoundError('No store found for this account')

    return {"staff": await _serialize_staff_roster(store_id, store_type)}


# Registered after the literal /store-manager/* and /staff/* routes above -
# this catch-all {restaurant_id} path param would otherwise shadow them
# (e.g. GET /store-manager/staff matching restaurant_id="store-manager").
@router.get('/{restaurant_id}/staff')
async def get_staff(restaurant_id: str, user = Depends(require_role(Role.SELLER, Role.STORE_MANAGER, Role.STAFF, message="You are not authorized to view staff members."))):
    restaurant = await Restaurant.get(PydanticObjectId(restaurant_id))
    if not restaurant:
        return NotFoundError('Restaurant not found.')
    is_authorized = restaurant.owner.ref.id == user['id'] or await is_store_staff(
        user['id'], restaurant.id, StoreType.RESTAURANT, roles=[Role.STORE_MANAGER]
    )
    if not is_authorized:
        return UnauthorizedError('You are not authorized to view staff members of this restaurant.')

    assignments = await StaffRoles.find(
        StaffRoles.store_id == PydanticObjectId(restaurant_id),
        StaffRoles.store_type == StoreType.RESTAURANT,
    ).to_list()
    staff_ids = [PydanticObjectId(a.user.ref.id) for a in assignments]
    staff_users = await User.find(In(User.id, staff_ids)).to_list()
    users_by_id = {str(u.id): u for u in staff_users}

    result = []
    for assignment in assignments:
        if str(assignment.user.ref.id) == user['id']:
            continue
        staff_user = users_by_id.get(str(assignment.user.ref.id))
        if not staff_user:
            continue
        result.append({
            "staff_role_id": str(assignment.id),
            "user_id": str(staff_user.id),
            "name": staff_user.name,
            "email": staff_user.email,
            "phone": staff_user.phone,
            "role": assignment.role,
        })
    return result


@router.post('/staff/verify')
async def staff_verify(payload: StaffVerifyPayload, manager = Depends(require_role(*MANAGER_ROLES, message="Only sellers and store managers can verify staff"))):
    store_id, store_type = await _get_manager_store(manager['id'], manager['roles'])
    if not store_id:
        return NotFoundError('No store found for this account')

    staff_user, assignment = await _get_staff_assignment(payload.email, store_id, store_type)
    if not staff_user or not assignment:
        return BadRequestError('Invalid credentials')
    if assignment.blocked:
        return BadRequestError('This account is blocked')
    if not staff_user.hashed_password or not bcrypt.checkpw(payload.password.encode('utf-8'), staff_user.hashed_password.encode('utf-8')):
        return BadRequestError('Invalid credentials')

    verify_token = create_access_token(
        data={"purpose": PIN_VERIFY_TOKEN_PURPOSE, "staff_role_id": str(assignment.id)},
        expires_delta=PIN_VERIFY_TOKEN_TTL,
    )
    return {"verified": True, "verify_token": verify_token}


@router.post('/staff/set_pin')
async def staff_set_pin(payload: StaffSetPinPayload, manager = Depends(require_role(*MANAGER_ROLES, message="Only sellers and store managers can set staff PINs"))):
    if not payload.pin.isdigit() or len(payload.pin) != PIN_LENGTH:
        return UnprocessableEntityError(f'PIN must be {PIN_LENGTH} digits')

    token_payload = verify_access_token(payload.verify_token)
    if not token_payload or token_payload.get('purpose') != PIN_VERIFY_TOKEN_PURPOSE:
        return BadRequestError('Verification expired, please re-enter the password')

    staff_user = await User.find_one(User.email == payload.email)
    if not staff_user:
        return NotFoundError('Staff not found')

    assignment = await StaffRoles.get_active(PydanticObjectId(token_payload['staff_role_id']))
    if not assignment or str(assignment.user.ref.id) != str(staff_user.id):
        return BadRequestError('Verification does not match this staff member')

    assignment.pin_hash = bcrypt.hashpw(payload.pin.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    assignment.failed_attempts = 0
    assignment.blocked = False
    await assignment.save()
    return {"message": "PIN set"}


@router.post('/staff/pin_verify')
async def staff_pin_verify(payload: StaffPinVerifyPayload, manager = Depends(require_role(*MANAGER_ROLES, message="Only sellers and store managers can sign staff in on this device"))):
    store_id, store_type = await _get_manager_store(manager['id'], manager['roles'])
    if not store_id:
        return NotFoundError('No store found for this account')

    staff_user, assignment = await _get_staff_assignment(payload.email, store_id, store_type)
    if not staff_user or not assignment:
        return BadRequestError('Invalid credentials')
    if assignment.blocked:
        return BadRequestError('Too many incorrect PIN attempts, ask the store owner to reset the PIN')
    if not assignment.pin_hash:
        return BadRequestError('PIN not set for this staff member')

    if not bcrypt.checkpw(payload.pin.encode('utf-8'), assignment.pin_hash.encode('utf-8')):
        assignment.failed_attempts = (assignment.failed_attempts or 0) + 1
        if assignment.failed_attempts >= MAX_PIN_ATTEMPTS:
            assignment.blocked = True
            # TODO: notify the seller/store manager by email that this staff account got blocked.
            # Skipped for now — DB emails are dummy placeholders; wire this up once email
            # verification is added at login and real addresses are captured.
        await assignment.save()
        if assignment.blocked:
            return BadRequestError('Too many incorrect PIN attempts, account blocked')
        return BadRequestError(f'Incorrect PIN, {MAX_PIN_ATTEMPTS - assignment.failed_attempts} attempt(s) left')

    assignment.failed_attempts = 0
    await assignment.save()
    access_token = create_access_token(
        data={"id": str(staff_user.id), "roles": staff_user.roles},
        expires_delta=STAFF_PIN_ACCESS_TOKEN_TTL,
    )
    return {"access_token": access_token}


@router.post('/staff/login')
async def staff_login(payload: LoginPayload):
    """Fallback full login for staff, restricted to seller/staff roles — used when PIN
    login isn't usable yet (e.g. right after an unblock, before a new PIN is set)."""
    user = await User.find_one(User.email == payload.email)
    if not user:
        return UnauthorizedError('User not found')
    if not _has_any_role(user.roles, STAFF_LOGIN_ROLES):
        return UnauthorizedError('Only sellers and staff can use this login')
    if not user.hashed_password or not bcrypt.checkpw(payload.password.encode('utf-8'), user.hashed_password.encode('utf-8')):
        return UnauthorizedError('Invalid password')

    access_token = create_access_token(data={"id": str(user.id), "roles": user.roles})
    refresh_token = create_refresh_token(data={"id": str(user.id), "roles": user.roles})
    return {"message": "Login successful", "access_token": access_token, "refresh_token": refresh_token}
