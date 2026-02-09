from beanie import Document
from pydantic import BaseModel
from pymongo import IndexModel
from typing import List, Optional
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
            IndexModel("name"),
            IndexModel("store_code", unique=True),
            IndexModel("region"),
            IndexModel("cuisine_types"),
            IndexModel("is_pure_veg"),
            IndexModel([("location_coordinates", "2dsphere")]),
            IndexModel("status"),
            IndexModel('owner')
        ]
