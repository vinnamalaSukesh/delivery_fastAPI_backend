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
    existing_address = await Address.get_active(PydanticObjectId(id))
    if not existing_address:
        return NotFoundError('Address not found')
    if existing_address.user.ref.id != PydanticObjectId(user['id']):
        return UnauthorizedError('You do not have permission to update this address')

    # Orders point at addresses by id, so editing one in place would rewrite where past
    # (and in-flight) orders were delivered. Save the edit as a new address instead and
    # retire the old one - callers get the new address (with a new id) back.
    updated_address = Address(
        full_address = address.full_address,
        landmark = address.landmark,
        city = address.city,
        state = address.state,
        pincode = address.pincode,
        location = address.location,
        user = existing_address.user,
        is_default = address.is_default,
    )
    await updated_address.insert()
    await existing_address.soft_delete(by=PydanticObjectId(user['id']))
    return updated_address

@router.delete('/{id}')
async def delete_address(id: str, user = Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError('Unauthorized')
    existing_address = await Address.get_active(PydanticObjectId(id))
    if not existing_address:
        return NotFoundError('Address not found')
    if existing_address.user.ref.id != PydanticObjectId(user['id']):
        return UnauthorizedError('You do not have permission to delete this address')

    # Soft delete: orders placed to this address keep referencing it.
    await existing_address.soft_delete(by=PydanticObjectId(user['id']))
    return {"message": "Address deleted successfully", "address_id": id}