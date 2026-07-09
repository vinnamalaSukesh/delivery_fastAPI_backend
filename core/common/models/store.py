from beanie import Document, Link
from enum import Enum
from typing import List
from .auth import User
from pydantic import BaseModel
from .bank import BankDetails
from typing import Optional
class VerificationStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
class BusinessType(str, Enum):
    PROPRIETARY_OUTLET = "proprietary_outlet"
    LICENSED_FRANCHISE = "licensed_franchise"
    EXTERNAL_MERCHANT = "external_merchant"

class LocationCoordinates(BaseModel):
    long: float
    lat: float
class Store(BaseModel):
    store_code: str
    name: str
    description: str
    business_type: BusinessType

    full_address: str
    landmark: str
    city: str
    state: str
    pincode: str
    google_maps_link: str

    search_tags: List[str]
    min_order_value: float
    packaging_charges: float
    commission_rate: Optional[float] = 0.0 #commission fee /order
    franchise_fee: Optional[float] = 0.0 #applicable only for franchise business type currently consider as monthly fee
    gst_number: str

    contact_no: str
    opening_time: str
    closing_time: str
    operating_days: List[str]
    location_coordinates: LocationCoordinates
    h3_index: str
    is_open: bool = False
    status: VerificationStatus
    owner: Link[User]
    store_manager: Link[User]
    bank_details: Optional[Link[BankDetails]] = None

    rating: Optional[float] = 0.0
    review_count: Optional[int] = 0
    class Settings:
        name = "stores"