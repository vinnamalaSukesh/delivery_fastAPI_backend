from beanie import Document, Link
from ..models.auth import User

class Address(Document):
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