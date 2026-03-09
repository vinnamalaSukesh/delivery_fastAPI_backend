from ...models.address import Address
from ....services.jwt import getCurrentUserId
from ....services.http import UnauthorizedError
from fastapi import APIRouter, Depends
from bson import DBRef
from beanie import PydanticObjectId

router = APIRouter()
@router.get("/")
async def get_addresses(user = Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError('Unauthorized')
    
    addresses = await Address.find(Address.user == DBRef('users', PydanticObjectId(user['id']))).to_list(length=None)
    return addresses
