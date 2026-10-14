from beanie import Document, PydanticObjectId
from pymongo import IndexModel, ASCENDING
from typing import Optional
from datetime import datetime
from enum import Enum


class OfferOutcome(str, Enum):
    OFFERED = "offered"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    EXPIRED = "expired"  # no reply in time, or another partner accepted first
    CANCELLED_AFTER_ACCEPT = "cancelled_after_accept"  # accepted, then used the cancel endpoint
    ABANDONED_AFTER_ACCEPT = "abandoned_after_accept"  # accepted, then never picked up in time
    LOST_CONTACT = "lost_contact"  # accepted, then no location written for too long
    COMPLETED = "completed"


class DeliveryOffer(Document):
    """One row per (order, partner, round) offer, used for partner performance analysis."""
    order_id: PydanticObjectId
    partner_id: PydanticObjectId
    round_number: int
    distance_km: Optional[float] = None
    payout: Optional[float] = None
    outcome: OfferOutcome = OfferOutcome.OFFERED
    offered_at: datetime
    responded_at: Optional[datetime] = None

    class Settings:
        name = "delivery_offers"
        indexes = [
            IndexModel([("partner_id", ASCENDING), ("outcome", ASCENDING)]),
            IndexModel([("order_id", ASCENDING), ("outcome", ASCENDING)]),
        ]
