from beanie import Document, Link, PydanticObjectId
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


class OnboardingStatus(str, Enum):
    PENDING_DETAILS = "pending_details"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    RESUBMISSION_REQUIRED = "resubmission_required"
    SUSPENDED = "suspended"


class EmergencyContact(BaseModel):
    name: str
    phone: str
    relation: Optional[str] = None


class PayoutAccountStatus(str, Enum):
    NOT_CREATED = "not_created"
    CREATED = "created"
    FAILED = "failed"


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
    # Expo push token of the device the partner is logged in on; offers are pushed
    # here so they arrive even when the app is closed. Cleared on logout.
    push_token: Optional[str] = None
    last_login: Optional[datetime] = None
    vehicle_type: str
    vehicle_number: Optional[str] = None
    vehicle_model: Optional[str] = None
    asset_details: Optional[List[AssetDetails]] = None
    driving_license_number: Optional[str] = None
    driving_license: Optional[str] = None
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

    # Onboarding lifecycle. Defaults to APPROVED only so partners created before
    # this field existed keep working; register_delivery_partner always starts
    # new partners at PENDING_DETAILS. Anything other than APPROVED can log in
    # but is blocked from order operations (see routes/delivery/routes.py).
    onboarding_status: OnboardingStatus = OnboardingStatus.APPROVED
    region_id: Optional[str] = None  # the regional admin queue this application sits in
    submitted_at: Optional[datetime] = None
    reviewed_by: Optional[PydanticObjectId] = None  # admin user id
    reviewed_at: Optional[datetime] = None
    rejection_reason: Optional[str] = None
    resubmission_documents: List[str] = []  # field names the partner must fix, e.g. ["rc_photo"]
    resubmission_note: Optional[str] = None
    suspension_reason: Optional[str] = None

    # Details collected during onboarding (vehicle/licence/insurance fields above are reused).
    selfie_photo: Optional[str] = None
    emergency_contact: Optional[EmergencyContact] = None
    aadhaar_number: Optional[str] = None
    aadhaar_photo: Optional[str] = None
    pan_photo: Optional[str] = None
    rc_photo: Optional[str] = None
    driving_license_back: Optional[str] = None  # `driving_license` above is the front photo
    driving_license_expiry: Optional[datetime] = None
    insurance_photo: Optional[str] = None

    # Set once an admin approves the KYC (see payout_service.create_fund_account) -
    # the RazorpayX beneficiary this partner's payouts are sent to.
    razorpayx_contact_id: Optional[str] = None
    razorpayx_fund_account_id: Optional[str] = None
    payout_account_status: PayoutAccountStatus = PayoutAccountStatus.NOT_CREATED
    payout_account_error: Optional[str] = None  # last gateway error, so a failed create can be retried

    class Settings:
        name = "delivery_partners"
        indexes = [
            IndexModel([("partner", ASCENDING)], unique=True),
            IndexModel([("city", ASCENDING)]),
            IndexModel([("onboarding_status", ASCENDING), ("region_id", ASCENDING)]),
            IndexModel([("availability", ASCENDING)]),
            IndexModel([("review_count", ASCENDING)]),
        ]
