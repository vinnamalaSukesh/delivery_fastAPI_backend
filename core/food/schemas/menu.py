from beanie import PydanticObjectId
from pydantic import BaseModel
from typing import List, Optional
from enum import Enum

class SpiceLevel(str, Enum):
    NONE = "none"
    MILD = "mild"
    MEDIUM = "medium"
    HOT = "hot"

class MenuAddon(BaseModel):
    name : str
    price : float
    is_veg : bool = True
    is_contains_egg : bool = False

class MenuAddonGroup(BaseModel):
    name : str
    min : int = 0
    max : int = 0
    addons : List[MenuAddon] = []

class MenuItemVariant(BaseModel):
    name : str
    price : float
    discount_price : float = 0.0
    calories : int = 0
    preparation_time: int = 15
    in_stock: bool = True
    addon_groups: Optional[List[MenuAddonGroup]] = []

class AddMenuItemSchema(BaseModel):
    name : str
    description : str
    category : PydanticObjectId
    is_veg : bool = True
    is_contains_egg : bool = False
    spice_level : SpiceLevel = SpiceLevel.NONE
    images : Optional[List[str]] = []
    is_available : bool = True
    tax_rate : float = 0.0
    variants: List[MenuItemVariant] = []

class MenuFilterSchema(BaseModel):
    search: Optional[str] = None
    is_veg: Optional[bool] = None
    is_contains_egg: Optional[bool] = None
    in_stock: Optional[bool] = None
    selected_categories: Optional[List[PydanticObjectId]] = None
    spice_level: Optional[SpiceLevel] = None
    min_price: Optional[float] = 0.0
    max_price: Optional[float] = 2000.0