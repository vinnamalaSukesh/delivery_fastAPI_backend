from pydantic import BaseModel
from ..models.cart import AddonGroup, Addon
from typing import List, Optional
class UpdateToCartItemSchema(BaseModel):
    store: str | dict
    item: str | dict
    variant: str
    name: str 
    price: float
    preparation_time: Optional[int] = None
    quantity: int
    addons: List[AddonGroup] = []
    metadata: dict = {}

class RemoveItemSchema(BaseModel):
    store: str | dict
    item: str | dict
    variant: str
    name: str 
    price: float
    preparation_time: Optional[int] = None
    quantity: int
    addons: List[AddonGroup] = []
    metadata: dict = {}

class BulkRemoveFromCartSchema(BaseModel):
    items: List[RemoveItemSchema]