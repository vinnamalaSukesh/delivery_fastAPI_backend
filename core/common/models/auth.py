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
    STAFF = 'staff'
    CUSTOMER = "customer" #Customers
    DELIVERY_PERSON = "delivery_person" #Delivery person in delivery model will see dashboard of their deliveries and manage it, also can see earnings and payout details

    PICKER = "picker" #for inventory model, person responsible for picking items from warehouse
    PACKER = "packer" #for inventory model, person responsible for packing items in warehouse
    DISPATCHER = 'dispatcher' #for inventory model, person responsible for dispatching items from warehouse
    PHARMACIST = "pharmacist" #for inventory model, person responsible for managing medicines in pharmacy warehouse
class User(Document):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: str
    hashed_password: Optional[str] = None
    profile_pic: Optional[str] = None
    language: Optional[str] = "en"
    roles: List[Role]
    is_active: bool
    last_active: Optional[datetime] = None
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
    description: str = ""  # shown to riders at signup, e.g. "Colaba, Worli, Dadar"
    h3_indices: List[str]
    resolution: int = Field(default=7, ge=0, le=15)
    admins: List[str] = []
    is_active: bool = True
    created_at: datetime
    updated_at: datetime
    class Settings:
        name = "regions"
        indexes = [
            IndexModel([("h3_indices", ASCENDING)]),
            IndexModel([("code", ASCENDING)], unique=True),
            IndexModel([("admins", ASCENDING)]),
        ]        

# DeliveryPartner used to live here, but it needs Link[BankDetails] and
# bank.py already imports User from this module - moved to delivery_partner.py
# to avoid the two modules importing each other. Re-exported below so
# existing `from ...models.auth import DeliveryPartner` call sites still work.
from .delivery_partner import (  # noqa: E402, F401
    DeliveryPartner,
    AssetDetails,
    BackgroundVerifyStatus,
    KycStatus,
    KycAddress,
    PayoutAccountStatus,
    OnboardingStatus,
    EmergencyContact,
)

