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
from ....common.models.auth import Region
from pydantic import BaseModel
from bson import DBRef
from ....services.celery_worker import send_welcome_email_task
router = APIRouter()

@router.post('/seller')
async def create_seller(seller: RegisterAdminPayload, user=Depends(getCurrentUserId)):
    if not user or Role.ADMIN not in user['roles']:
        return UnauthorizedError('Unauthorized Access')
    
    existing_user = await User.find_one(User.phone == seller.phone)
    if not existing_user:
        return NotFoundError("User not found")
    existing_user.name = seller.name
    existing_user.email = seller.email
    existing_user.roles.append(Role.SELLER)

    existing_user.hashed_password = bcrypt.hashpw(seller.password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    await existing_user.save()
    
    send_welcome_email_task.delay(existing_user.email, existing_user.name)
    return {"message": "Seller created successfully", "user_id": str(existing_user.id)}

@router.post('/restaurant/register')
async def create_restaurant(restaurant: RegisterRestaurantSchema, user=Depends(getCurrentUserId)):
    logger.debug(f'user = {user}')
    if not user or Role.ADMIN not in user['roles']:
        return UnauthorizedError('Unauthorized Access')
    seller = await User.get(PydanticObjectId(restaurant.user_id))
    
    if not seller:
        return NotFoundError("User not found")
    nxt_seq = await get_next_sequence_id("restaurant_counter")
    region = await Region.get(restaurant.region_id)

    new_bank_details = BankDetails(
        user = seller,
        account_holder_name = restaurant.account_holder_name,
        account_number = restaurant.account_number,
        bank_name = restaurant.bank_name,
        branch_name = restaurant.branch_name,
        ifsc_code = restaurant.ifsc_code,
        account_type = restaurant.account_type,
        upi_id = restaurant.upi_id,
        is_verified = restaurant.bank_verified if restaurant.bank_verified else False,
        verified_at = datetime.now(timezone.utc) if restaurant.bank_verified else None,
        verified_by= user['id'],
        created_at = datetime.now(timezone.utc),
        updated_at = datetime.now(timezone.utc)
    )
    await new_bank_details.insert()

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

    restaurant = Restaurant(
        store_code= f"REST-{nxt_seq:06d}",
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
        status= restaurant.status if hasattr(restaurant, 'status') else VerificationStatus.PENDING,
        region= region,
        owner= seller,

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

        cover_image = restaurant.cover_image,
        menu_images = restaurant.menu_images,
        kitchen_images = restaurant.kitchen_images,
        interior_images = restaurant.interior_images,
        food_images = restaurant.food_images,
        bank_details = new_bank_details,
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
    if not user or Role.SELLER not in user['roles']:
        return UnauthorizedError('Unauthorized Access')
    
    restaurant = await Restaurant.find_one(Restaurant.id == PydanticObjectId(restaurant_id), Restaurant.owner == DBRef('users', PydanticObjectId(user['id'])))
    if not restaurant:
        return NotFoundError("Restaurant not found")
    
    bank_details = await BankDetails.get(restaurant.bank_details.ref.id)
    if not bank_details:
        return NotFoundError("Bank Details not found")

    BANK_FIELDS = {'account_holder_name', 'account_number', 'bank_name', 'branch_name', 'ifsc_code', 'account_type', 'upi_id'}
    RESTAURANT_FIELDS = {'name', 'description', 'cuisine_types', 'search_tags', 'is_pure_veg', 'average_prep_time', 
                        'pricing_for_two', 'min_order_value', 'packaging_charges', 'location_coordinates', 'fssai_number', 
                        'fssai_certificate', 'gst_number', 'commission_rate', 'full_address', 'landmark', 'city', 'state', 'pincode', 
                        'google_maps_link', 'contact_no', 'opening_time', 'closing_time', 'operating_days', 'is_open', 'cover_image',
                        'menu_images', 'kitchen_images', 'interior_images', 'food_images', 'allow_table_booking', 'allow_take_away'
                        }
    incoming_updates = payload.model_dump(exclude_unset=True)
    if not incoming_updates:
        return {"message": "No changes detected"}

    save_bank = False
    save_restaurant = False
    for key in incoming_updates:
        if key in RESTAURANT_FIELDS:
            setattr(restaurant, key, incoming_updates[key])
            save_restaurant = True

    for key in incoming_updates:
        if key in BANK_FIELDS:
            setattr(bank_details, key, incoming_updates[key])
            save_bank = True
            bank_details.is_verified = False
            restaurant.status = VerificationStatus.PENDING
            save_restaurant = True
        
    if save_restaurant:
        restaurant.updated_at = datetime.utcnow()
        await restaurant.save()

    if save_bank:
        await bank_details.save()

    return {"message": "Restaurant details updated successfully", "restaurant_id": str(restaurant.id)}
    
@router.post('/restaurant/{restaurant_id}/toggle-open')
async def toggle_restaurant_open_status(restaurant_id: str, user=Depends(getCurrentUserId)):
    if not user or not any(role in user['roles'] for role in ['seller', 'store_manager']):
        return UnauthorizedError('Unauthorized Access')
    print(restaurant_id)
    restaurant = await Restaurant.find_one(Restaurant.id == PydanticObjectId(restaurant_id), Restaurant.owner == DBRef('users', PydanticObjectId(user['id'])))
    if not restaurant:
        return NotFoundError("Restaurant not found")
        
    restaurant.is_open = not restaurant.is_open
    await restaurant.save()
    return {"message": "Restaurant open status toggled successfully", "restaurant_id": str(restaurant.id), "is_open": restaurant.is_open}