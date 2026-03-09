from beanie import PydanticObjectId
from pydantic import BaseModel
from typing import List, Optional
from enum import Enum
from ..models.menu import AvailableDays, AvailableTimes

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

class GlobalMenu(BaseModel):
    name : str
    description : Optional[str] = ""
    category: PydanticObjectId
    is_veg : bool = True
    is_contains_egg : bool = False
    spice_level : SpiceLevel = SpiceLevel.NONE
    images : Optional[List[str]] = []
    tax_rate : float = 0.0
class AddMenuItemSchema(BaseModel):
    global_menu: PydanticObjectId | GlobalMenu = None
    name : str
    description : str
    category : PydanticObjectId
    is_veg : bool = True
    is_contains_egg : bool = False
    spice_level : SpiceLevel = SpiceLevel.NONE
    available_days : Optional[List[AvailableDays]] = []
    available_times : Optional[List[AvailableTimes]] = []
    images : Optional[List[str]] = []
    is_available : bool = True
    tax_rate : float = 0.0
    variants: List[MenuItemVariant] = []
class updateMenuItemSchema(BaseModel):
    name : Optional[str] = None
    description : Optional[str] = None
    category : Optional[PydanticObjectId] = None
    is_veg : Optional[bool] = None
    available_days : Optional[List[AvailableDays]] = []
    available_times : Optional[List[AvailableTimes]] = []
    is_contains_egg : Optional[bool] = None
    spice_level : Optional[SpiceLevel] = None
    images : Optional[List[str]] = None
    available_days : Optional[List[AvailableDays]] = []
    available_times : Optional[List[AvailableTimes]] = []
    is_available : Optional[bool] = None
    tax_rate : Optional[float] = None
    variants: Optional[List[MenuItemVariant]] = None
class MenuFilterSchema(BaseModel):
    search: Optional[str] = None
    is_veg: Optional[bool] = None
    is_contains_egg: Optional[bool] = None
    in_stock: Optional[bool] = None
    selected_categories: Optional[List[PydanticObjectId]] = None
    spice_level: Optional[SpiceLevel] = None
    min_price: Optional[float] = None
    max_price: Optional[float] = None
class UpdateGlobalMenuItemSchema(BaseModel):
    name : str
    description : str
    category : PydanticObjectId
    is_veg : bool
    is_contains_egg : bool
    spice_level : SpiceLevel
    images : List[str] = []
    tax_rate : float