from beanie import Document
from pydantic import BaseModel
from pymongo import IndexModel, ASCENDING, GEOSPHERE
from typing import List, Optional
from ...common.models.store import Store
from beanie import Link
from datetime import datetime
from beanie import PydanticObjectId
from enum import Enum
from ...common.models.bank import BankDetails
from ...common.models.auth import User, Role
class VerificationStatus(str, Enum):
    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"

class Tables(BaseModel):
    capacity: int
    images: Optional[List[str]] = []
    tag: str
    description: str
    booking_charges: float

class VerificationHistory(BaseModel):
    verified_by: PydanticObjectId
    verified_at: datetime
    status: VerificationStatus
    remarks: Optional[str] = None

class CommissionHistory(BaseModel):
    commission: float
    updated_by: PydanticObjectId
    updated_at: datetime

class ChangeRequestStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"

class RestaurantChangeRequest(Document):
    """A seller's edit to sensitive restaurant fields (name, address/pin, GST, FSSAI).
    The live restaurant keeps its old values until an admin approves; at most one
    pending request exists per restaurant (a newer edit merges into it)."""
    restaurant_id: PydanticObjectId
    requested_by: PydanticObjectId
    changes: dict
    status: ChangeRequestStatus = ChangeRequestStatus.PENDING
    reviewed_by: Optional[PydanticObjectId] = None
    reviewed_at: Optional[datetime] = None
    remarks: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    class Settings:
        name = "restaurant_change_requests"
        indexes = [
            IndexModel([("restaurant_id", ASCENDING), ("status", ASCENDING)]),
        ]

class Restaurant(Document, Store):
    cuisine_types: List[str]
    is_pure_veg: bool
    
    average_prep_time: int
    pricing_for_two: float
    
    fssai_number: str
    fssai_certificate: str

    cover_image: str
    menu_images: Optional[List[str]] = []
    kitchen_images: Optional[List[str]] = []
    interior_images: Optional[List[str]] = []
    food_images: Optional[List[str]] = []

    allow_table_booking: Optional[bool] = False
    allow_take_away: Optional[bool] = False
    tables_for_booking: Optional[List[Tables]] = []
    verification_history: Optional[List[VerificationHistory]] = []
    commission_history: Optional[List[CommissionHistory]] = []
    created_at: datetime
    updated_at: datetime
    class Settings:
        name = "restaurants"
        indexes = [
            IndexModel([("name", ASCENDING)]),
            IndexModel([("store_code", ASCENDING)], unique=True),
            IndexModel([("cuisine_types", ASCENDING)]),
            IndexModel([("is_pure_veg", ASCENDING)]),
            IndexModel([("location_coordinates", GEOSPHERE)]),
            IndexModel([("status", ASCENDING)]),
            IndexModel([("owner", ASCENDING)])
        ]

