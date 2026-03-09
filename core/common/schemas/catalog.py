from beanie import PydanticObjectId
from pydantic import BaseModel
from ...food.models.menu import SpiceLevel
from typing import Optional, List

class GlobalCatalog(BaseModel):
    name : str
    description : str
    category: PydanticObjectId
    is_veg : bool = True
    is_contains_egg : bool = False
    spice_level : SpiceLevel = SpiceLevel.NONE
    images : Optional[List[str]] = []
    tax_rate : float = 0.0