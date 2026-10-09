"""Push notifications to delivery partners through Expo's push service.

Offers are also written to Firebase Realtime Database (firebase_service); the push is
what reaches a partner whose app is closed or backgrounded. Failures are logged and
swallowed - a push is best-effort and must never break offer dispatch."""
import logging
from typing import Iterable

import httpx
from beanie import PydanticObjectId
from bson import DBRef

from ..common.models.auth import DeliveryPartner

logger = logging.getLogger(__name__)

EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"
OFFERS_CHANNEL_ID = "offers"  # must match the Android channel the app creates


async def _send(messages: list[dict]) -> list[dict]:
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(
            EXPO_PUSH_URL,
            json=messages,
            headers={"Accept": "application/json", "Accept-Encoding": "gzip, deflate"},
        )
    resp.raise_for_status()
    return resp.json().get("data", [])


async def notify_offer(
    user_ids: Iterable[str],
    *,
    order_id: str,
    restaurant_name: str,
    payout_amount: float,
    distance_km: float | None,
    timeout_seconds: int,
) -> None:
    """Push a new-order alert to each partner (by user id) that has a registered device."""
    partners = [
        p for p in [
            await DeliveryPartner.find_one(DeliveryPartner.user == DBRef("users", PydanticObjectId(uid)))
            for uid in user_ids
        ] if p and p.push_token
    ]
    if not partners:
        return

    distance = f" · {distance_km:.1f} km" if distance_km is not None else ""
    messages = [
        {
            "to": p.push_token,
            "title": "New delivery request",
            "body": f"{restaurant_name} · ₹{payout_amount:.0f}{distance}",
            "data": {"type": "delivery_offer", "order_id": order_id},
            "sound": "default",
            "priority": "high",
            "channelId": OFFERS_CHANNEL_ID,
            "ttl": timeout_seconds,  # worthless once the offer moves on, so don't deliver it late
        }
        for p in partners
    ]
    try:
        tickets = await _send(messages)
    except Exception:
        logger.exception("Expo push send failed for order %s", order_id)
        return

    # A token Expo reports as unregistered belongs to an uninstalled app - drop it so we stop trying.
    for partner, ticket in zip(partners, tickets):
        if ticket.get("status") == "error":
            logger.warning("Push to partner %s failed: %s", partner.id, ticket.get("message"))
            if (ticket.get("details") or {}).get("error") == "DeviceNotRegistered":
                partner.push_token = None
                await partner.save()
