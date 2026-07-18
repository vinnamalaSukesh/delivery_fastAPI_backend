from typing import Iterable, List, Optional
from beanie import PydanticObjectId
from bson import DBRef
from ..common.models.auth import Role
from ..common.models.staff import StaffRoles, StoreType


async def is_store_staff(user_id, store_id, store_type: StoreType = StoreType.RESTAURANT, roles: Optional[Iterable[Role]] = None) -> bool:
    criteria = [
        StaffRoles.user == DBRef("users", PydanticObjectId(user_id)),
        StaffRoles.store_id == PydanticObjectId(store_id),
        StaffRoles.store_type == store_type,
    ]
    if roles:
        criteria.append({"role": {"$in": [role.value for role in roles]}})
    return await StaffRoles.find_one(*criteria) is not None


async def get_staff_store_ids(user_id, role: Role, store_type: StoreType = StoreType.RESTAURANT) -> List[PydanticObjectId]:
    assignments = await StaffRoles.find(
        StaffRoles.user == DBRef("users", PydanticObjectId(user_id)),
        StaffRoles.store_type == store_type,
        StaffRoles.role == role,
    ).to_list()
    return [assignment.store_id for assignment in assignments]