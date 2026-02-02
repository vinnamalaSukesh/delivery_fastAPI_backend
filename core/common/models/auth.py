from datetime import datetime
from enum import Enum
from beanie import Document, Link
from typing import List, Optional
from pymongo import IndexModel, ASCENDING
from pydantic import BaseModel

class Role(str, Enum):
    SUPER_ADMIN = 'super_admin'
    ADMIN = "admin"
    SELLER = "seller"
    CUSTOMER = "customer"
    WAITER = "waiter"
    DELIVERY_PERSON = "delivery_person"

    STORE_MANAGER = 'store_manager'
    PICKER = "picker"
    PACKER = "packer"
    DISPATCHER = 'dispatcher'
    PHARMACIST = "pharmacist"
    SUPER_AGENT = 'super_agent'

class BackgroundVerifyStatus(str, Enum):
    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"


class User(Document):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: str
    hashed_password: Optional[str] = None
    profile_pic: Optional[str] = None
    roles: List[Role]
    is_active: bool
    last_login: Optional[datetime] = None
    created_at: datetime
    class Settings:
        name = "users"
        indexes = [
            IndexModel("email", unique=True, sparse=True),
            IndexModel("phone", unique=True),
        ]

class Region(Document):
    name: str
    code: str
    pincodes: List[str]
    admins: List[Link[User]] = []
    is_active: bool
    created_at: datetime
    class Settings:
        name = "regions"
        indexes = [
            IndexModel("code", unique=True),
        ]
        
class AssestDetails(BaseModel):
    asset_name: str
    quantity: int
    asset_id: str
    issued_date: datetime
    status: str       
    deposit_amount: float  
    asset_name: str

class DeliveryPartner(Document):
    user: Link[User]
    partner: str 
    city: str
    current_loc: Optional[List[float]] = None
    availability: Optional[bool] = True
    battery: Optional[int] = 100
    last_login: Optional[datetime] = None
    vehicle_type: str
    vehicle_number: str
    vehicle_model: Optional[str] = None
    asset_details: Optional[List[AssestDetails]] = None
    driving_liscence_number: str
    driving_liscence: str
    floating_cash: Optional[float] = 0.0
    today_earnings: Optional[float] = 0.0
    payout_frequency: Optional[str] = "weekly"
    vehicle_insurance_expiry: Optional[datetime] = None
    background_verify_status: Optional[BackgroundVerifyStatus] = BackgroundVerifyStatus.PENDING
    is_suspended: Optional[bool] = False
    rating: Optional[float] = 0.0
    total_trips: Optional[int] = 0
    acceptance_rate: Optional[float] = 0.0
    cancellation_rate: Optional[float] = 0.0
    avg_delivery_time: Optional[float] = 0.0
    class Settings:
        name = "delivery_partners"
        indexes = [
            IndexModel("partner", unique=True),
            IndexModel("city"),
            IndexModel("availability"),
        ]

