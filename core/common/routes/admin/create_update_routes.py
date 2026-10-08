from fastapi import APIRouter, Depends
from ...models.auth import User, Region, Role
from ...schemas.region import AddUpdateRegion, AddAdmin
from ....services.http import *
from ....services.audit import log_admin_action
from ....services.auth_dependencies import require_role
from datetime import datetime
from beanie.operators import In
import bcrypt
from beanie import PydanticObjectId
from pydantic import BaseModel

router = APIRouter()
@router.post('/region')
async def create_region(
    region: AddUpdateRegion,
    user = Depends(require_role(Role.SUPER_ADMIN, message="Only super admins can create regions.")),
):
    existing_region = await Region.find_one(Region.code == region.code)
    if existing_region:
        return ConflictError(f"Region with code '{region.code}' already exists.")

    # Find existing regions that overlap with the new region's h3_indices
    overlapping_regions = await Region.find(In(Region.h3_indices, region.h3_indices)).to_list()
    
    # Collect all already-used h3_indices
    used_h3_indices = set()
    for r in overlapping_regions:
        used_h3_indices.update(r.h3_indices)
        
    # Filter out the used ones to get only the available h3_indices
    valid_h3_indices = [h3 for h3 in region.h3_indices if h3 not in used_h3_indices]

    admin_ids = [str(id) for id in region.admins]
    new_region = Region(
        name=region.name,
        code=region.code,
        description=region.description,
        h3_indices=valid_h3_indices,
        resolution=region.resolution,
        admins=admin_ids,
        is_active=region.is_active,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    await new_region.save()
    await log_admin_action(
        user, action="region.create", entity_type="region", entity_id=new_region.id,
        description=f"Created region '{new_region.name}' ({new_region.code})"
    )
    return {"message": "Region created successfully", "region_id": str(new_region.id)}

@router.put('/{region_id}')
async def update_region(
    region_id: str,
    region: AddUpdateRegion,
    user = Depends(require_role(Role.SUPER_ADMIN, message="Only super admins can update regions.")),
):
    existing_region = await Region.find_one(Region.id == region_id)
    if not existing_region:
        return NotFoundError("Region not found.")
    
    admin_ids = [PydanticObjectId(str(id)) for id in region.admins]
    users = await User.find(In(User.id, admin_ids)).to_list()
    if len(users) != len(region.admins):
        return NotFoundError("One or more admin users not found.")
    
    existing_region.name = region.name
    existing_region.code = region.code
    existing_region.description = region.description
    existing_region.h3_indices = region.h3_indices
    existing_region.resolution = region.resolution
    existing_region.admins = users
    existing_region.is_active = region.is_active
    existing_region.updated_at = datetime.utcnow()
    
    await existing_region.save()
    await log_admin_action(
        user, action="region.update", entity_type="region", entity_id=existing_region.id,
        description=f"Updated region '{existing_region.name}' ({existing_region.code})"
    )
    return {"message": "Region updated successfully"}

class RegionUpdateIndicesSchema(BaseModel):
    h3_indices: list[str]
    mode: str  # "add" or "remove"
@router.put('/region/{region_id}/update-indices')
async def update_region_indices(
    region_id: str,
    payload: RegionUpdateIndicesSchema,
    user = Depends(require_role(Role.SUPER_ADMIN, message="Only super admins can update region indices.")),
):
    region = await Region.get(PydanticObjectId(region_id))
    if not region:
        return NotFoundError("Region not found.")
    
    if payload.mode == "add":
        # Find existing regions that overlap with the new h3_indices
        overlapping_regions = await Region.find(In(Region.h3_indices, payload.h3_indices)).to_list()
        
        # Collect all already-used h3_indices
        used_h3_indices = set()
        for r in overlapping_regions:
            used_h3_indices.update(r.h3_indices)
            
        # Filter out the used ones to get only the available h3_indices
        valid_h3_indices = [h3 for h3 in payload.h3_indices if h3 not in used_h3_indices]
        
        region.h3_indices.extend(valid_h3_indices)
    elif payload.mode == "remove":
        region.h3_indices = [h3 for h3 in region.h3_indices if h3 not in payload.h3_indices]
    else:
        return ConflictError("Invalid mode. Use 'add' or 'remove'.")
    
    region.updated_at = datetime.utcnow()
    await region.save()
    await log_admin_action(
        user, action="region.update_indices", entity_type="region", entity_id=region.id,
        description=f"{payload.mode.capitalize()}ed {len(payload.h3_indices)} h3 index(es) on region '{region.name}'"
    )
    return {"message": "Region indices updated successfully"}

@router.post('/admin')
async def add_admin(
    admin: AddAdmin,
    user = Depends(require_role(Role.SUPER_ADMIN, message="Only super admins can add admins.")),
):
    existing_user = await User.find_one(User.phone == admin.phone)
    if existing_user:
        existing_user.roles.append('admin')
        await existing_user.save()
        await log_admin_action(
            user, action="admin.grant_role", entity_type="user", entity_id=existing_user.id,
            description=f"Granted admin role to existing user '{existing_user.name or existing_user.phone}'"
        )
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
    await log_admin_action(
        user, action="admin.create", entity_type="user", entity_id=new_admin.id,
        description=f"Created new admin user '{new_admin.name}'"
    )
    return {"message": "Admin added successfully", "admin_id": str(new_admin.id)}
