from beanie import PydanticObjectId
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
from ...common.models.store import VerificationStatus, BusinessType, LocationCoordinates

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

class RegisterRestaurantSchema(BaseModel):
    user_id: Optional[PydanticObjectId | str] = None

    name: str
    description: str
    business_type: BusinessType
    cuisine_types: List[str]
    search_tags: List[str]
    is_pure_veg: bool

    full_address: str
    landmark: str
    city: str
    state: str
    pincode: str
    google_maps_link: str
    location_coordinates: LocationCoordinates
    contact_no: str
    opening_time: str
    closing_time: str
    operating_days: List[str]
    
    average_prep_time: int
    pricing_for_two: float
    min_order_value: float
    packaging_charges: float
    fssai_number: str
    fssai_certificate: str
    gst_number: str
    commission_rate: Optional[float] = 0.0
    franchise_fee: Optional[float] = 0.0

    cover_image: str
    menu_images: Optional[List[str]] = []
    kitchen_images: Optional[List[str]] = []
    interior_images: Optional[List[str]] = []
    food_images: Optional[List[str]] = []

    allow_table_booking: Optional[bool] = False
    allow_take_away: Optional[bool] = False
    tables_for_booking: Optional[List[Tables]] = []

    is_open: Optional[bool] = False
    status: Optional[VerificationStatus] = VerificationStatus.PENDING
    rating: Optional[float] = 0.0
    review_count: Optional[int] = 0
    verification_history: Optional[List[VerificationHistory]] = []
    commission_history: Optional[List[CommissionHistory]] = []
    verified: Optional[bool] = False

class UpdateRestaurantSchema(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    cuisine_types: Optional[List[str]] = None
    search_tags: Optional[List[str]] = None
    is_pure_veg: Optional[bool] = None

    full_address: Optional[str] = None
    landmark: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    pincode: Optional[str] = None
    google_maps_link: Optional[str] = None
    location_coordinates: Optional[LocationCoordinates] = None
    contact_no: Optional[str] = None
    opening_time: Optional[str] = None
    closing_time: Optional[str] = None
    operating_days: Optional[List[str]] = None
    region_id: Optional[PydanticObjectId] = None
    
    average_prep_time: Optional[int] = None
    pricing_for_two: Optional[float] = None
    min_order_value: Optional[float] = None
    packaging_charges: Optional[float] = None
    fssai_number: Optional[str] = None
    fssai_certificate: Optional[str] = None
    gst_number: Optional[str] = None
    franchise_fee: Optional[float] = 0.0

    cover_image: Optional[str] = None
    menu_images: Optional[List[str]] = []
    kitchen_images: Optional[List[str]] = []
    interior_images: Optional[List[str]] = []
    food_images: Optional[List[str]] = []

    allow_table_booking: Optional[bool] = False
    allow_take_away: Optional[bool] = False
    tables_for_booking: Optional[List[Tables]] = []
    
    is_open: Optional[bool] = None
    status: Optional[VerificationStatus] = None
    rating: Optional[float] = None
    review_count: Optional[int] = None
    verification_history: Optional[List[VerificationHistory]] = None

    verified: Optional[bool] = False
    account_holder_name : Optional[str] = None
    account_number : Optional[str] = None
    bank_name : Optional[str] = None
    branch_name : Optional[str] = None
    ifsc_code : Optional[str]  = None
    account_type : Optional[str] = None
    upi_id : Optional[str] = None
    bank_verified : Optional[bool] = False

class UpdateCommissionSchema(BaseModel):
    commission_rate: float
    