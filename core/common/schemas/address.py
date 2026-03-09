from pydantic import BaseModel
from ..models.auth import User
from beanie import PydanticObjectId

class AddressPayload(BaseModel):
    full_address: str
    landmark: str
    city: str
    state: str
    pincode: str
    location: list[float]
    is_default: bool = False