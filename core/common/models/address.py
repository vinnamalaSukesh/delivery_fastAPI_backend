from beanie import Link
from ..models.auth import User
from .soft_delete import SoftDeleteDocument
from .store import LocationCoordinates

class Address(SoftDeleteDocument):
    full_address: str
    landmark: str
    city: str
    state: str
    pincode: str
    location: LocationCoordinates
    user: Link[User]
    is_default: bool = False

    class Settings:
        name = "addresses"