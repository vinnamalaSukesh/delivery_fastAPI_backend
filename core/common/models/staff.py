from enum import Enum
from typing import Optional
from beanie import Link
from beanie import PydanticObjectId
from pymongo import IndexModel, ASCENDING
from ...common.models.auth import User, Role
from ...common.models.soft_delete import SoftDeleteDocument

class StoreType(str, Enum):
    RESTAURANT = "restaurant"
    GROCERY_STORE = "grocery_store"
    MEDICINE_STORE = "medicine_store"

class StaffRoles(SoftDeleteDocument): #This model handles staff roles for restaurants, grocery stores, and medicine stores
    store_id: PydanticObjectId
    store_type: StoreType
    user: Link[User]
    role: Role
    pin_hash: Optional[str] = None
    blocked: Optional[bool] = False
    failed_attempts: Optional[int] = 0
    class Settings:
        name = "staff_roles"
        indexes = [
            IndexModel([("store_id", ASCENDING), ("store_type", ASCENDING), ("user", ASCENDING)], unique=True),
            IndexModel([("user", ASCENDING)]),
            IndexModel([("store_id", ASCENDING), ("store_type", ASCENDING)]),
        ]
