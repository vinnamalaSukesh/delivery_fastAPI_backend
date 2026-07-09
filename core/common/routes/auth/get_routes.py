from beanie import PydanticObjectId
from beanie.operators import In
from fastapi import APIRouter, Depends, Request, Body
from fastapi.responses import JSONResponse
from datetime import datetime, timezone
from ....services.http import UnauthorizedError
from ...schemas.auth import LoginPayload
from ....services.jwt import create_access_token, create_refresh_token, getCurrentUserId, verify_refresh_token
from ...models.auth import User
from pydantic import BaseModel
import bcrypt
from ....services.http import *
from ....food.models.restaurant import Restaurant, StaffRoles
from ...models.auth import Role
router = APIRouter()
from bson import DBRef

@router.post('/login')
async def login(payload: LoginPayload):
    user = await User.find_one(User.email == payload.email)
    
    if not user:
        return UnauthorizedError('User not found')
    if not bcrypt.checkpw(payload.password.encode('utf-8'), user.hashed_password.encode('utf-8')):
        return {"error": "Invalid password"}
    access_token = create_access_token(data={"id": str(user.id), "roles": user.roles})
    refresh_token = create_refresh_token(data={"id": str(user.id), "roles": user.roles})
    response = JSONResponse(content={"message": "Login successful"})
    response.set_cookie(
        key="access_token", 
        value=access_token, 
        httponly=True,
        max_age=15*60,  # 15 minutes
        secure=False,  # Set to True in production with HTTPS
        samesite="lax",
        path="/"
    )
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        max_age=30*24*60*60,  # 30 days
        secure=False,  # Set to True in production with HTTPS
        samesite="lax",
        path="/"
    )
    return response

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
    user.roles.remove('customer')
    return user

@router.get("/refresh-token")
async def refresh_token(request: Request):
    token = request.cookies.get("refresh_token")
    if not token:
        return {"error": "Refresh token missing"}
    payload = verify_refresh_token(token)
    if not payload:
        return {"error": "Invalid refresh token"}
    if 'roles' not in payload:
        payload['roles'] = ['customer']

    user = await User.get(PydanticObjectId(payload['id']))
    if not user:
        return {"error": "User not found"}
    user.last_active = datetime.now(timezone.utc)
    await user.save()

    access_token = create_access_token(data={"id": str(payload['id']), "roles": payload['roles']})
    refresh_token = create_refresh_token(data={"id": str(payload['id']), "roles": payload['roles']})
    response = JSONResponse(content={"message": "Tokens refreshed"})
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        max_age=15*60,  # 15 minutes
        secure=False,  # Set to True in production with HTTPS
        samesite="lax",
        path="/"
    )
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        max_age=30*24*60*60,  # 30 days
        secure=False,  # Set to True in production with HTTPS
        samesite="lax",
        path="/"
    )
    return response

@router.get('/logout')
async def logout():
    response = JSONResponse(content={"message": "Logged out"})
    response.delete_cookie(key="access_token")
    response.delete_cookie(key="refresh_token")
    return response

class SellerProfileSchema(BaseModel):
    phone: str
@router.post('/seller/profile')
async def get_seller_profile(payload: SellerProfileSchema = Body(...), user = Depends(getCurrentUserId)):
    if not user or 'admin' not in user['roles']:
        return UnauthorizedError('User not authorized')
    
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

@router.get('/{restaurant_id}/staff')
async def get_staff(restaurant_id: str, user = Depends(getCurrentUserId)):
    if not user or not any(role in [Role.SELLER, Role.STORE_MANAGER, Role.STAFF] for role in user['roles']):
        return UnauthorizedError('You are not authorized to view staff members.')
    restaurant = await Restaurant.get(PydanticObjectId(restaurant_id))
    if not restaurant:
        return NotFoundError('Restaurant not found.')
    is_owner = restaurant.owner.ref.id == user['id']
    if not is_owner:
        return UnauthorizedError('You are not authorized to view staff members of this restaurant.')
    
    staff = await StaffRoles.find(StaffRoles.store == DBRef("restaurants", PydanticObjectId(restaurant_id))).to_list() 
    staff_ids = [PydanticObjectId(s.user.ref.id) for s in staff]
    staff_users = await User.find(In(User.id, staff_ids)).to_list()
    return staff_users
