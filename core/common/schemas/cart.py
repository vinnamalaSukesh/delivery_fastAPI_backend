from pydantic import BaseModel
from ..models.cart import AddonGroup, Addon
from typing import List

class AddToCartItemSchema(BaseModel):
    store: str | dict
    item: str | dict
    variant: str
    name: str 
    price: float
    quantity: int
    addons: List[AddonGroup] = []
    metadata: dict = {}