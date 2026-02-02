from beanie import PydanticObjectId
from pydantic import BaseModel
from typing import Optional, List    

class Tables(BaseModel):
    capacity: int
    images: Optional[List[str]] = []
    tag: str
    description: str
    booking_charges: float

class RegisterRestaurantSchema(BaseModel):
    user_id: PydanticObjectId

    name: str
    description: str
    cuisine_types: List[str]
    search_tags: List[str]
    is_pure_veg: bool

    full_address: str
    landmark: str
    city: str
    state: str
    pincode: str
    google_maps_link: str
    location_coordinates: List[float]
    contact_no: str
    opening_time: str
    closing_time: str
    operating_days: List[str]
    region_id: PydanticObjectId
    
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

    allow_table_booking: Optional[bool] = False
    allow_take_away: Optional[bool] = False
    tables_for_booking: Optional[List[Tables]] = []

    is_verified: Optional[bool] = False
    account_holder_name : str
    account_number : str
    bank_name : str
    branch_name : str
    ifsc_code : str 
    account_type : str
    upi_id : str
    bank_verified : Optional[bool] = False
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
    location_coordinates: Optional[List[float]] = None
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
    commission_rate: Optional[float] = 0.0

    cover_image: Optional[str] = None
    menu_images: Optional[List[str]] = []
    kitchen_images: Optional[List[str]] = []
    interior_images: Optional[List[str]] = []
    food_images: Optional[List[str]] = []

    allow_table_booking: Optional[bool] = False
    allow_take_away: Optional[bool] = False
    tables_for_booking: Optional[List[Tables]] = []

    verified: Optional[bool] = False
    account_holder_name : Optional[str] = None
    account_number : Optional[str] = None
    bank_name : Optional[str] = None
    branch_name : Optional[str] = None
    ifsc_code : Optional[str]  = None
    account_type : Optional[str] = None
    upi_id : Optional[str] = None
    bank_verified : Optional[bool] = False
    