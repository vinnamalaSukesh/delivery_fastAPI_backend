from fastapi import APIRouter, Depends
from ...models.auth import User, Region, Role
from ...schemas.region import AddUpdateRegion, AddAdmin
from ....services.jwt import getCurrentUserId
from ....services.http import *
from datetime import datetime
from beanie.operators import In
import bcrypt
from beanie import PydanticObjectId

router = APIRouter()
@router.post('/region')
async def create_region(region: AddUpdateRegion, user = Depends(getCurrentUserId)):
    if not user or 'super_admin' not in user['roles']:
        return UnauthorizedError("Only super admins can create regions.")
    admin_ids = [PydanticObjectId(str(id)) for id in region.admins]

    users = await User.find(In(User.id, admin_ids)).to_list()
    if len(users) != len(region.admins):
        return NotFoundError("One or more admin users not found.")
    
    new_region = Region(
        name=region.name,
        code=region.code,
        h3_indices=region.h3_indices,
        resolution=region.resolution,
        admins=users,
        is_active=region.is_active,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    await new_region.save()
    return {"message": "Region created successfully", "region_id": str(new_region.id)}

@router.put('/{region_id}')
async def update_region(region_id: str, region: AddUpdateRegion, user = Depends(getCurrentUserId)):
    if not user or 'super_admin' not in user['roles']:
        return UnauthorizedError("Only super admins can update regions.")
    
    existing_region = await Region.find_one(Region.id == region_id)
    if not existing_region:
        return NotFoundError("Region not found.")
    
    admin_ids = [PydanticObjectId(str(id)) for id in region.admins]
    users = await User.find(In(User.id, admin_ids)).to_list()
    if len(users) != len(region.admins):
        return NotFoundError("One or more admin users not found.")
    
    existing_region.name = region.name
    existing_region.code = region.code
    existing_region.h3_indices = region.h3_indices
    existing_region.resolution = region.resolution
    existing_region.admins = users
    existing_region.is_active = region.is_active
    existing_region.updated_at = datetime.utcnow()
    
    await existing_region.save()
    return {"message": "Region updated successfully"}

@router.post('/admin')
async def add_admin(admin: AddAdmin, user = Depends(getCurrentUserId)):
    if not user or 'super_admin' not in user['roles']:
        return UnauthorizedError("Only super admins can add admins.")
    
    existing_user = await User.find_one(User.phone == admin.phone)
    if existing_user:
        existing_user.roles.append('admin')
        await existing_user.save()
        return {"message": "Admin role added to existing user", "admin_id": str(existing_user.id)}
    
    new_admin = User(
        name=admin.name,
        email=admin.email,
        phone=admin.phone,
        hashed_password=bcrypt.hashpw(admin.password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8'),
        roles=[Role.ADMIN, Role.CUSTOMER],
        is_active=True,
        created_at=datetime.utcnow()
    )
    await new_admin.save()
    return {"message": "Admin added successfully", "admin_id": str(new_admin.id)}
