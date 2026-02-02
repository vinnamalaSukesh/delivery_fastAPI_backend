from beanie import Document
from pydantic import BaseModel
from pymongo import IndexModel
from typing import List, Optional
from core.config import settings
from ...common.models.store import Store
from beanie import Link
from datetime import datetime
from beanie import PydanticObjectId
from enum import Enum
from ...common.models.bank import BankDetails
from ...common.models.auth import Region, User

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

class RestaurantLegalInfo(Document):
    fssai_number: str
    fssai_certificate: str
    gst_number: str
    commission_rate: Optional[float] = 0.0

class Restaurant(Document):
    name: str
    description: str
    cuisine_types: List[str]
    search_tags: List[str]
    is_pure_veg: bool
    store: Link[Store]
    average_prep_time: int
    pricing_for_two: float
    min_order_value: float
    packaging_charges: float
    legal_info: Link[RestaurantLegalInfo]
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

class RestaurantFilters(Document):
    name: Optional[str] = None
    search_tags: Optional[List[str]] = None
    cuisine_types: Optional[List[str]] = None
    is_pure_veg: Optional[bool] = None
    allow_table_booking: Optional[bool] = None
    allow_take_away: Optional[bool] = None
    region: Link[Region] = None
    status: Optional[str] = None
    restaurant: Link[Restaurant]
    store: Link[Store]
    location_coordinates: Optional[List[float]] = None
    class settings:
        name = "stores"
        indexes = [
            IndexModel([("name", "text"), ("search_tags", "text"), ("cuisine_types", "text")]),
            IndexModel("region"),
            IndexModel([("location_coordinates", "2dsphere")])
        ]

class Roles(str, Enum):
    ADMIN = "admin"
    SELLER = "seller"
    MANAGER = "manager"
    WAITER = "waiter"

class RestaurantUserLinks(Document):
    store: Link[Store]
    user: Link[User]
    role: Roles