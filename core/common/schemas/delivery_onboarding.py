import re
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, field_validator
from ..models.delivery_partner import EmergencyContact, KycAddress

VEHICLE_TYPES = {"bike", "scooter", "cycle", "ev"}
# Fields an admin can send back for fixing - checked so a typo can't leave the rider with nothing to edit.
RESUBMITTABLE_FIELDS = {
    "selfie_photo", "kyc_address", "emergency_contact", "aadhaar_number", "aadhaar_photo",
    "pan_number", "pan_photo", "vehicle_type", "vehicle_number", "rc_photo",
    "driving_license_number", "driving_license", "driving_license_back", "driving_license_expiry",
    "insurance_photo", "vehicle_insurance_expiry", "bank_details",
}


class OnboardingDetailsPayload(BaseModel):
    """Draft save - every field optional so the app can save screen by screen."""

    selfie_photo: Optional[str] = None
    kyc_address: Optional[KycAddress] = None
    emergency_contact: Optional[EmergencyContact] = None
    aadhaar_number: Optional[str] = None
    aadhaar_photo: Optional[str] = None
    pan_number: Optional[str] = None
    pan_photo: Optional[str] = None
    vehicle_type: Optional[str] = None
    vehicle_number: Optional[str] = None
    rc_photo: Optional[str] = None
    driving_license_number: Optional[str] = None
    driving_license: Optional[str] = None  # front photo
    driving_license_back: Optional[str] = None
    driving_license_expiry: Optional[datetime] = None
    insurance_photo: Optional[str] = None
    vehicle_insurance_expiry: Optional[datetime] = None

    @field_validator("aadhaar_number")
    @classmethod
    def _aadhaar(cls, v):
        if v is not None and not re.fullmatch(r"\d{12}", v):
            raise ValueError("Aadhaar number must be 12 digits.")
        return v

    @field_validator("pan_number")
    @classmethod
    def _pan(cls, v):
        if v is None:
            return v
        v = v.upper()
        if not re.fullmatch(r"[A-Z]{5}\d{4}[A-Z]", v):
            raise ValueError("Invalid PAN number.")
        return v

    @field_validator("vehicle_type")
    @classmethod
    def _vehicle_type(cls, v):
        if v is None:
            return v
        v = v.lower()
        if v not in VEHICLE_TYPES:
            raise ValueError(f"Vehicle type must be one of {sorted(VEHICLE_TYPES)}.")
        return v


class OnboardingBankPayload(BaseModel):
    account_holder_name: Optional[str] = None
    account_number: Optional[str] = None
    ifsc_code: Optional[str] = None
    bank_name: str = ""
    branch_name: str = ""
    upi_id: Optional[str] = None

    @field_validator("ifsc_code")
    @classmethod
    def _ifsc(cls, v):
        if v is None:
            return v
        v = v.upper()
        if not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", v):
            raise ValueError("Invalid IFSC code.")
        return v

    @field_validator("account_number")
    @classmethod
    def _acct(cls, v):
        if v is not None and not re.fullmatch(r"\d{6,18}", v):
            raise ValueError("Account number must be 6-18 digits.")
        return v

    @field_validator("upi_id")
    @classmethod
    def _upi(cls, v):
        if v is not None and not re.fullmatch(r"[\w.\-]{2,}@[\w]{2,}", v):
            raise ValueError("Invalid UPI ID.")
        return v


class RejectPayload(BaseModel):
    reason: str


class ResubmissionPayload(BaseModel):
    documents: List[str]
    note: Optional[str] = None

    @field_validator("documents")
    @classmethod
    def _docs(cls, v):
        if not v:
            raise ValueError("List at least one document to fix.")
        bad = set(v) - RESUBMITTABLE_FIELDS
        if bad:
            raise ValueError(f"Unknown fields: {sorted(bad)}. Allowed: {sorted(RESUBMITTABLE_FIELDS)}.")
        return v


class ProfileUpdatePayload(BaseModel):
    """Self-service edits that don't need KYC re-verification. Documents, address and
    bank details are deliberately absent - those go through the admin review flow."""

    name: Optional[str] = None
    email: Optional[str] = None
    profile_pic: Optional[str] = None
    emergency_contact: Optional[EmergencyContact] = None
    vehicle_model: Optional[str] = None

    @field_validator("name", "vehicle_model")
    @classmethod
    def _trim(cls, v):
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("This field cannot be empty.")
        return v[:80]

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        if v is None:
            return v
        v = v.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
            raise ValueError("Enter a valid email address.")
        return v


class PushTokenPayload(BaseModel):
    token: str

    @field_validator("token")
    @classmethod
    def _expo_token(cls, v):
        v = v.strip()
        if not re.fullmatch(r"Expo(nent)?PushToken\[[^\]\s]+\]", v):
            raise ValueError("Not a valid Expo push token.")
        return v


class SuspendPayload(BaseModel):
    reason: str


class ReassignPayload(BaseModel):
    region_id: str
