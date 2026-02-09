from beanie import Link
from enum import Enum
from typing import List
from pymongo import IndexModel
from .auth import Region, User
from pydantic import BaseModel
class VerificationStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
class Store(BaseModel):
    store_code: str
    full_address: str
    landmark: str
    city: str
    state: str
    pincode: str
    google_maps_link: str
    contact_no: str
    opening_time: str
    closing_time: str
    operating_days: List[str]
    location_coordinates: List[float]
    is_open: bool = False
    status: VerificationStatus
    region: Link[Region]
    owner: Link[User]
    class settings:
        name = "stores"