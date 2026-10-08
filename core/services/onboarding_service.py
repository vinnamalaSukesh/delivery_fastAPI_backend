from datetime import datetime, timezone
from typing import List, Optional
import h3
from beanie import PydanticObjectId
from bson import ObjectId
from ..common.models.auth import (
    DeliveryPartner, KycStatus, OnboardingStatus, Region, Role,
)

EDITABLE_STATUSES = {OnboardingStatus.PENDING_DETAILS, OnboardingStatus.RESUBMISSION_REQUIRED}

# Keeps the older kyc_status field (used by the dashboard counts) in step with onboarding_status.
_KYC_FOR = {
    OnboardingStatus.PENDING_DETAILS: KycStatus.NOT_SUBMITTED,
    OnboardingStatus.SUBMITTED: KycStatus.PENDING,
    OnboardingStatus.UNDER_REVIEW: KycStatus.PENDING,
    OnboardingStatus.APPROVED: KycStatus.VERIFIED,
    OnboardingStatus.SUSPENDED: KycStatus.VERIFIED,
    OnboardingStatus.REJECTED: KycStatus.REJECTED,
    OnboardingStatus.RESUBMISSION_REQUIRED: KycStatus.REJECTED,
}


def set_status(partner: DeliveryPartner, status: OnboardingStatus) -> None:
    partner.onboarding_status = status
    partner.kyc_status = _KYC_FOR[status]
    partner.is_suspended = status == OnboardingStatus.SUSPENDED


def missing_fields(partner: DeliveryPartner) -> List[str]:
    """Fields still needed before the application can be submitted."""
    required = [
        "selfie_photo", "kyc_address", "emergency_contact", "aadhaar_number", "pan_number",
        "vehicle_type", "vehicle_number", "bank_details",
    ]
    # A cycle has no registration, licence or insurance.
    if (partner.vehicle_type or "").lower() != "cycle":
        required += [
            "rc_photo", "driving_license_number", "driving_license", "driving_license_back",
            "driving_license_expiry", "insurance_photo", "vehicle_insurance_expiry",
        ]
    return [f for f in required if not getattr(partner, f, None)]


def expired_fields(partner: DeliveryPartner) -> List[str]:
    now = datetime.now(timezone.utc)
    out = []
    for f in ("driving_license_expiry", "vehicle_insurance_expiry"):
        v = getattr(partner, f)
        if v is not None and (v if v.tzinfo else v.replace(tzinfo=timezone.utc)) <= now:
            out.append(f)
    return out


async def resolve_region_id(region_id: str) -> Optional[str]:
    """The id of the active region the rider picked, or None if it doesn't exist."""
    if not ObjectId.is_valid(region_id):
        return None
    region = await Region.find_one({"_id": ObjectId(region_id), "is_active": True})
    return str(region.id) if region else None


def region_containing(regions: List[Region], lat: float, lng: float) -> Optional[Region]:
    """The region whose H3 cells include this point, or None if it's outside all of them."""
    for region in regions:
        if not region.h3_indices:
            continue
        # `region.resolution` is the map zoom the admin used; the stored cells can be finer
        # (the admin panel saves them at 9), so read the resolution off the cells themselves.
        cell_resolution = h3.get_resolution(region.h3_indices[0])
        if h3.latlng_to_cell(lat, lng, cell_resolution) in region.h3_indices:
            return region
    return None


async def admin_region_ids(user_id: PydanticObjectId | str) -> List[str]:
    regions = await Region.find({"admins": str(user_id)}).to_list()
    return [str(r.id) for r in regions]


async def can_manage(user: dict, partner: DeliveryPartner) -> bool:
    if Role.SUPER_ADMIN in (user.get("roles") or []):
        return True
    return bool(partner.region_id) and partner.region_id in await admin_region_ids(user["id"])
