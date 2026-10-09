"""Admin review of delivery partner applications.

Regional admins only see and act on applications in their own regions; the
super admin sees all of them and can also reassign or overturn a rejection."""
from datetime import datetime, timezone
from typing import Optional
from beanie import Link, PydanticObjectId
from bson import ObjectId
from fastapi import APIRouter, Depends, Request
from ...models.auth import DeliveryPartner, OnboardingStatus, Region, Role, User
from ...models.bank import BankDetails
from ...models.delivery_offer import DeliveryOffer, OfferOutcome
from ...schemas.delivery_onboarding import ReassignPayload, RejectPayload, ResubmissionPayload, SuspendPayload
from ....services.http import *
from ....services.audit import log_admin_action
from ....services.auth_dependencies import require_role
from ....services import geo_service, onboarding_service, payout_service

router = APIRouter()

S = OnboardingStatus
REVIEWABLE = {S.SUBMITTED, S.UNDER_REVIEW}
reviewer = require_role(Role.ADMIN, Role.SUPER_ADMIN, message="Only admins can review delivery partners.")


def _is_super(user: dict) -> bool:
    return Role.SUPER_ADMIN in (user.get("roles") or [])


async def _load(partner_id: str, user: dict):
    """(partner, error_response) - 404 for an unknown id, 401 for another region's partner."""
    if not ObjectId.is_valid(partner_id):
        return None, NotFoundError("Delivery partner not found.")
    partner = await DeliveryPartner.get(partner_id)
    if not partner:
        return None, NotFoundError("Delivery partner not found.")
    if not await onboarding_service.can_manage(user, partner):
        return None, UnauthorizedError("This partner is not in a region you manage.")
    return partner, None


def _row(partner: DeliveryPartner, user: Optional[User]) -> dict:
    return {
        "id": str(partner.id),
        "name": user.name if user else None,
        "phone": partner.partner,
        "city": partner.city,
        "region_id": partner.region_id,
        "vehicle_type": partner.vehicle_type,
        "onboarding_status": partner.onboarding_status,
        "submitted_at": partner.submitted_at,
        "payout_account_status": partner.payout_account_status,
    }


@router.get('/delivery-partners')
async def list_partner_applications(
    status: Optional[OnboardingStatus] = None,
    region_id: Optional[str] = None,
    page: int = 1,
    limit: int = 20,
    user=Depends(reviewer),
):
    query: dict = {}
    if status:
        query["onboarding_status"] = status.value
    if _is_super(user):
        if region_id:
            query["region_id"] = region_id
    else:
        mine = await onboarding_service.admin_region_ids(user["id"])
        if region_id and region_id not in mine:
            return UnauthorizedError("You do not manage this region.")
        query["region_id"] = region_id if region_id else {"$in": mine}

    total = await DeliveryPartner.find(query).count()
    partners = await DeliveryPartner.find(query, fetch_links=True).sort("-submitted_at").skip((page - 1) * limit).limit(limit).to_list()
    # Per-status counts for the queue tabs, within the same region scope but ignoring the status filter.
    scope = {k: v for k, v in query.items() if k != "onboarding_status"}
    counts = {st.value: await DeliveryPartner.find({**scope, "onboarding_status": st.value}).count() for st in OnboardingStatus}
    return {
        "total": total,
        "page": page,
        "items": [_row(p, p.user if isinstance(p.user, User) else None) for p in partners],
        "counts": counts,
    }


@router.get('/delivery-partners/{partner_id}')
async def get_partner_application(partner_id: str, user=Depends(reviewer)):
    partner, err = await _load(partner_id, user)
    if err:
        return err
    partner = await DeliveryPartner.get(partner.id, fetch_links=True)
    bank = partner.bank_details
    # fetch_links=True above already resolved the link into the document itself.
    if isinstance(bank, Link):
        bank = await BankDetails.get(bank.ref.id)
    data = partner.model_dump(mode="json", exclude={"user", "bank_details", "current_loc"})
    data["id"] = str(partner.id)
    data["name"] = partner.user.name if isinstance(partner.user, User) else None
    data["missing_fields"] = onboarding_service.missing_fields(partner)
    data["expired_fields"] = onboarding_service.expired_fields(partner)
    data["bank"] = None if not bank else bank.model_dump(mode="json", exclude={"verified_by", "id"})
    return data


@router.get('/delivery-partners/{partner_id}/offer-stats')
async def get_partner_offer_stats(partner_id: str, user=Depends(reviewer)):
    """How a partner responds to offers: counts per outcome plus the derived rates."""
    partner, err = await _load(partner_id, user)
    if err:
        return err
    rows = await DeliveryOffer.get_pymongo_collection().aggregate([
        # DeliveryOffer.partner_id holds the User id, not the DeliveryPartner doc id.
        {"$match": {"partner_id": partner.user.ref.id}},
        {"$group": {"_id": "$outcome", "count": {"$sum": 1}}},
    ]).to_list(None)
    counts = {o.value: 0 for o in OfferOutcome}
    for row in rows:
        counts[row["_id"]] = row["count"]

    offered = sum(counts.values())
    # Everything except an offer still open (or never answered) was a reply to an accepted offer.
    accepted = (counts["accepted"] + counts["completed"]
                + counts["cancelled_after_accept"] + counts["abandoned_after_accept"])
    dropped = counts["cancelled_after_accept"] + counts["abandoned_after_accept"]

    def rate(part: int, whole: int):
        return round(part / whole * 100, 1) if whole else None

    return {
        "partner_id": partner_id,
        "total_offered": offered,
        "accepted": accepted,
        "rejected": counts["rejected"],
        "expired": counts["expired"],
        "cancelled_after_accept": counts["cancelled_after_accept"],
        "abandoned_after_accept": counts["abandoned_after_accept"],
        "completed": counts["completed"],
        "acceptance_rate": rate(accepted, offered),
        "after_accept_drop_rate": rate(dropped, accepted),
        "completion_rate": rate(counts["completed"], accepted),
    }


@router.put('/delivery-partners/{partner_id}/review')
async def start_review(partner_id: str, user=Depends(reviewer)):
    partner, err = await _load(partner_id, user)
    if err:
        return err
    if partner.onboarding_status != S.SUBMITTED:
        return ConflictError("Only submitted applications can be moved to review.")
    onboarding_service.set_status(partner, S.UNDER_REVIEW)
    partner.reviewed_by = PydanticObjectId(user["id"])
    await partner.save()
    await log_admin_action(user, "delivery_partner.review_start", "delivery_partner", partner.id,
                           f"Started reviewing delivery partner {partner.partner}")
    return {"onboarding_status": partner.onboarding_status}


@router.put('/delivery-partners/{partner_id}/kyc/approve')
async def approve_partner(partner_id: str, user=Depends(reviewer)):
    partner, err = await _load(partner_id, user)
    if err:
        return err
    # Overturning a rejection is for disputed decisions, so it's the super admin's call.
    allowed = REVIEWABLE | ({S.REJECTED} if _is_super(user) else set())
    if partner.onboarding_status not in allowed:
        return ConflictError(f"Can not approve an application that is {partner.onboarding_status.value}.")
    missing = onboarding_service.missing_fields(partner)
    if missing:
        return BadRequestError(f"Application is incomplete: {', '.join(missing)}")
    expired = onboarding_service.expired_fields(partner)
    if expired:
        return BadRequestError(f"Expired documents: {', '.join(expired)}")

    now = datetime.now(timezone.utc)
    onboarding_service.set_status(partner, S.APPROVED)
    partner.reviewed_by = PydanticObjectId(user["id"])
    partner.reviewed_at = now
    partner.rejection_reason = None
    partner.resubmission_documents = []
    partner.resubmission_note = None
    await partner.save()

    bank = await BankDetails.get(partner.bank_details.ref.id)
    bank.is_verified = True
    bank.verified_at = now
    bank.verified_by = PydanticObjectId(user["id"])
    await bank.save()

    await log_admin_action(user, "delivery_partner.approve", "delivery_partner", partner.id,
                           f"Approved delivery partner {partner.partner}")

    # Approval stands even if the gateway call fails - the admin can retry the payout account.
    try:
        partner = await payout_service.create_fund_account(partner.id)
    except ValueError as e:
        return {"message": "Approved, but payout account was not created.", "onboarding_status": S.APPROVED, "error": str(e)}
    return {
        "message": "Approved.",
        "onboarding_status": partner.onboarding_status,
        "payout_account_status": partner.payout_account_status,
        "payout_account_error": partner.payout_account_error,
    }


@router.put('/delivery-partners/{partner_id}/kyc/reject')
async def reject_partner(partner_id: str, payload: RejectPayload, user=Depends(reviewer)):
    partner, err = await _load(partner_id, user)
    if err:
        return err
    if partner.onboarding_status not in REVIEWABLE:
        return ConflictError(f"Can not reject an application that is {partner.onboarding_status.value}.")
    onboarding_service.set_status(partner, S.REJECTED)
    partner.rejection_reason = payload.reason
    partner.reviewed_by = PydanticObjectId(user["id"])
    partner.reviewed_at = datetime.now(timezone.utc)
    await partner.save()
    await log_admin_action(user, "delivery_partner.reject", "delivery_partner", partner.id,
                           f"Rejected delivery partner {partner.partner}: {payload.reason}")
    return {"onboarding_status": partner.onboarding_status}


@router.put('/delivery-partners/{partner_id}/kyc/resubmission')
async def request_resubmission(partner_id: str, payload: ResubmissionPayload, user=Depends(reviewer)):
    partner, err = await _load(partner_id, user)
    if err:
        return err
    if partner.onboarding_status not in REVIEWABLE:
        return ConflictError(f"Can not request changes on an application that is {partner.onboarding_status.value}.")
    onboarding_service.set_status(partner, S.RESUBMISSION_REQUIRED)
    partner.resubmission_documents = payload.documents
    partner.resubmission_note = payload.note
    partner.reviewed_by = PydanticObjectId(user["id"])
    partner.reviewed_at = datetime.now(timezone.utc)
    await partner.save()
    await log_admin_action(user, "delivery_partner.request_resubmission", "delivery_partner", partner.id,
                           f"Asked {partner.partner} to fix: {', '.join(payload.documents)}")
    return {"onboarding_status": partner.onboarding_status, "resubmission_documents": partner.resubmission_documents}


@router.put('/delivery-partners/{partner_id}/suspend')
async def suspend_partner(partner_id: str, payload: SuspendPayload, request: Request, user=Depends(reviewer)):
    partner, err = await _load(partner_id, user)
    if err:
        return err
    if partner.onboarding_status != S.APPROVED:
        return ConflictError("Only approved partners can be suspended.")
    onboarding_service.set_status(partner, S.SUSPENDED)
    partner.suspension_reason = payload.reason
    partner.availability = False
    await partner.save()
    # Live location/availability is keyed by the partner's user id (see routes/delivery/routes.py).
    await geo_service.mark_offline(request.app.state.redis, str(partner.user.ref.id))
    await log_admin_action(user, "delivery_partner.suspend", "delivery_partner", partner.id,
                           f"Suspended delivery partner {partner.partner}: {payload.reason}")
    return {"onboarding_status": partner.onboarding_status}


@router.put('/delivery-partners/{partner_id}/reinstate')
async def reinstate_partner(partner_id: str, user=Depends(reviewer)):
    partner, err = await _load(partner_id, user)
    if err:
        return err
    if partner.onboarding_status != S.SUSPENDED:
        return ConflictError("Only suspended partners can be reinstated.")
    onboarding_service.set_status(partner, S.APPROVED)
    partner.suspension_reason = None
    await partner.save()
    await log_admin_action(user, "delivery_partner.reinstate", "delivery_partner", partner.id,
                           f"Reinstated delivery partner {partner.partner}")
    return {"onboarding_status": partner.onboarding_status}


@router.put('/delivery-partners/{partner_id}/reassign')
async def reassign_partner(
    partner_id: str,
    payload: ReassignPayload,
    user=Depends(require_role(Role.SUPER_ADMIN, message="Only super admins can reassign applications.")),
):
    partner, err = await _load(partner_id, user)
    if err:
        return err
    if not ObjectId.is_valid(payload.region_id) or not await Region.find_one({"_id": ObjectId(payload.region_id), "is_active": True}):
        return NotFoundError("Region not found.")
    old = partner.region_id
    partner.region_id = payload.region_id
    await partner.save()
    await log_admin_action(user, "delivery_partner.reassign", "delivery_partner", partner.id,
                           f"Moved {partner.partner} from region {old} to {payload.region_id}")
    return {"region_id": partner.region_id}


@router.post('/delivery-partners/{partner_id}/payout-account/retry')
async def retry_payout_account(partner_id: str, user=Depends(reviewer)):
    partner, err = await _load(partner_id, user)
    if err:
        return err
    if partner.onboarding_status != S.APPROVED:
        return BadRequestError("Payout account can only be created for approved partners.")
    try:
        partner = await payout_service.create_fund_account(partner.id)
    except ValueError as e:
        return BadRequestError(str(e))
    return {
        "payout_account_status": partner.payout_account_status,
        "payout_account_error": partner.payout_account_error,
    }
