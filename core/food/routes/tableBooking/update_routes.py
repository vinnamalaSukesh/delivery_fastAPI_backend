from fastapi import APIRouter, Depends
from ....common.models.order import TableReservation, OrderStatus
from ....services.jwt import getCurrentUserId
from ....services.http import *
from bson import DBRef
from beanie import PydanticObjectId
from ...schemas.tableBooking import TableReservationSchema
router = APIRouter(prefix="/table-booking", tags=["table-booking"])

@router.post('/create')
async def create_table_reservation(reservation: TableReservationSchema, user: str = Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError('Unauthorized access')
    
    reservation = TableReservation(
        restaurant=DBRef('restaurants', PydanticObjectId(reservation.restaurant)),
        user=DBRef('users', PydanticObjectId(user['id'])),
        reservation_time=reservation.reservation_time,
        number_of_people=reservation.number_of_people,
        special_requests=reservation.special_requests,
        status=OrderStatus.PENDING,
        booking_charges=reservation.booking_charges,
        transaction_id=reservation.transaction_id
    )
    await reservation.insert()
    return {'success': True, 'message': 'Table reservation created successfully', 'data': reservation}

@router.put('/{order_id}/update-status')
async def update_table_reservation_status(order_id: str, status: OrderStatus, user: str = Depends(getCurrentUserId)):
    if not user or not any(role in user['roles'] for role in ['seller', 'store_manager']):
        return UnauthorizedError('Unauthorized access')
    
    reservation = await TableReservation.get(PydanticObjectId(order_id))
    if not reservation:
        return NotFoundError('Table reservation not found')
    
    reservation.status = status
    await reservation.save()
    return {'success': True, 'message': 'Table reservation status updated successfully', 'data': reservation}