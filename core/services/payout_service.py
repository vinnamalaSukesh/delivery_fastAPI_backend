import logging
import httpx
from beanie import PydanticObjectId
from ..common.models.globals import Config
from ..common.models.auth import DeliveryPartner, OnboardingStatus, PayoutAccountStatus

logger = logging.getLogger(__name__)

RAZORPAYX_BASE_URL = "https://api.razorpay.com/v1"


async def _post(config: Config, path: str, body: dict) -> dict:
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.post(
            f"{RAZORPAYX_BASE_URL}{path}",
            json=body,
            auth=(config.razorpayx_key_id, config.razorpayx_key_secret),
        )
    if resp.status_code >= 400:
        try:
            detail = resp.json().get("error", {}).get("description") or resp.text
        except ValueError:
            detail = resp.text
        raise ValueError(detail)
    return resp.json()


async def create_fund_account(partner_id: PydanticObjectId | str) -> DeliveryPartner:
    """Create the RazorpayX beneficiary (contact + fund account) for an approved partner.

    Safe to call repeatedly: it does nothing once the fund account exists, and
    reuses the contact if a previous attempt created it but the fund account
    step failed. A gateway failure is recorded on the partner
    (payout_account_status=FAILED) instead of raised, so approval still succeeds
    and the step can be retried.
    """
    partner = await DeliveryPartner.get(partner_id, fetch_links=True)
    if not partner:
        raise ValueError("Delivery partner not found.")
    if partner.razorpayx_fund_account_id:
        return partner

    bank = partner.bank_details
    if not bank:
        raise ValueError("Partner has no bank details to create a payout account from.")

    config = await Config.get_instance()
    if not config.razorpayx_key_id or not config.razorpayx_key_secret:
        raise ValueError("RazorpayX keys are not configured.")

    try:
        if not partner.razorpayx_contact_id:
            contact = await _post(config, "/contacts", {
                "name": bank.account_holder_name,
                "contact": partner.partner,
                "type": "employee",
                "reference_id": str(partner.id),
            })
            # Saved straight away so a failure below doesn't orphan the contact.
            partner.razorpayx_contact_id = contact["id"]
            await partner.save()

        if bank.upi_id and not bank.account_number:
            fund_body = {"account_type": "vpa", "vpa": {"address": bank.upi_id}}
        else:
            fund_body = {
                "account_type": "bank_account",
                "bank_account": {
                    "name": bank.account_holder_name,
                    "ifsc": bank.ifsc_code,
                    "account_number": bank.account_number,
                },
            }
        fund_account = await _post(config, "/fund_accounts", {
            "contact_id": partner.razorpayx_contact_id,
            **fund_body,
        })
        partner.razorpayx_fund_account_id = fund_account["id"]
        partner.payout_account_status = PayoutAccountStatus.CREATED
        partner.payout_account_error = None
    except (ValueError, httpx.HTTPError) as e:
        logger.error(f"RazorpayX fund account creation failed for partner {partner.id}: {e}")
        partner.payout_account_status = PayoutAccountStatus.FAILED
        partner.payout_account_error = str(e)
    await partner.save()
    return partner


async def ensure_payout_account(partner_id: PydanticObjectId | str) -> DeliveryPartner:
    """Call before paying a partner: creates the beneficiary if approval-time
    creation failed or never ran. Raises ValueError if the partner can't be paid."""
    partner = await DeliveryPartner.get(partner_id)
    if not partner:
        raise ValueError("Delivery partner not found.")
    if partner.onboarding_status != OnboardingStatus.APPROVED:
        raise ValueError("Only approved delivery partners can be paid.")
    if not partner.razorpayx_fund_account_id:
        partner = await create_fund_account(partner.id)
    if not partner.razorpayx_fund_account_id:
        raise ValueError(partner.payout_account_error or "Payout account could not be created.")
    return partner


async def replace_fund_account(partner_id: PydanticObjectId | str) -> DeliveryPartner:
    """Bank details changed after approval. RazorpayX fund accounts can't be edited,
    so drop the old one (the contact is kept) and create a new one from the new details."""
    partner = await DeliveryPartner.get(partner_id)
    partner.razorpayx_fund_account_id = None
    partner.payout_account_status = PayoutAccountStatus.NOT_CREATED
    partner.payout_account_error = None
    await partner.save()
    return await create_fund_account(partner.id)
