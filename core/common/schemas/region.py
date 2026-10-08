from pydantic import BaseModel
from typing import List

class AddUpdateRegion(BaseModel):
    name: str
    code: str
    description: str = ""
    admins: List[str]
    is_active: bool
    h3_indices: List[str]
    resolution: int = 7
class AddAdmin(BaseModel):
    name: str
    email: str
    phone: str
    password: str
    