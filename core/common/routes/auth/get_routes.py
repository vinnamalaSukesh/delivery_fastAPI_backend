from beanie import PydanticObjectId
from fastapi import APIRouter, Depends, Request, Body
from fastapi.responses import JSONResponse
from ....services.http import UnauthorizedError
from ...schemas.auth import LoginPayload
from ....services.jwt import create_access_token, create_refresh_token, getCurrentUserId, verify_refresh_token
from ...models.auth import User
from pydantic import BaseModel
import bcrypt
router = APIRouter()

class ProfileResponseModel(BaseModel):
    user_id: PydanticObjectId
    name: str
    email: str
    phone: str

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
    response.set_cookie(key="access_token", value=access_token, httponly=True)
    response.set_cookie(key="refresh_token", value=refresh_token, httponly=True)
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
    del user.last_login
    del user.created_at
    user.roles.remove('customer')
    return user

@router.get("/refresh-token")
async def refresh_token(request: Request):
    token = request.cookies.get("refresh_token")
    if not token:
        return {"error": "Refresh token missing"}
    user = verify_refresh_token(token)
    if not user:
        return {"error": "Invalid refresh token"}
    if 'roles' not in user:
        user['roles'] = ['customer']
    access_token = create_access_token(data={"id": str(user['id']), "roles": user['roles']})
    refresh_token = create_refresh_token(data={"id": str(user['id']), "roles": user['roles']})
    response = JSONResponse(content={"message": "Tokens refreshed"})
    response.set_cookie(key="access_token", value=access_token, httponly=True)
    response.set_cookie(key="refresh_token", value=refresh_token, httponly=True)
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
    del user.last_login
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
    del user.last_login
    del user.created_at
    del user.roles
    return user
