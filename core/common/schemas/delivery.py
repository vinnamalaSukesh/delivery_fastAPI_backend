from typing import Literal, Optional
from pydantic import BaseModel


class LocationPingPayload(BaseModel):
    lng: float
    lat: float


class PartnerStatusUpdatePayload(BaseModel):
    status: Literal["online", "offline"]  # "busy" is system-managed, not client-settable
    lng: Optional[float] = None  # optional position seed when going online
    lat: Optional[float] = None


class DeliveredConfirmPayload(BaseModel):
    otp: str
