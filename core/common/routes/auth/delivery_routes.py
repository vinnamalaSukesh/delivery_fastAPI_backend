from bson import DBRef
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, Request
from redis.asyncio import Redis
from ....services.http import ConflictError, NotFoundError, BadRequestError
from ....services.jwt import create_access_token, create_refresh_token
from ....services.auth_dependencies import require_role
from ...models.auth import User, Role, Region, DeliveryPartner, OnboardingStatus, KycStatus
from ....services import onboarding_service
from ...schemas.auth import OTPVerify, DeliverPartnerRegisterPayload

router = APIRouter()


@router.post('/delivery/verify-otp')
async def verify_otp_and_login_delivery(payload: OTPVerify, request: Request):
    phone = payload.phone_number
    input_otp = payload.otp_code
    redis_key = f"otp:{phone}"

    redis_client: Redis = request.app.state.redis
    stored_otp = await redis_client.get(redis_key)
    if not stored_otp:
        return NotFoundError('Otp not found to the specified phone no:')
    if stored_otp != input_otp:
        return ConflictError('Otp not match!')
    await redis_client.delete(redis_key)

    user = await User.find_one({"phone": phone})
    if not user:
        user = User(phone=phone, roles=[Role.DELIVERY_PERSON], is_active=True, created_at=datetime.now(timezone.utc))
        await user.insert()
    elif Role.DELIVERY_PERSON not in user.roles:
        user.roles.append(Role.DELIVERY_PERSON)
        await user.save()

    delivery_partner = await DeliveryPartner.find_one(DeliveryPartner.user == DBRef("users", user.id))

    access_token = create_access_token({"id": str(user.id), "roles": user.roles})
    refresh_token = create_refresh_token({"id": str(user.id), "roles": user.roles})
    return {
        "message": "OTP verified successfully.",
        "user_id": str(user.id),
        "access_token": access_token,
        "refresh_token": refresh_token,
        "needs_registration": delivery_partner is None,
        "onboarding_status": delivery_partner.onboarding_status if delivery_partner else None,
    }


@router.get('/delivery/regions')
async def list_signup_regions(lat: Optional[float] = None, lng: Optional[float] = None):
    """Public: the active regions a rider can choose from at signup. With lat/lng,
    `suggested_region_id` is the region containing that point (the app pre-selects it)."""
    regions = await Region.find({"is_active": True}).sort("name").to_list()
    suggested = onboarding_service.region_containing(regions, lat, lng) if lat is not None and lng is not None else None
    print(f"regions: {regions} suggested: {suggested}")
    return {
        "regions": [{"id": str(r.id), "name": r.name, "description": r.description} for r in regions],
        "suggested_region_id": str(suggested.id) if suggested else None,
    }


@router.post('/delivery/register')
async def register_delivery_partner(
    payload: DeliverPartnerRegisterPayload,
    user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can register a partner profile.")),
):
    existing = await DeliveryPartner.find_one(DeliveryPartner.user == DBRef("users", user['id']))
    if existing:
        return ConflictError('Delivery partner profile already exists.')

    region_id = await onboarding_service.resolve_region_id(payload.region_id)
    if not region_id:
        return BadRequestError('Selected region is not available.')

    user_doc = await User.get(user['id'])
    user_doc.name = payload.name
    await user_doc.save()

    partner = DeliveryPartner(
        user=user_doc,
        partner=user_doc.phone,
        city=payload.city,
        vehicle_type=payload.vehicle_type,
        vehicle_number=payload.vehicle_number,
        driving_license=payload.driving_license,
        driving_license_number=payload.driving_liscence_number,
        onboarding_status=OnboardingStatus.PENDING_DETAILS,
        kyc_status=KycStatus.NOT_SUBMITTED,
        region_id=region_id,
    )
    await partner.insert()
    return {
        "message": "Delivery partner registered successfully.",
        "delivery_partner_id": str(partner.id),
        "onboarding_status": partner.onboarding_status,
        "region_id": partner.region_id,
    }
