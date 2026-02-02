from pydantic import BaseModel
from typing import List

class AddUpdateRegion(BaseModel):
    name: str
    code: str
    pincodes: List[str]
    admins: List[str]
    is_active: bool

class AddAdmin(BaseModel):
    name: str
    email: str
    phone: str
    password: str
    