from beanie import Document, Link
from enum import Enum
from typing import List
from pymongo import IndexModel
from .auth import Region

class VerificationStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"

class Store(Document):
    store_code: str
    type: str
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
    is_open: bool = False
    status: VerificationStatus
    region: Link[Region]
    
    class settings:
        name = "stores"
        indexes = [
            IndexModel("store_code", unique=True),
            IndexModel("region"),
        ]