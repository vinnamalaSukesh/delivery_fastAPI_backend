from beanie import Link
from ..models.auth import User
from .soft_delete import SoftDeleteDocument

class Address(SoftDeleteDocument):
    full_address: str
    landmark: str
    city: str
    state: str
    pincode: str
    location: list[float]
    user: Link[User]
    is_default: bool = False

    class Settings:
        name = "addresses"