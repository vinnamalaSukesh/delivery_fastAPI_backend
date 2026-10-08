from fastapi import APIRouter, Depends
from ...models.auth import User, Region, Role
from ...models.audit_log import AuditLog
from beanie.operators import In
from bson import DBRef
from beanie import PydanticObjectId
from typing import Optional
from ....services.auth_dependencies import require_role

router = APIRouter()
@router.get('/admins')
async def get_admins():
    admins = await User.find_many(In(User.roles, ['admin'])).to_list()
    admin_list = [{"id": str(admin.id), "name": admin.name, "phone": admin.phone, "email": admin.email} for admin in admins]
    return admin_list

@router.get('/regions')
async def get_regions():
    regions = await Region.find_all().to_list()
    region_list = [{"id": str(region.id), "name": region.name, "code": region.code, "description": region.description, "h3_indices": region.h3_indices, "resolution": region.resolution, "admins": region.admins, "is_active": region.is_active} for region in regions]
    for region in region_list:
        admin_names = []
        for admin_id in region['admins']:
            admin_user = await User.find_one(User.id == PydanticObjectId(admin_id))
            if admin_user:
                admin_names.append(admin_user.name)
        region['admins'] = admin_names
    return region_list

@router.get('/regions/{admin_id}')
async def get_regions_by_admin(admin_id: str):
    regions = await Region.find_many(In(Region.admins, [admin_id])).to_list()
    region_list = [{"id": str(region.id), "name": region.name, "code": region.code, "h3_indices": region.h3_indices, "resolution": region.resolution, "admins": region.admins, "is_active": region.is_active} for region in regions]
    for region in region_list:
        admin_names = []
        for admin_id_str in region['admins']:
            admin_user = await User.find_one(User.id == PydanticObjectId(admin_id_str))
            if admin_user:
                admin_names.append(admin_user.name)
        region['admins'] = admin_names
    return region_list

@router.get('/audit-logs')
async def get_audit_logs(
    entity_type: Optional[str] = None,
    entity_id: Optional[str] = None,
    actor_id: Optional[str] = None,
    offset: int = 0,
    limit: int = 50,
    user = Depends(require_role(Role.ADMIN, Role.SUPER_ADMIN)),
):
    search_criteria = {}
    if entity_type:
        search_criteria['entity_type'] = entity_type
    if entity_id:
        search_criteria['entity_id'] = entity_id
    if actor_id:
        search_criteria['actor_id'] = PydanticObjectId(actor_id)

    logs = await AuditLog.find(search_criteria).sort('-created_at').skip(offset).limit(limit).to_list()
    return [
        {
            "id": str(log.id),
            "actor_id": str(log.actor_id),
            "actor_name": log.actor_name,
            "actor_role": log.actor_role,
            "action": log.action,
            "entity_type": log.entity_type,
            "entity_id": str(log.entity_id) if log.entity_id else None,
            "description": log.description,
            "created_at": log.created_at,
        }
        for log in logs
    ]