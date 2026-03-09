from pydantic import BaseModel
from typing import List, Optional
from beanie import PydanticObjectId
from .cart import AddonGroup
from typing import Dict, Any

class OrderItem(BaseModel):
    item: PydanticObjectId
    name: str
    variant: Optional[str] = None
    price: float
    quantity: int
    addons: List[AddonGroup] = []
    metadata: Dict[str, Any] = {}

class OrderCreate(BaseModel):
    order_type: str
    order_for: str
    payment_method: str
    transaction_id: Optional[str] = None
    items: List[OrderItem]
    items_price: float
    tax_fee: float = 0.0
    delivery_fee: float = 0.0
    platform_fee: float = 0.0
    coupons_discount: float = 0.0
    total_price: float
    final_price: float

    address_id: Optional[str] = None
    pickup_time: Optional[str] = None
    instructions: Optional[str] = None