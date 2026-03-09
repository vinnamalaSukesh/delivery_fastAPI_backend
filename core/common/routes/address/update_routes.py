from ...models.address import Address
from ....services.jwt import getCurrentUserId
from ....services.http import *
from fastapi import APIRouter, Depends
from bson import DBRef
from beanie import PydanticObjectId
from ...schemas.address import AddressPayload
router = APIRouter()

@router.post('/')
async def create_address(address: AddressPayload, user = Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError('Unauthorized')
    address = Address(
        full_address = address.full_address,
        landmark = address.landmark,
        city = address.city,
        state = address.state,
        pincode = address.pincode,
        location = address.location,
        user = DBRef('users', PydanticObjectId(user['id'])),
        is_default = address.is_default
    )
    await address.insert()
    return address

@router.put('/{id}')
async def update_address(id: str, address: AddressPayload, user = Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError('Unauthorized')
    existing_address = await Address.get(PydanticObjectId(id))
    if not existing_address:
        return NotFoundError('Address not found')
    if existing_address.user.ref.id != PydanticObjectId(user['id']):
        return UnauthorizedError('You do not have permission to update this address')
    
    existing_address.full_address = address.full_address
    existing_address.landmark = address.landmark
    existing_address.city = address.city
    existing_address.state = address.state
    existing_address.pincode = address.pincode
    existing_address.location = address.location
    existing_address.is_default = address.is_default
    
    await existing_address.save()
    return existing_address