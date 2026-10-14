from pydantic import BaseModel, field_validator
from ..models.auth import User
from ..models.store import LocationCoordinates
from beanie import PydanticObjectId

class AddressPayload(BaseModel):
    full_address: str
    landmark: str
    city: str
    state: str
    pincode: str
    location: LocationCoordinates
    is_default: bool = False

    @field_validator('location')
    @classmethod
    def location_must_be_marked(cls, v: LocationCoordinates) -> LocationCoordinates:
        # (0, 0) is what an unset pin looks like - never a real delivery spot.
        if v.lat == 0 and v.long == 0:
            raise ValueError('Mark the exact delivery location on the map')
        return v