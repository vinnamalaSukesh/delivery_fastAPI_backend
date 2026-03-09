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

class Restaurant(Document, Store):
    name: str
    description: str
    cuisine_types: List[str]
    search_tags: List[str]
    is_pure_veg: bool
    
    average_prep_time: int
    pricing_for_two: float
    min_order_value: float
    packaging_charges: float
    fssai_number: str
    fssai_certificate: str
    gst_number: str
    commission_rate: Optional[float] = 0.0

    cover_image: str
    menu_images: Optional[List[str]] = []
    kitchen_images: Optional[List[str]] = []
    interior_images: Optional[List[str]] = []
    food_images: Optional[List[str]] = []

    bank_details: Link[BankDetails]
    rating: Optional[float] = 0.0
    review_count: Optional[int] = 0
    allow_table_booking: Optional[bool] = False
    allow_take_away: Optional[bool] = False
    tables_for_booking: Optional[List[Tables]] = []
    verification_history: Optional[List[VerificationHistory]] = []
    created_at: datetime
    updated_at: datetime
    class Settings:
        name = "restaurants"
        indexes = [
            IndexModel([("name", ASCENDING)]),
            IndexModel([("store_code", ASCENDING)], unique=True),
            IndexModel([("region", ASCENDING)]),
            IndexModel([("cuisine_types", ASCENDING)]),
            IndexModel([("is_pure_veg", ASCENDING)]),
            IndexModel([("location_coordinates", GEOSPHERE)]),
            IndexModel([("status", ASCENDING)]),
            IndexModel([("owner", ASCENDING)])
        ]

class StaffRoles(Document):
    store: Link[Restaurant]
    user: Link[User]
    role: Role
    class Settings:
        name = "staff_roles"