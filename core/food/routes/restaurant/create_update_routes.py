from xml.parsers.expat import model
from ...models.restaurant import Restaurant, RestaurantLegalInfo, Tables, RestaurantFilters, RestaurantUserLinks
from ....common.models.store import Store, VerificationStatus
from ....common.models.bank import BankDetails
from fastapi import APIRouter, Depends, Body
from ....common.models.auth import User, Role
from ....services.jwt import getCurrentUserId
from ....services.http import *
from ...schemas.restaurant import RegisterRestaurantSchema, UpdateRestaurantSchema
from beanie import PydanticObjectId
import bcrypt
from ....services.counter import get_next_sequence_id
from datetime import datetime
from logging import getLogger
logger = getLogger(__name__)
from ....common.schemas.auth import RegisterAdminPayload
from ....common.models.auth import Region
from pydantic import BaseModel
from bson import DBRef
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
    existing_user.hashed_password = bcrypt.hashpw(seller.password.encode('utf-8'), bcrypt.gensalt())
    await existing_user.save()
    return {"message": "Seller created successfully", "user_id": str(existing_user.id)}

@router.post('/register')
async def create_restaurant(restaurant: RegisterRestaurantSchema, user=Depends(getCurrentUserId)):
    logger.debug(f'user = {user}')
    if not user or Role.ADMIN not in user['roles']:
        return UnauthorizedError('Unauthorized Access')
    seller = await User.get(PydanticObjectId(restaurant.user_id))
    
    if not seller:
        return NotFoundError("User not found")
    nxt_seq = await get_next_sequence_id("restaurant_counter")
    region = await Region.get(restaurant.region_id)

    new_store = Store(
        store_code = f"REST-{nxt_seq:06d}",
        type = "restaurant",
        full_address = restaurant.full_address,
        landmark = restaurant.landmark,
        city = restaurant.city,
        state = restaurant.state,
        pincode = restaurant.pincode,
        google_maps_link = restaurant.google_maps_link,
        location_coordinates = restaurant.location_coordinates,
        contact_no = restaurant.contact_no,
        opening_time = restaurant.opening_time,
        closing_time = restaurant.closing_time,
        operating_days = restaurant.operating_days,
        is_open = False,
        status = VerificationStatus.APPROVED if restaurant.verified else VerificationStatus.PENDING,
        region = region
    )
    await new_store.insert()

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
        verified_at = datetime.utcnow(),
        verified_by= user['id'],
        created_at = datetime.utcnow(),
        updated_at = datetime.utcnow()
    )
    await new_bank_details.insert()

    legalInfo = RestaurantLegalInfo(
        fssai_number = restaurant.fssai_number,
        fssai_certificate = restaurant.fssai_certificate,
        gst_number = restaurant.gst_number,
        commission_rate = restaurant.commission_rate
    )
    await legalInfo.insert()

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

    new_restaurant = Restaurant(
        name = restaurant.name,
        description = restaurant.description,
        cuisine_types = restaurant.cuisine_types,
        search_tags = restaurant.search_tags,
        is_pure_veg = restaurant.is_pure_veg,
        store = new_store,
        average_prep_time = restaurant.average_prep_time,
        pricing_for_two = restaurant.pricing_for_two,
        min_order_value = restaurant.min_order_value,
        packaging_charges = restaurant.packaging_charges,
        legal_info = legalInfo,
        cover_image = restaurant.cover_image,
        menu_images = restaurant.menu_images,
        kitchen_images = restaurant.kitchen_images,
        interior_images = restaurant.interior_images,
        food_images = restaurant.food_images,
        bank_details = new_bank_details,
        status = VerificationStatus.APPROVED if restaurant.is_verified else VerificationStatus.PENDING,
        rating = 0.0,
        review_count = 0,
        allow_table_booking = restaurant.allow_table_booking,
        tables_for_booking = tables_for_booking,
        verification_history = [],
        created_at = datetime.utcnow(),
        updated_at = datetime.utcnow()
    )
    await new_restaurant.insert()
    
    filters = RestaurantFilters(
        name= restaurant.name,
        search_tags= restaurant.search_tags,
        cuisine_types= restaurant.cuisine_types,
        is_pure_veg= restaurant.is_pure_veg,
        allow_table_booking= restaurant.allow_table_booking,
        allow_take_away= restaurant.allow_take_away,
        region= region,
        restaurant= new_restaurant,
        status= new_store.status,
        store= new_store,
        location_coordinates= restaurant.location_coordinates
    )
    await filters.insert()

    user_link = RestaurantUserLinks(
        store= new_store,
        user= seller,
        role= Role.SELLER
    )
    await user_link.insert()
    return {"message": "Restaurant created successfully", "restaurant_id": str(new_restaurant.id)}

class RestaurantStatusUpdate(BaseModel):
    status: str
@router.put('/{store_id}/status')
async def update_restaurant_status(store_id: str, payload: RestaurantStatusUpdate = Body(...), user=Depends(getCurrentUserId)):
    if not user or Role.ADMIN not in user['roles']:
        return UnauthorizedError('Unauthorized Access')
    
    store = await Store.get(PydanticObjectId(store_id))
    if not store:
        return NotFoundError("Store not found")
    store.status = payload.status
    await store.save()
    await RestaurantFilters.find_one(RestaurantFilters.store == DBRef('Store', PydanticObjectId(store.id))).update({"$set": {"status": payload.status}})

    return {"message": "Store status updated successfully", "store_id": str(store.id)}

@router.put('/{store_id}')
async def update_restaurant_details(store_id: str, payload: UpdateRestaurantSchema, user=Depends(getCurrentUserId)):
    if not user or Role.SELLER not in user['roles']:
        return UnauthorizedError('Unauthorized Access')
    
    store_link = await RestaurantUserLinks.find_one(
        RestaurantUserLinks.store == DBRef('Store', PydanticObjectId(store_id)),
        RestaurantUserLinks.user == DBRef('users', PydanticObjectId(user['id'])),
        RestaurantUserLinks.role == Role.SELLER
    )
    if not store_link:
        return UnauthorizedError('Unauthorized Access to this store')
    
    store = await Store.get(PydanticObjectId(store_id))
    if not store:
        return NotFoundError("Store not found")
        
    restaurant = await Restaurant.find_one(Restaurant.store == DBRef('Store', PydanticObjectId(store_id)))
    if not restaurant:
        return NotFoundError("Restaurant not found")
        
    restaurant_legal_info = await RestaurantLegalInfo.get(restaurant.legal_info.ref.id)
    if not restaurant_legal_info:
        return NotFoundError("Restaurant Legal Info not found")
    
    bank_details = await BankDetails.get(restaurant.bank_details.ref.id)
    if not bank_details:
        return NotFoundError("Bank Details not found")
    
    restaurant_filters = await RestaurantFilters.find_one(RestaurantFilters.store == DBRef('Store', PydanticObjectId(store_id)))
    
    STORE_FIELDS = {
        'full_address', 'landmark', 'city', 'state', 'pincode', 
        'google_maps_link', 'contact_no', 'opening_time', 
        'closing_time', 'operating_days', 'is_open'
    }

    RESTAURANT_FIELDS = {
        'name', 'description', 'cuisine_types', 'search_tags', 
        'is_pure_veg', 'average_prep_time', 'pricing_for_two', 
        'min_order_value', 'packaging_charges', 'cover_image', 'menu_images'
    }

    LEGAL_FIELDS = {
        'fssai_number', 'fssai_certificate', 'gst_number', 'commission_rate'
    }

    BANK_FIELDS = {
        'account_holder_name', 'account_number', 'bank_name', 
        'branch_name', 'ifsc_code', 'account_type', 'upi_id'
    }

    FILTER_FIELDS = {
        'name', 'search_tags', 'cuisine_types', 'is_pure_veg', 
        'allow_table_booking', 'allow_take_away', 'location_coordinates'
    }

    incoming_updates = payload.model_dump(exclude_unset=True)

    if not incoming_updates:
        return {"message": "No changes detected"}

    save_store = False
    save_restaurant = False
    save_legal = False
    save_bank = False
    save_filters = False

    for key in incoming_updates:
        if key in STORE_FIELDS:
            setattr(store, key, incoming_updates[key])
            save_store = True

    for key in incoming_updates:
        if key in RESTAURANT_FIELDS:
            setattr(restaurant, key, incoming_updates[key])
            save_restaurant = True

    for key in incoming_updates:
        if key in LEGAL_FIELDS:
            setattr(restaurant_legal_info, key, incoming_updates[key])
            save_legal = True
            store.status = VerificationStatus.PENDING
            save_store = True 

    for key in incoming_updates:
        if key in BANK_FIELDS:
            setattr(bank_details, key, incoming_updates[key])
            save_bank = True
            bank_details.is_verified = False
            store.status = VerificationStatus.PENDING
            save_store = True

    if any(key in incoming_updates for key in FILTER_FIELDS):
        if restaurant_filters:
            for key in incoming_updates:
                if key in FILTER_FIELDS:
                    setattr(restaurant_filters, key, incoming_updates[key])
            await restaurant_filters.save() 

    if save_store:
        store.updated_at = datetime.utcnow()
        await store.save()
        
    if save_restaurant:
        restaurant.updated_at = datetime.utcnow()
        await restaurant.save()

    if save_legal:
        await restaurant_legal_info.save()

    if save_bank:
        await bank_details.save()

    return {"message": "Restaurant details updated successfully", "restaurant_id": str(restaurant.id)}

@router.put('/{store_id}/toggle-open')
async def toggle_restaurant_open_status(store_id: str, user=Depends(getCurrentUserId)):
    if not user or Role.SELLER not in user['roles']:
        return UnauthorizedError('Unauthorized Access')
    
    store_link = await RestaurantUserLinks.find_one(
        RestaurantUserLinks.store == DBRef('Store', PydanticObjectId(store_id)),
        RestaurantUserLinks.user == DBRef('users', PydanticObjectId(user['id'])),
        RestaurantUserLinks.role == Role.SELLER
    )
    if not store_link:
        return UnauthorizedError('Unauthorized Access to this store')
    
    store = await Store.get(PydanticObjectId(store_id))
    if not store:
        return NotFoundError("Store not found")
        
    store.is_open = not store.is_open
    await store.save()
    
    return {"message": "Store open status toggled successfully", "store_id": str(store.id), "is_open": store.is_open}