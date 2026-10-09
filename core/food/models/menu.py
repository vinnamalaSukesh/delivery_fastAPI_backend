from beanie import Document, Link
from pydantic import BaseModel, field_validator
from pymongo import IndexModel, ASCENDING
from typing import List, Optional
from enum import Enum
from ...common.models.auth import User
from ...common.models.soft_delete import SoftDeleteDocument
from .restaurant import Restaurant

class MenuCategories(Document):
    name : str
    class Settings:
        name = "menu_categories"
        indexes = [
            IndexModel([("name", ASCENDING)], unique=True)
        ]
class SpiceLevel(str, Enum):
    NONE = "none"
    MILD = "mild"
    MEDIUM = "medium"
    HOT = "hot"

class AvailableDays(str, Enum):
    MONDAY = "Monday"
    TUESDAY = "Tuesday"
    WEDNESDAY = "Wednesday"
    THURSDAY = "Thursday"
    FRIDAY = "Friday"
    SATURDAY = "Saturday"
    SUNDAY = "Sunday"
class AvailableTimes(BaseModel):
    start_time: str
    end_time: str
class GlobalMenu(SoftDeleteDocument):
    owner: Link[User]
    name : str
    description : Optional[str] = ""
    category: Link[MenuCategories]
    is_veg : bool = True
    is_contains_egg : bool = False
    spice_level : SpiceLevel = SpiceLevel.NONE
    tax_rate : float = 0.0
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
    addon_groups : Optional[List[MenuAddonGroup]] = []
class MenuItem(SoftDeleteDocument):
    restaurant: Link[Restaurant]
    global_menu: Optional[Link[GlobalMenu]] = None
    name : str
    description : str
    category : Link[MenuCategories]
    is_veg : bool = True
    is_contains_egg : bool = False
    available_days : Optional[List[AvailableDays]] = []
    available_times : Optional[List[AvailableTimes]] = []
    spice_level : SpiceLevel = SpiceLevel.NONE
    images : Optional[List[str]] = []
    variants : List[MenuItemVariant] = []
    min_price : float = 0.0
    max_price : float = 0.0
    has_any_variant_in_stock : bool = True
    is_available : bool = True
    tax_rate : float = 0.0
    rating : float = 0.0
    review_count : int = 0

    @field_validator("variants")
    @classmethod
    def variant_names_unique(cls, v):
        names = [x.name.strip().lower() for x in v]
        if len(names) != len(set(names)):
            raise ValueError("Variant names must be unique within a menu item")
        return v

    class Settings:
        name = "menu_items"
        indexes = [
            IndexModel([("restaurant", ASCENDING)]),
            IndexModel([("global_menu", ASCENDING)]),
            IndexModel([("category", ASCENDING)]),
            IndexModel([("name", "text")])
        ]
