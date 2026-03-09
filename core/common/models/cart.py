from typing import List, Optional, Dict, Any
from enum import Enum
from pydantic import BaseModel, model_validator
from beanie import Document, Link, PydanticObjectId
import pymongo
from .auth import User
from ...food.models.restaurant import Restaurant
from ...food.models.menu import MenuItem
class CartType(str, Enum):
    FOOD = "food"
    GROCERY = "grocery"
    PHARMACY = "pharmacy"

class Addon(BaseModel):
    name: str
    price: float

class AddonGroup(BaseModel):
    name: str
    addons: List[Addon] = []
class CartItem(BaseModel):
    store: Link[Restaurant]
    item: Link[MenuItem]
    variant: str
    name: str 
    price: float
    preparation_time: int
    quantity: int
    addons: Optional[List[AddonGroup]] = None 
    metadata: Dict[str, Any] = {} 

    @property
    def total_price(self) -> float:
        base = self.price * self.quantity
        addon_total = 0
        if self.addons:
            for group in self.addons:
                for addon in group.addons:
                    addon_total += addon.price
        return base + (addon_total * self.quantity)

class Cart(Document):
    user: Link[User]
    type: CartType
    items: List[CartItem] = []
    
    class Settings:
        name = "carts"
        indexes = [
            pymongo.IndexModel(
                [("user", pymongo.ASCENDING), ("type", pymongo.ASCENDING)], unique=True
            )
        ]

    @property
    def final_price(self) -> float:
        return sum(item.total_price for item in self.items)

    @model_validator(mode='after')
    def validate_cart_consistency(self):
        if self.type != CartType.FOOD:
            for item in self.items:
                if item.addons:
                    raise ValueError(f"Addons are not allowed in {self.type} carts.")
        return self