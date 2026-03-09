from fastapi import APIRouter, Depends
from ....common.models.order import TableReservation
from ....services.jwt import getCurrentUserId
from ....services.http import *
from bson import DBRef
from beanie import PydanticObjectId
router = APIRouter(prefix="/table-booking", tags=["table-booking"])

@router.get("/{restaurant_id}")
async def get_table_reservations(restaurant_id: str, user: int = Depends(getCurrentUserId)):
    if not user or not any(role in user['roles'] for role in ['seller', 'store_manager']):
        return UnauthorizedError('Unauthorized access')
    reservations = await TableReservation.find(TableReservation.restaurant == DBRef('restaurants', PydanticObjectId(restaurant_id))).to_list()
    return reservations