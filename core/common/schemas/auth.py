from pydantic import BaseModel, EmailStr, Field
from enum import Enum
from beanie import PydanticObjectId
from typing import Optional, Literal
from ..models.auth import Role

class RegisterCustomerPayload(BaseModel):
    phone: str

class UpdateCustomerPayload(BaseModel):
    user_id: PydanticObjectId
    name: Optional[str] = None
    email: Optional[EmailStr] = None
    profile_pic: Optional[str] = None

class RegisterAdminPayload(BaseModel):
    name: str
    email: EmailStr
    phone: str
    password: str
    role: Literal[Role.SELLER, Role.STORE_MANAGER]
    
class AddStaffPayload(BaseModel):
    name: str
    email: EmailStr
    phone: str
    password: str
    role: Literal[Role.STORE_MANAGER, Role.STAFF] = Role.STAFF

class UpdateAdminPayload(BaseModel):
    user_id: PydanticObjectId
    name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    password: Optional[str] = None

class UpdateLanguagePayload(BaseModel):
    language: str

class LoginPayload(BaseModel):
    email: str
    password: str

class StaffVerifyPayload(BaseModel):
    email: EmailStr
    password: str

class StaffSetPinPayload(BaseModel):
    email: EmailStr
    pin: str
    verify_token: str

class StaffPinVerifyPayload(BaseModel):
    email: EmailStr
    pin: str

class DeliverPartnerRegisterPayload(BaseModel):
    name: str
    phone: str
    city: str
    vehicle_type: str
    # Vehicle number and licence are collected later in onboarding (a cycle has neither).
    vehicle_number: Optional[str] = None
    driving_license: Optional[str] = None
    driving_liscence_number: Optional[str] = None
    region_id: str  # zone the rider picked from GET /auth/delivery/regions

class DeliverPartnerUpdatePayload(BaseModel):
    delivery_partner_id: PydanticObjectId
    name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[EmailStr] = None
    
    city: Optional[str] = None
    vehicle_number: Optional[str] = None
    vehicle_type: Optional[str] = None
    driving_license: Optional[str] = None
    driving_liscence_number: Optional[str] = None

class OTPRequest(BaseModel):
    phone_number: str 

class OTPVerify(BaseModel):
    phone_number: str
    otp_code: str