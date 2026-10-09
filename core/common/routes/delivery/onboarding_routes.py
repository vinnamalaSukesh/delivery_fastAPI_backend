"""Delivery partner onboarding - the screens a pending partner is allowed to use.

Order operations stay blocked until the partner is approved (see _get_partner
in routes.py); everything here only touches the partner's own application."""
from datetime import datetime, timezone
from beanie import Link
from bson import DBRef
from fastapi import APIRouter, Depends
from ...models.auth import DeliveryPartner, OnboardingStatus, Region, Role, User
from ...models.bank import BankDetails
from ...schemas.delivery_onboarding import OnboardingBankPayload, OnboardingDetailsPayload, ProfileUpdatePayload, PushTokenPayload
from ....services.auth_dependencies import require_role
from ....services.http import *
from ....services import onboarding_service, payout_service

router = APIRouter()


def _mask(value: str | None) -> str | None:
    return None if not value else "*" * max(len(value) - 4, 0) + value[-4:]


async def _partner_for(user) -> DeliveryPartner | None:
    return await DeliveryPartner.find_one(DeliveryPartner.user == DBRef("users", user['id']))


async def _serialize(partner: DeliveryPartner) -> dict:
    bank = partner.bank_details
    # Freshly loaded partners hold a Link; one that just had a bank record assigned holds the document itself.
    if isinstance(bank, Link):
        bank = await BankDetails.get(bank.ref.id)
    data = partner.model_dump(
        mode="json",
        include={
            "onboarding_status", "region_id", "city", "submitted_at", "rejection_reason",
            "resubmission_documents", "resubmission_note", "suspension_reason",
            "selfie_photo", "kyc_address", "emergency_contact", "pan_number", "pan_photo",
            "aadhaar_photo", "vehicle_type", "vehicle_number", "rc_photo", "driving_license_number",
            "driving_license", "driving_license_back", "driving_license_expiry", "insurance_photo",
            "vehicle_insurance_expiry", "payout_account_status",
        },
    )
    data["id"] = str(partner.id)
    data["aadhaar_number"] = _mask(partner.aadhaar_number)
    data["editable"] = partner.onboarding_status in onboarding_service.EDITABLE_STATUSES
    data["missing_fields"] = onboarding_service.missing_fields(partner)
    data["bank"] = None if not bank else {
        "account_holder_name": bank.account_holder_name,
        "account_number": _mask(bank.account_number),
        "ifsc_code": bank.ifsc_code,
        "bank_name": bank.bank_name,
        "upi_id": bank.upi_id,
    }
    return data


@router.get('/onboarding')
async def get_onboarding(user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can view onboarding."))):
    partner = await _partner_for(user)
    if not partner:
        return NotFoundError('Delivery partner profile not found')
    return await _serialize(partner)


@router.get('/profile')
async def get_profile(user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can view their profile."))):
    """Everything the profile screen shows: the onboarding data (documents, vehicle,
    bank - already masked by _serialize) plus account details and performance stats."""
    partner = await _partner_for(user)
    if not partner:
        return NotFoundError('Delivery partner profile not found')

    account = await User.get(user['id'])
    region = await Region.get(partner.region_id) if partner.region_id else None

    data = await _serialize(partner)
    data["account"] = {
        "name": account.name if account else None,
        "phone": account.phone if account else None,
        "email": account.email if account else None,
        "profile_pic": account.profile_pic if account else None,
        "joined_at": account.created_at.isoformat() if account else None,
    }
    data["region_name"] = region.name if region else None
    data["vehicle_model"] = partner.vehicle_model
    data["kyc_status"] = partner.kyc_status.value
    data["stats"] = {
        "rating": partner.rating or 0.0,
        "review_count": partner.review_count or 0,
        "total_trips": partner.total_trips or 0,
        "acceptance_rate": partner.acceptance_rate or 0.0,
        "cancellation_rate": partner.cancellation_rate or 0.0,
        "avg_delivery_time": partner.avg_delivery_time or 0.0,
        "today_earnings": partner.today_earnings or 0.0,
        "floating_cash": partner.floating_cash or 0.0,
        "payout_frequency": partner.payout_frequency,
    }
    return data


@router.put('/profile')
async def update_profile(
    payload: ProfileUpdatePayload,
    user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can edit their profile.")),
):
    """Edits that don't need KYC re-verification. Only fields present in the request
    are changed; the response is the full refreshed profile."""
    partner = await _partner_for(user)
    if not partner:
        return NotFoundError('Delivery partner profile not found')
    account = await User.get(user['id'])
    if not account:
        return NotFoundError('User not found')

    sent = payload.model_dump(exclude_unset=True)

    if sent.get("email") and sent["email"] != account.email:
        if await User.find_one(User.email == sent["email"]):
            return ConflictError('This email is already used by another account')
    for field in ("name", "email", "profile_pic"):
        if field in sent:
            setattr(account, field, sent[field])
    await account.save()

    if "vehicle_model" in sent:
        partner.vehicle_model = sent["vehicle_model"]
    if payload.emergency_contact is not None:
        partner.emergency_contact = payload.emergency_contact
    await partner.save()

    return await get_profile(user)


@router.put('/push-token')
async def register_push_token(
    payload: PushTokenPayload,
    user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can register for notifications.")),
):
    """Called by the app after login with this device's Expo push token. One token per
    partner: logging in on a new phone replaces the old one, and a token that
    moves to a different partner (shared phone) is taken off the previous one."""
    partner = await _partner_for(user)
    if not partner:
        return NotFoundError('Delivery partner profile not found')

    await DeliveryPartner.find(
        {"push_token": payload.token, "_id": {"$ne": partner.id}}
    ).update_many({"$set": {"push_token": None}})
    partner.push_token = payload.token
    await partner.save()
    return {"message": "Push token saved"}


@router.delete('/push-token')
async def clear_push_token(user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can manage notifications."))):
    """Called on logout so this phone stops receiving the previous rider's offers."""
    partner = await _partner_for(user)
    if not partner:
        return NotFoundError('Delivery partner profile not found')
    partner.push_token = None
    await partner.save()
    return {"message": "Push token cleared"}


@router.put('/onboarding/details')
async def save_onboarding_details(
    payload: OnboardingDetailsPayload,
    user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can edit onboarding.")),
):
    partner = await _partner_for(user)
    if not partner:
        return NotFoundError('Delivery partner profile not found')
    if partner.onboarding_status not in onboarding_service.EDITABLE_STATUSES:
        return ConflictError('Application can not be edited in its current status.')

    for field in payload.model_dump(exclude_unset=True, exclude_none=True):
        setattr(partner, field, getattr(payload, field))
    await partner.save()
    return await _serialize(partner)


@router.put('/onboarding/bank')
async def save_onboarding_bank(
    payload: OnboardingBankPayload,
    user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can edit bank details.")),
):
    partner = await _partner_for(user)
    if not partner:
        return NotFoundError('Delivery partner profile not found')
    approved = partner.onboarding_status == OnboardingStatus.APPROVED
    if not approved and partner.onboarding_status not in onboarding_service.EDITABLE_STATUSES:
        return ConflictError('Bank details can not be edited in the current status.')
    if not ((payload.account_number and payload.ifsc_code) or payload.upi_id):
        return BadRequestError('Provide account number with IFSC code, or a UPI ID.')
    holder = payload.account_holder_name or user.get('name')
    if not holder:
        return BadRequestError('Account holder name is required.')

    now = datetime.now(timezone.utc)
    existing = await BankDetails.get(partner.bank_details.ref.id) if partner.bank_details else None
    fields = dict(
        account_holder_name=holder,
        account_number=payload.account_number or "",
        ifsc_code=payload.ifsc_code or "",
        bank_name=payload.bank_name,
        branch_name=payload.branch_name,
        upi_id=payload.upi_id,
        updated_at=now,
    )
    if existing and not approved:
        for k, v in fields.items():
            setattr(existing, k, v)
        await existing.save()
    else:
        # After approval a changed account is a new record (and a new RazorpayX fund account),
        # so the old record is not rewritten.
        bank = BankDetails(**fields, created_at=now)
        await bank.insert()
        partner.bank_details = bank
        await partner.save()
        if approved:
            partner = await payout_service.replace_fund_account(partner.id)
    return await _serialize(partner)


@router.post('/onboarding/submit')
async def submit_onboarding(user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can submit onboarding."))):
    partner = await _partner_for(user)
    if not partner:
        return NotFoundError('Delivery partner profile not found')
    if partner.onboarding_status not in onboarding_service.EDITABLE_STATUSES:
        return ConflictError('Application has already been submitted.')

    missing = onboarding_service.missing_fields(partner)
    if missing:
        return UnprocessableEntityError(f"Missing details: {', '.join(missing)}")
    expired = onboarding_service.expired_fields(partner)
    if expired:
        return UnprocessableEntityError(f"Expired documents: {', '.join(expired)}")

    onboarding_service.set_status(partner, OnboardingStatus.SUBMITTED)
    partner.submitted_at = datetime.now(timezone.utc)
    partner.resubmission_documents = []
    partner.resubmission_note = None
    partner.rejection_reason = None
    await partner.save()
    return await _serialize(partner)
