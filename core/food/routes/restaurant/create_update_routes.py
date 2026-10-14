from xml.parsers.expat import model
from typing import Optional
from beanie.operators import In
from ...models.restaurant import Restaurant, Tables, CommissionHistory, RestaurantChangeRequest, ChangeRequestStatus
from ....common.models.store import VerificationStatus, LocationCoordinates
from ....common.models.staff import StoreType
from ....services.staff import get_staff_store_ids
from ....common.models.bank import BankDetails
from fastapi import APIRouter, Depends, Body
from ....common.models.auth import User, Role
from ....services.http import *
from ...schemas.restaurant import RegisterRestaurantSchema, UpdateRestaurantSchema, UpdateCommissionSchema
from beanie import PydanticObjectId
import bcrypt
from ....services.counter import get_next_sequence_id
from ....services.audit import log_admin_action
from ....services.auth_dependencies import require_role
from datetime import datetime, timezone
from logging import getLogger
logger = getLogger(__name__)
from ....common.schemas.auth import RegisterAdminPayload
from pydantic import BaseModel
from bson import DBRef
from ....services.celery_worker import send_welcome_email_task
from ....common.models.globals import Config
from ....config import settings
import h3
router = APIRouter()

@router.post('/seller')
async def create_seller(staff: RegisterAdminPayload, user=Depends(require_role(Role.ADMIN))):
    existing_user = await User.find_one(User.phone == staff.phone)
    if not existing_user:
        return NotFoundError("User not found")
    existing_user.name = staff.name
    existing_user.email = staff.email
    existing_user.roles.append(staff.role)

    existing_user.hashed_password = bcrypt.hashpw(staff.password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    await existing_user.save()
    
    send_welcome_email_task.delay(existing_user.email, existing_user.name)
    await log_admin_action(
        user, action="seller.create", entity_type="user", entity_id=existing_user.id,
        description=f"Created seller account for '{existing_user.name}'"
    )
    return {"message": "Seller created successfully", "user_id": str(existing_user.id)}

@router.post('/restaurant/register')
async def create_restaurant(restaurant: RegisterRestaurantSchema, user=Depends(require_role(Role.ADMIN))):
    owner = None
    if restaurant.business_type == 'proprietary_outlet':
        owner = await User.find(User.email == settings.super_admin_email).first_or_none()
    else:
        owner = await User.get(PydanticObjectId(restaurant.user_id))
    if not owner:
        return NotFoundError("User not found")

    nxt_seq = await get_next_sequence_id("restaurant_counter")

    tables_for_booking = []
    if restaurant.allow_table_booking and restaurant.tables_for_booking:
        for table in restaurant.tables_for_booking:
            new_table = Tables(
                capacity = table.capacity,
                images = table.images,
                tag = table.tag,
                description = table.description,
                booking_charges = table.booking_charges
            )
            tables_for_booking.append(new_table)

    h3_index = h3.latlng_to_cell(restaurant.location_coordinates.lat, restaurant.location_coordinates.long, 9)
    restaurant = Restaurant(
        store_code= f"REST-{nxt_seq:06d}",
        business_type= restaurant.business_type,
        full_address= restaurant.full_address,
        landmark= restaurant.landmark,
        city= restaurant.city,
        state= restaurant.state,
        pincode= restaurant.pincode,
        google_maps_link= restaurant.google_maps_link,
        contact_no= restaurant.contact_no,
        opening_time= restaurant.opening_time,
        closing_time= restaurant.closing_time,
        operating_days= restaurant.operating_days,
        is_open= restaurant.is_open if hasattr(restaurant, 'is_open') else False,
        status= VerificationStatus.APPROVED if restaurant.verified else VerificationStatus.PENDING,
        owner= owner,
        h3_index = h3_index,

        name = restaurant.name,
        description = restaurant.description,
        cuisine_types = restaurant.cuisine_types,
        search_tags = restaurant.search_tags,
        is_pure_veg = restaurant.is_pure_veg,
        average_prep_time = restaurant.average_prep_time,
        pricing_for_two = restaurant.pricing_for_two,
        min_order_value = restaurant.min_order_value,
        packaging_charges = restaurant.packaging_charges,
        location_coordinates = restaurant.location_coordinates,
        fssai_number = restaurant.fssai_number,
        fssai_certificate = restaurant.fssai_certificate,
        gst_number = restaurant.gst_number,
        commission_rate = restaurant.commission_rate,
        franchise_fee = restaurant.franchise_fee,

        cover_image = restaurant.cover_image,
        menu_images = restaurant.menu_images,
        kitchen_images = restaurant.kitchen_images,
        interior_images = restaurant.interior_images,
        food_images = restaurant.food_images,
        bank_details = None,
        rating = 0.0,
        review_count = 0,
        allow_table_booking = restaurant.allow_table_booking,
        allow_take_away= restaurant.allow_take_away,
        tables_for_booking = tables_for_booking,
        verification_history = [],
        created_at = datetime.now(timezone.utc),
        updated_at = datetime.now(timezone.utc)
    )
    await restaurant.insert()
    await log_admin_action(
        user, action="restaurant.create", entity_type="restaurant", entity_id=restaurant.id,
        description=f"Registered restaurant '{restaurant.name}' ({restaurant.store_code})"
    )
    return {"message": "Restaurant created successfully", "restaurant_id": str(restaurant.id)}
    
class RestaurantStatusUpdate(BaseModel):
    status: str
@router.put('/{restaurant_id}/status')
async def update_restaurant_status(restaurant_id: str, payload: RestaurantStatusUpdate = Body(...), user=Depends(require_role(Role.ADMIN))):
    restaurant = await Restaurant.get(PydanticObjectId(restaurant_id))
    if not restaurant:
        return NotFoundError("Restaurant not found")

    previous_status = restaurant.status
    restaurant.status = payload.status
    restaurant.updated_at = datetime.now(timezone.utc)
    await restaurant.save()
    await log_admin_action(
        user, action="restaurant.status.update", entity_type="restaurant", entity_id=restaurant.id,
        description=f"Changed restaurant '{restaurant.name}' status from {previous_status} to {payload.status}"
    )
    return {"message": "Store status updated successfully", "store_id": restaurant_id}

# What a seller may change on their own restaurant, by risk:
#  - SELLER_FREE_FIELDS: saved immediately.
#  - SELLER_APPROVAL_FIELDS: queued as a RestaurantChangeRequest; the live value stays
#    until an admin approves (these affect payouts, compliance and where partners go).
#  - anything else (status, rating, review_count, commission_rate, franchise_fee,
#    business_type, region_id, verification fields...) is admin-only and ignored here.
SELLER_FREE_FIELDS = {
    'description', 'cuisine_types', 'search_tags', 'is_pure_veg', 'contact_no',
    'opening_time', 'closing_time', 'operating_days', 'average_prep_time', 'pricing_for_two',
    'min_order_value', 'packaging_charges', 'is_open', 'cover_image', 'menu_images',
    'kitchen_images', 'interior_images', 'food_images', 'allow_table_booking', 'allow_take_away',
}
SELLER_APPROVAL_FIELDS = {
    'name', 'full_address', 'landmark', 'city', 'state', 'pincode', 'google_maps_link',
    'location_coordinates', 'gst_number', 'fssai_number', 'fssai_certificate',
}

def _forbidden():
    return api_error(403, "You do not have permission to manage this restaurant")

def _is_restaurant_owner(restaurant: Restaurant, user: dict) -> bool:
    return restaurant.owner.ref.id == PydanticObjectId(user['id'])

def _plain(value):
    return value.model_dump() if hasattr(value, 'model_dump') else value

@router.put('/restaurant/{restaurant_id}')
async def update_restaurant_details(restaurant_id: str, payload: UpdateRestaurantSchema, user=Depends(require_role(Role.SELLER))):
    restaurant = await Restaurant.find_one(Restaurant.id == PydanticObjectId(restaurant_id))
    if not restaurant:
        return NotFoundError("Restaurant not found")
    if not _is_restaurant_owner(restaurant, user):
        return _forbidden()

    incoming_updates = payload.model_dump(exclude_unset=True)
    if not incoming_updates:
        return {"message": "No changes detected"}

    now = datetime.now(timezone.utc)
    saved_fields, pending_fields, ignored_fields = [], {}, []
    for key, value in incoming_updates.items():
        if key in SELLER_FREE_FIELDS:
            setattr(restaurant, key, value)
            saved_fields.append(key)
        elif key in SELLER_APPROVAL_FIELDS:
            # Resending the value already live isn't a change.
            if value != _plain(getattr(restaurant, key)):
                pending_fields[key] = value
        else:
            ignored_fields.append(key)

    if saved_fields:
        restaurant.updated_at = now
        await restaurant.save()

    if pending_fields:
        request = await RestaurantChangeRequest.find_one(
            RestaurantChangeRequest.restaurant_id == restaurant.id,
            RestaurantChangeRequest.status == ChangeRequestStatus.PENDING,
        )
        if request:
            request.changes = {**request.changes, **pending_fields}
            request.requested_by = PydanticObjectId(user['id'])
            request.updated_at = now
            await request.save()
        else:
            await RestaurantChangeRequest(
                restaurant_id=restaurant.id,
                requested_by=PydanticObjectId(user['id']),
                changes=pending_fields,
                created_at=now,
                updated_at=now,
            ).insert()

    return {
        "message": "Restaurant details updated successfully" if not pending_fields
                   else "Saved. Some changes need admin approval before they go live",
        "restaurant_id": str(restaurant.id),
        "saved_fields": saved_fields,
        "pending_approval_fields": list(pending_fields.keys()),
        "ignored_fields": ignored_fields,
    }

@router.get('/restaurant/{restaurant_id}/change-request')
async def get_pending_change_request(restaurant_id: str, user=Depends(require_role(Role.SELLER))):
    restaurant = await Restaurant.get(PydanticObjectId(restaurant_id))
    if not restaurant:
        return NotFoundError("Restaurant not found")
    if not _is_restaurant_owner(restaurant, user):
        return _forbidden()
    request = await RestaurantChangeRequest.find_one(
        RestaurantChangeRequest.restaurant_id == restaurant.id,
        RestaurantChangeRequest.status == ChangeRequestStatus.PENDING,
    )
    return {"change_request": request.model_dump(mode='json') if request else None}

@router.get('/change-requests')
async def list_change_requests(status: ChangeRequestStatus = ChangeRequestStatus.PENDING, user=Depends(require_role(Role.ADMIN, Role.SUPER_ADMIN))):
    requests = await RestaurantChangeRequest.find(RestaurantChangeRequest.status == status).sort("-created_at").to_list()
    restaurants = {r.id: r for r in await Restaurant.find(In(Restaurant.id, [c.restaurant_id for c in requests])).to_list()}
    result = []
    for c in requests:
        restaurant = restaurants.get(c.restaurant_id)
        item = c.model_dump(mode='json')
        item['restaurant_name'] = restaurant.name if restaurant else None
        # Current values beside the requested ones, so the reviewer sees a diff.
        item['current'] = {k: _plain(getattr(restaurant, k, None)) for k in c.changes} if restaurant else {}
        result.append(item)
    return result

class ChangeRequestReview(BaseModel):
    remarks: Optional[str] = None

async def _review_change_request(request_id: str, user: dict, approve: bool, remarks: Optional[str]):
    request = await RestaurantChangeRequest.get(PydanticObjectId(request_id))
    if not request:
        return NotFoundError("Change request not found")
    if request.status != ChangeRequestStatus.PENDING:
        return ConflictError("This change request has already been reviewed")
    restaurant = await Restaurant.get(request.restaurant_id)
    if not restaurant:
        return NotFoundError("Restaurant not found")

    now = datetime.now(timezone.utc)
    if approve:
        for key, value in request.changes.items():
            if key not in SELLER_APPROVAL_FIELDS:
                continue  # defence in depth: only ever apply fields in the approval tier
            setattr(restaurant, key, LocationCoordinates(**value) if key == 'location_coordinates' else value)
        if 'location_coordinates' in request.changes:
            restaurant.h3_index = h3.latlng_to_cell(restaurant.location_coordinates.lat, restaurant.location_coordinates.long, 9)
        restaurant.updated_at = now
        await restaurant.save()

    request.status = ChangeRequestStatus.APPROVED if approve else ChangeRequestStatus.REJECTED
    request.reviewed_by = PydanticObjectId(user['id'])
    request.reviewed_at = now
    request.remarks = remarks
    request.updated_at = now
    await request.save()
    await log_admin_action(
        user, action=f"restaurant.change_request.{'approve' if approve else 'reject'}", entity_type="restaurant",
        entity_id=restaurant.id,
        description=f"{'Approved' if approve else 'Rejected'} changes to {', '.join(request.changes.keys())} for '{restaurant.name}'"
    )
    return {"message": f"Change request {'approved' if approve else 'rejected'}", "request_id": str(request.id)}

@router.put('/change-requests/{request_id}/approve')
async def approve_change_request(request_id: str, payload: ChangeRequestReview = Body(default=ChangeRequestReview()), user=Depends(require_role(Role.ADMIN, Role.SUPER_ADMIN))):
    return await _review_change_request(request_id, user, True, payload.remarks)

@router.put('/change-requests/{request_id}/reject')
async def reject_change_request(request_id: str, payload: ChangeRequestReview = Body(default=ChangeRequestReview()), user=Depends(require_role(Role.ADMIN, Role.SUPER_ADMIN))):
    return await _review_change_request(request_id, user, False, payload.remarks)

@router.put('/restaurant/{restaurant_id}/commission')
async def update_restaurant_commission(restaurant_id: str, payload: UpdateCommissionSchema = Body(...), user=Depends(require_role(Role.ADMIN))):
    restaurant = await Restaurant.get(PydanticObjectId(restaurant_id))
    if not restaurant:
        return NotFoundError("Restaurant not found")

    previous_rate = restaurant.commission_rate
    now = datetime.now(timezone.utc)
    restaurant.commission_history.append(CommissionHistory(
        commission=payload.commission_rate,
        updated_by=PydanticObjectId(user['id']),
        updated_at=now
    ))
    restaurant.commission_rate = payload.commission_rate
    restaurant.updated_at = now
    await restaurant.save()
    await log_admin_action(
        user, action="restaurant.commission.update", entity_type="restaurant", entity_id=restaurant.id,
        description=f"Changed commission rate for '{restaurant.name}' from {previous_rate}% to {payload.commission_rate}%"
    )
    return {
        "message": "Commission rate updated successfully",
        "restaurant_id": str(restaurant.id),
        "commission_rate": restaurant.commission_rate
    }

@router.post('/restaurant/{restaurant_id}/toggle-open')
async def toggle_restaurant_open_status(restaurant_id: str, user=Depends(require_role(Role.SELLER, Role.STORE_MANAGER))):
    restaurant = await Restaurant.find_one(Restaurant.id == PydanticObjectId(restaurant_id))
    if not restaurant:
        return NotFoundError("Restaurant not found")

    # Sellers must own it; store managers must be assigned to it.
    allowed = Role.SELLER in user['roles'] and _is_restaurant_owner(restaurant, user)
    if not allowed and Role.STORE_MANAGER in user['roles']:
        allowed = restaurant.id in await get_staff_store_ids(user['id'], Role.STORE_MANAGER, StoreType.RESTAURANT)
    if not allowed:
        return _forbidden()

    restaurant.is_open = not restaurant.is_open
    await restaurant.save()
    return {"message": "Restaurant open status toggled successfully", "restaurant_id": str(restaurant.id), "is_open": restaurant.is_open}

