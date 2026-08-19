from fastapi import APIRouter, Depends, Body
from ....common.models.order import TableReservation, OrderStatus
from ....common.models.auth import Role
from ....common.models.staff import StoreType
from ...models.restaurant import Restaurant
from ....services.jwt import getCurrentUserId
from ....services.staff import is_store_staff
from ....services.audit import log_admin_action
from ....services.auth_dependencies import require_role
from ....services.http import *
from bson import DBRef
from beanie import PydanticObjectId
from ...schemas.tableBooking import TableReservationSchema, TableReservationStatusUpdate
router = APIRouter(prefix="/table-booking", tags=["table-booking"])

# Status changes a restaurant can make on a reservation directly.
TABLE_RESERVATION_TRANSITIONS = {
    OrderStatus.PENDING: {OrderStatus.ACCEPTED, OrderStatus.REJECTED},
    OrderStatus.ACCEPTED: {OrderStatus.CANCELLED},
}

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
async def update_table_reservation_status(
    order_id: str,
    payload: TableReservationStatusUpdate = Body(...),
    user: str = Depends(require_role(Role.SELLER, Role.STORE_MANAGER, Role.STAFF, Role.ADMIN)),
):
    reservation = await TableReservation.get(PydanticObjectId(order_id))
    if not reservation:
        return NotFoundError('Table reservation not found')

    restaurant = await Restaurant.get(reservation.restaurant.ref.id)
    if not restaurant:
        return NotFoundError('Restaurant not found for this reservation')

    is_authorized = Role.ADMIN in user['roles'] or restaurant.owner.ref.id == user['id'] or await is_store_staff(
        user['id'], restaurant.id, StoreType.RESTAURANT, roles=[Role.STORE_MANAGER, Role.STAFF]
    )
    if not is_authorized:
        return UnauthorizedError('You are not authorized to update reservations for this restaurant.')

    current_status = reservation.status
    new_status = payload.status
    if new_status not in TABLE_RESERVATION_TRANSITIONS.get(current_status, set()):
        return ValidationMismatchError(
            f'Cannot move reservation from "{current_status.value}" to "{new_status.value}".',
            'STATUS_TRANSITION_INVALID',
            {
                'current_status': current_status.value,
                'allowed_next': [s.value for s in TABLE_RESERVATION_TRANSITIONS.get(current_status, set())],
            },
        )

    reservation.status = new_status
    await reservation.save()

    if Role.ADMIN in user['roles']:
        await log_admin_action(
            user, action="table_reservation.status.override", entity_type="table_reservation", entity_id=reservation.id,
            description=f"Overrode reservation status from {current_status} to {new_status}"
        )

    return {'success': True, 'message': 'Table reservation status updated successfully', 'data': reservation}