from beanie import Document, Link
from datetime import datetime
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel
from pymongo import IndexModel, ASCENDING
from .auth import User
from .bank import BankDetails

# Lives in its own module (not auth.py, where DeliveryPartner used to be
# defined) because it needs Link[BankDetails], and bank.py already imports
# User from auth.py - keeping DeliveryPartner in auth.py too would make the
# two modules import each other. auth.py re-exports everything below at the
# bottom of the file so existing `from ...models.auth import DeliveryPartner`
# call sites don't need to change.


class BackgroundVerifyStatus(str, Enum):
    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"


class KycStatus(str, Enum):
    NOT_SUBMITTED = "not_submitted"
    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"


class AssetDetails(BaseModel):
    asset_name: str
    quantity: int
    asset_id: str
    issued_date: datetime
    status: str
    deposit_amount: float


class KycAddress(BaseModel):
    address_line: str
    city: str
    state: str
    pincode: str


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

    # KYC - required before payouts can be automated: PAN for tax/invoicing,
    # bank details for the actual transfer, address to complete the invoice.
    pan_number: Optional[str] = None
    kyc_address: Optional[KycAddress] = None
    bank_details: Optional[Link[BankDetails]] = None
    kyc_status: KycStatus = KycStatus.NOT_SUBMITTED
    kyc_rejection_reason: Optional[str] = None

    # Set once an admin approves the KYC (see payout_service.create_fund_account) -
    # the RazorpayX beneficiary this partner's payouts are sent to.
    razorpayx_contact_id: Optional[str] = None
    razorpayx_fund_account_id: Optional[str] = None

    class Settings:
        name = "delivery_partners"
        indexes = [
            IndexModel([("partner", ASCENDING)], unique=True),
            IndexModel([("city", ASCENDING)]),
            IndexModel([("availability", ASCENDING)]),
            IndexModel([("review_count", ASCENDING)]),
        ]
