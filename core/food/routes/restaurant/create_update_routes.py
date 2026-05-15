from xml.parsers.expat import model
from ...models.restaurant import Restaurant, Tables
from ....common.models.store import VerificationStatus
from ....common.models.bank import BankDetails
from fastapi import APIRouter, Depends, Body
from ....common.models.auth import User, Role
from ....services.jwt import getCurrentUserId
from ....services.http import *
from ...schemas.restaurant import RegisterRestaurantSchema, UpdateRestaurantSchema
from beanie import PydanticObjectId
import bcrypt
from ....services.counter import get_next_sequence_id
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
async def create_seller(staff: RegisterAdminPayload, user=Depends(getCurrentUserId)):
    if not user or Role.ADMIN not in user['roles']:
        return UnauthorizedError('Unauthorized Access')
    
    existing_user = await User.find_one(User.phone == staff.phone)
    if not existing_user:
        return NotFoundError("User not found")
    existing_user.name = staff.name
    existing_user.email = staff.email
    existing_user.roles.append(staff.role)

    existing_user.hashed_password = bcrypt.hashpw(staff.password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    await existing_user.save()
    
    send_welcome_email_task.delay(existing_user.email, existing_user.name)
    return {"message": "Seller created successfully", "user_id": str(existing_user.id)}

@router.post('/restaurant/register')
async def create_restaurant(restaurant: RegisterRestaurantSchema, user=Depends(getCurrentUserId)):
    if not user or Role.ADMIN not in user['roles']:
        return UnauthorizedError('Unauthorized Access')
    
    owner = None
    if restaurant.business_type == 'proprietary_outlet':
        owner = await User.find(User.email == settings.super_admin_email).first_or_none()
    else:
        owner = await User.get(PydanticObjectId(restaurant.user_id))
    if not owner:
        return NotFoundError("User not found")
    
    store_manager = None
    if restaurant.store_manager_id:
        store_manager = await User.get(PydanticObjectId(restaurant.store_manager_id))
        if not store_manager:
            return NotFoundError("Store manager not found")
    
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

    h3_index = h3.latlng_to_cell(restaurant.location_coordinates[0], restaurant.location_coordinates[1], 9)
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
        store_manager = store_manager,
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
    return {"message": "Restaurant created successfully", "restaurant_id": str(restaurant.id)}
    
class RestaurantStatusUpdate(BaseModel):
    status: str
@router.put('/{restaurant_id}/status')
async def update_restaurant_status(restaurant_id: str, payload: RestaurantStatusUpdate = Body(...), user=Depends(getCurrentUserId)):
    if not user or Role.ADMIN not in user['roles']:
        return UnauthorizedError('Unauthorized Access')
    restaurant = await Restaurant.get(PydanticObjectId(restaurant_id))
    if not restaurant:
        return NotFoundError("Restaurant not found")

    restaurant.status = payload.status
    restaurant.updated_at = datetime.now(timezone.utc)
    await restaurant.save()
    return {"message": "Store status updated successfully", "store_id": restaurant_id}

@router.put('/restaurant/{restaurant_id}')
async def update_restaurant_details(restaurant_id: str, payload: UpdateRestaurantSchema, user=Depends(getCurrentUserId)):
    if not user or Role.STORE_MANAGER not in user['roles']:
        return UnauthorizedError('Unauthorized Access')
    print(f'Updating restaurant {restaurant_id} with data: {payload}')
    restaurant = await Restaurant.find_one(Restaurant.id == PydanticObjectId(restaurant_id))
    if not restaurant:#, Restaurant.store_manager == DBRef('users', PydanticObjectId(user['id'])
        return NotFoundError("Restaurant not found")

    RESTAURANT_FIELDS = {'store_manager_id', 'name', 'description', 'business_type', 'cuisine_types', 'search_tags', 'is_pure_veg', 'average_prep_time', 
                        'pricing_for_two', 'min_order_value', 'packaging_charges', 'location_coordinates', 'fssai_number', 
                        'fssai_certificate', 'gst_number', 'commission_rate', 'franchise_fee', 'full_address', 'landmark', 'city', 'state', 'pincode', 
                        'google_maps_link', 'contact_no', 'opening_time', 'closing_time', 'operating_days', 'is_open', 'cover_image',
                        'menu_images', 'kitchen_images', 'interior_images', 'food_images', 'allow_table_booking', 'allow_take_away',
                        'status', 'rating', 'review_count'
                        }
    incoming_updates = payload.model_dump(exclude_unset=True)
    if not incoming_updates:
        return {"message": "No changes detected"}
    save_restaurant = False

    # Handle store manager update
    if 'store_manager_id' in incoming_updates:
        if incoming_updates['store_manager_id']:
            store_manager = await User.get(PydanticObjectId(incoming_updates['store_manager_id']))
            if not store_manager:
                return NotFoundError("Store manager not found")
            restaurant.store_manager = store_manager
        else:
            restaurant.store_manager = None
        save_restaurant = True
    for key in incoming_updates:
        if key in RESTAURANT_FIELDS:
            setattr(restaurant, key, incoming_updates[key])
            save_restaurant = True
        
    if save_restaurant:
        restaurant.updated_at = datetime.utcnow()
        await restaurant.save()

    return {"message": "Restaurant details updated successfully", "restaurant_id": str(restaurant.id)}
    
@router.post('/restaurant/{restaurant_id}/toggle-open')
async def toggle_restaurant_open_status(restaurant_id: str, user=Depends(getCurrentUserId)):
    if not user or not any(role in user['roles'] for role in ['seller', 'store_manager']):
        return UnauthorizedError('Unauthorized Access')
    
    restaurant = await Restaurant.find_one(Restaurant.id == PydanticObjectId(restaurant_id))
    if not restaurant:
        return NotFoundError("Restaurant not found")
        
    restaurant.is_open = not restaurant.is_open
    await restaurant.save()
    return {"message": "Restaurant open status toggled successfully", "restaurant_id": str(restaurant.id), "is_open": restaurant.is_open}