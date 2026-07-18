from pydantic import BaseModel
from ...common.models.order import OrderStatus
from typing import Optional

class TableReservationSchema(BaseModel):
    restaurant: str
    reservation_time: str
    number_of_people: int
    special_requests: Optional[str] = None
    booking_charges: float = 0.0
    transaction_id: Optional[str] = None

class TableReservationStatusUpdate(BaseModel):
    status: OrderStatus