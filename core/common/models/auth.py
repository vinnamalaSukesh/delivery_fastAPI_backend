from datetime import datetime
from enum import Enum
from beanie import Document, Link
from typing import List, Optional
from pymongo import IndexModel, ASCENDING, GEOSPHERE
from pydantic import BaseModel, Field
import h3  
class UserSegments(str, Enum):
    NEW_USERS = "NEW_USERS"
    HIGH_SPENDERS = "HIGH_SPENDERS"
    ACTIVE_USERS = "ACTIVE_USERS"
    DORMANT_15DAYS = "DORMANT_15DAYS"
    CHURN_RISK_30_DAYS = "CHURN_RISK_30_DAYS"
    BUDGET_SHOPPERS = "BUDGET_SHOPPERS"
    FREQUENT_BUYERS = "FREQUENT_BUYERS"
    CART_ABANDONED = "CART_ABANDONED"
    ORDER_CANCELLED_VICTIMS = "ORDER_CANCELLED_VICTIMS"
    PREMIUM_MEMBERS = "PREMIUM_MEMBERS"
    BIRTHDAY_MONTH = "BIRTHDAY_MOTH"
    STUDENTS = "STUDENTS"
class Role(str, Enum):
    SUPER_ADMIN = 'super_admin' #Owner of the app will see dashboards of all regions and manage them
    ADMIN = "admin"  #Manger assigned to specific region will see dashboard of that region and manage it
    SELLER = "seller" #Store owner in marketplace model will see dashboard of their store and manage it
    STORE_MANAGER = 'store_manager' #Manager assigned to specific store in marketplace model will see dashboard of that store and manage it
    CUSTOMER = "customer" #Customers
    DELIVERY_PERSON = "delivery_person" #Delivery person in delivery model will see dashboard of their deliveries and manage it, also can see earnings and payout details

    PICKER = "picker" #for inventory model, person responsible for picking items from warehouse
    PACKER = "packer" #for inventory model, person responsible for packing items in warehouse
    DISPATCHER = 'dispatcher' #for inventory model, person responsible for dispatching items from warehouse
    PHARMACIST = "pharmacist" #for inventory model, person responsible for managing medicines in pharmacy warehouse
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
    user_segments: Optional[List[UserSegments]] = None
    created_at: datetime
    class Settings:
        name = "users"
        indexes = [
            IndexModel([("email", ASCENDING)], unique=True, sparse=True),
            IndexModel([("phone", ASCENDING)], unique=True),
        ]
class Region(Document):
    name: str
    code: str
    h3_indices: List[str] = Field(
        default=[],
        description="List of H3 cell IDs (strings) covering this region"
    )
    resolution: int = Field(default=9, ge=0, le=15)
    
    admins: List[Link["User"]] = []
    is_active: bool = True
    created_at: datetime
    updated_at: datetime
    class Settings:
        name = "regions"
        indexes = [
            IndexModel([("h3_indices", ASCENDING)]),
            IndexModel([("code", ASCENDING)], unique=True),
        ]        

class AssetDetails(BaseModel):
    asset_name: str
    quantity: int
    asset_id: str
    issued_date: datetime
    status: str       
    deposit_amount: float  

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
    asset_details: Optional[List[AssetDetails]] = None
    driving_license_number: str
    driving_license: str
    floating_cash: Optional[float] = 0.0
    today_earnings: Optional[float] = 0.0
    payout_frequency: Optional[str] = "weekly"
    vehicle_insurance_expiry: Optional[datetime] = None
    background_verify_status: Optional[BackgroundVerifyStatus] = BackgroundVerifyStatus.PENDING
    is_suspended: Optional[bool] = False
    rating: Optional[float] = 0.0
    review_count: Optional[int] = 0
    total_trips: Optional[int] = 0
    acceptance_rate: Optional[float] = 0.0
    cancellation_rate: Optional[float] = 0.0
    avg_delivery_time: Optional[float] = 0.0
    
    class Settings:
        name = "delivery_partners"
        indexes = [
            IndexModel([("partner", ASCENDING)], unique=True),
            IndexModel([("city", ASCENDING)]),
            IndexModel([("availability", ASCENDING)]),
            IndexModel([("review_count", ASCENDING)]),
        ]

