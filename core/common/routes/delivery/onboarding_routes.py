"""Delivery partner onboarding - the screens a pending partner is allowed to use.

Order operations stay blocked until the partner is approved (see _get_partner
in routes.py); everything here only touches the partner's own application."""
from datetime import datetime, timezone
from beanie import Link
from bson import DBRef
from fastapi import APIRouter, Depends
from ...models.auth import DeliveryPartner, OnboardingStatus, Region, Role
from ...models.bank import BankDetails
from ...schemas.delivery_onboarding import OnboardingBankPayload, OnboardingDetailsPayload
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
