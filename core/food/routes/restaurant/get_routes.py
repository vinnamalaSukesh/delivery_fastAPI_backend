from fastapi import APIRouter, Depends, Body
from ...models.restaurant import Restaurant
from ...models.menu import MenuCategories, MenuItem
from ....common.models.auth import Role
from typing import Optional
from core.services.http import UnauthorizedError
from core.food.models.menu import MenuCategories, MenuItem
from ....common.models.store import Store
from ....common.models.bank import BankDetails
from ....common.models.auth import Region
from ...models.restaurant import Restaurant
from ....services.jwt import getCurrentUserId
from beanie.operators import In
from bson import DBRef
from beanie import PydanticObjectId
from pydantic import BaseModel, Field
from ....common.models.store import LocationCoordinates
from ....common.models.staff import StaffRoles, StoreType
from ....services.staff import get_staff_store_ids
from ....agent.create_embeddings import create_restaurant_embeddings
router = APIRouter()

class RestaurantProjection(BaseModel):
    id: PydanticObjectId = Field(alias='_id')
    name: str
    location_coordinates: LocationCoordinates

class Filters(BaseModel):
    offset: int | None = 0
    limit: int | None = 20
    is_pure_veg: bool | None = None
    status: str | None = None
    allow_table_booking: bool | None = None
    allow_take_away: bool | None = None
    latitude: float | None = None
    longitude: float | None = None
    type: str | None = None
    is_open: bool | None = None
@router.post('/restaurants/{role}')
async def get_restaurants( role: str= '', filters: Optional[Filters] = Body(...), user = Depends(getCurrentUserId)):
    if not user and role in [Role.SELLER, Role.ADMIN]:
        return UnauthorizedError("Unauthorized Access")
    
    if role == Role.SUPER_ADMIN:
        restaurants = await Restaurant.find().project(RestaurantProjection).to_list()
        return restaurants

    restaurants = []
    if role == Role.SELLER:
        restaurants= await Restaurant.find_many(Restaurant.owner == DBRef('users', PydanticObjectId(user['id']))).skip(filters.offset).limit(filters.limit).to_list()

    if role == Role.STORE_MANAGER:
        restaurant_ids = await get_staff_store_ids(user['id'], Role.STORE_MANAGER, StoreType.RESTAURANT)
        restaurants= await Restaurant.find_many(In(Restaurant.id, restaurant_ids)).skip(filters.offset).limit(filters.limit).to_list()
        
    elif role == Role.ADMIN:
        regions = await Region.find(In(Region.admins, [user['id']])).to_list()
        h3_indexes = []
        for region in regions:
            h3_indexes.extend(region.h3_indexes)
        
        search_criteria = []
        if filters.status is not None:
            search_criteria.append(Restaurant.status == filters.status)
        if filters.is_pure_veg:
            search_criteria.append(Restaurant.is_pure_veg == filters.is_pure_veg)
        if filters.allow_table_booking:
            search_criteria.append(Restaurant.allow_table_booking == filters.allow_table_booking)
        if filters.allow_take_away:
            search_criteria.append(Restaurant.allow_take_away == filters.allow_take_away)
        if filters.is_open:
            search_criteria.append(Restaurant.is_open == filters.is_open)

        restaurants = await Restaurant.find_many(*search_criteria).skip(filters.offset).limit(filters.limit).to_list()
    
    #for public users
    elif(role == Role.CUSTOMER or role == ''):
        search_criteria = []
        if filters.is_pure_veg:
            search_criteria.append(Restaurant.is_pure_veg == filters.is_pure_veg)
        if filters.allow_table_booking:
            search_criteria.append(Restaurant.allow_table_booking == filters.allow_table_booking)
        if filters.allow_take_away:
            search_criteria.append(Restaurant.allow_take_away == filters.allow_take_away)
        search_criteria.append(Restaurant.status == 'approved')
        if filters.type and filters.type != 'all':
            if filters.type == 'takeaway':
                search_criteria.append(Restaurant.allow_take_away == True)
            elif filters.type == 'reservation':
                search_criteria.append(Restaurant.allow_table_booking == True)
        if filters.is_open:
            search_criteria.append(Restaurant.is_open == filters.is_open)
        if filters.latitude is not None and filters.longitude is not None:
            # MongoDB $near: returns restaurants within maxDistance (meters) of the
            # user's coordinates, sorted nearest-first. GeoJSON coordinates are
            # [longitude, latitude] order (not lat/lng). 50000 = 50km search radius.
            # search_criteria.append({
            #     "location_coordinates": {
            #         "$near": {
            #             "$geometry": {
            #                 "type": "Point",
            #                 "coordinates": [filters.longitude, filters.latitude]
            #             },
            #             "$maxDistance": 5000
            #         }
            #     }
            # })
            pass
        restaurants = await Restaurant.find_many(*search_criteria).skip(filters.offset).limit(filters.limit).to_list()

    data = []
    for restaurant in restaurants:
        if restaurant:
            data.append({
                'restaurant_id': str(restaurant.id),
                'store_code': restaurant.store_code,
                'name': restaurant.name,
                'description': restaurant.description,
                'business_type': restaurant.business_type,
                'contact_no': restaurant.contact_no,
                'is_pure_veg': restaurant.is_pure_veg,
                'full_address': restaurant.full_address,
                'allow_table_booking': restaurant.allow_table_booking,
                'allow_take_away': restaurant.allow_take_away,
                'commision_rate': restaurant.commission_rate,
                'franchise_fee': restaurant.franchise_fee,
                'location_coordinates': restaurant.location_coordinates if restaurant else None,
                'is_open': restaurant.is_open,
                'status': restaurant.status,
                'rating': restaurant.rating,
                'review_count': restaurant.review_count,
                'images': [restaurant.cover_image] + [img for img in restaurant.food_images + restaurant.interior_images],
            })
    return data

@router.get('/restaurant/{restaurant_id}')
async def get_restaurant(restaurant_id: str):
    restaurant = await Restaurant.get(PydanticObjectId(restaurant_id))
    if not restaurant:
        return None
    
    bankDetails = await BankDetails.get(restaurant.bank_details.ref.id) if restaurant.bank_details else None
    store_managers = await StaffRoles.find(
        StaffRoles.store_id == restaurant.id,
        StaffRoles.store_type == StoreType.RESTAURANT,
        StaffRoles.role == Role.STORE_MANAGER,
    ).to_list()
    return {
        'restaurant_id': str(restaurant.id),
        'store_code': restaurant.store_code,
        'business_type': restaurant.business_type,
        'full_address': restaurant.full_address,
        'landmark': restaurant.landmark,
        'city': restaurant.city,
        'state': restaurant.state,
        'pincode': restaurant.pincode,
        'google_maps_link': restaurant.google_maps_link,
        'location_coordinates': restaurant.location_coordinates if restaurant else None,
        'contact_no': restaurant.contact_no,
        'opening_time': restaurant.opening_time,
        'closing_time': restaurant.closing_time,
        'operating_days': restaurant.operating_days,
        'is_open': restaurant.is_open,
        'status': restaurant.status,
        'owner': str(restaurant.owner.ref.id),
        'store_managers': [str(s.user.ref.id) for s in store_managers],

        'name': restaurant.name,
        'description': restaurant.description,
        'cuisine_types': restaurant.cuisine_types,
        'search_tags': restaurant.search_tags,
        'is_pure_veg': restaurant.is_pure_veg,
        'average_prep_time': restaurant.average_prep_time,
        'pricing_for_two': restaurant.pricing_for_two,
        'min_order_value': restaurant.min_order_value,
        'packaging_charges': restaurant.packaging_charges,
        'cover_image': restaurant.cover_image,
        'menu_images': restaurant.menu_images,
        'kitchen_images': restaurant.kitchen_images,
        'interior_images': restaurant.interior_images,
        'food_images': restaurant.food_images,
        'rating': restaurant.rating,
        'review_count': restaurant.review_count,
        'allow_table_booking': restaurant.allow_table_booking,
        'allow_take_away': restaurant.allow_take_away,
        'tables_for_booking': restaurant.tables_for_booking,
        'verification_history': restaurant.verification_history,

        'fssai_number': restaurant.fssai_number,
        'fssai_certificate': restaurant.fssai_certificate,
        'gst_number': restaurant.gst_number,
        'commission_rate': restaurant.commission_rate,
        'franchise_fee': restaurant.franchise_fee,

        'account_holder_name': bankDetails.account_holder_name if bankDetails else None,
        'account_number': bankDetails.account_number if bankDetails else None,
        'bank_name': bankDetails.bank_name if bankDetails else None,
        'branch_name': bankDetails.branch_name if bankDetails else None,
        'ifsc_code': bankDetails.ifsc_code if bankDetails else None,
        'account_type': bankDetails.account_type if bankDetails else None,
        'upi_id': bankDetails.upi_id if bankDetails else None,
        'bank_verified': bankDetails.is_verified if bankDetails else None
    }

class SearchFilters(BaseModel):
    restaurant_offset: int | None = 0
    restaurant_limit: int | None = 10
    menu_offset: int | None = 0
    menu_limit: int | None = 10
@router.post('/search/{query}')
async def search_restaurants(query: str, filters: SearchFilters = Body(...)):
    search_criteria = {
        "status": "approved",
        "$or": [
            {"name": {"$regex": query, "$options": "i"}},
            {"description": {"$regex": query, "$options": "i"}},
            {"cuisine_types": {"$regex": query, "$options": "i"}},
            {"search_tags": {"$regex": query, "$options": "i"}}
        ]
    }
    restaurants = await Restaurant.find_many(search_criteria).skip(filters.restaurant_offset).limit(filters.restaurant_limit).to_list()
    menu_categories = await MenuCategories.find_many({"name": {"$regex": query, "$options": "i"}}).to_list()
    menu = await MenuItem.find_many({
        "status": "available",
        "$or": [
            {"name": {"$regex": query, "$options": "i"}},
            {"description": {"$regex": query, "$options": "i"}},
            {"ingredients": {"$regex": query, "$options": "i"}},
            {"search_tags": {"$regex": query, "$options": "i"}},
            {"category": {"$in": [DBRef('MenuCategories', PydanticObjectId(category.id)) for category in menu_categories]}},
            {"status": "approved"}
        ]
    }).skip(filters.menu_offset).limit(filters.menu_limit).to_list()

    data = {
        "restaurants": [],
        "menu": []
    }
    for restaurant in restaurants:
        if restaurant:
            data["restaurants"].append({
                'restaurant_id': str(restaurant.id),
                'name': restaurant.name,
                'description': restaurant.description,
                'is_pure_veg': restaurant.is_pure_veg,
                'allow_table_booking': restaurant.allow_table_booking,
                'allow_take_away': restaurant.allow_take_away,
                'is_open': restaurant.is_open,
                'rating': restaurant.rating,
                'review_count': restaurant.review_count,
                'image': restaurant.cover_image,
            })
    for item in menu:
        if item:
            data["menu"].append({
                'menu_item_id': str(item.id),
                'restaurant_id': str(item.restaurant.ref.id),
                'name': item.name,
                'is_veg': item.is_veg,
                'is_contains_egg': item.is_contains_egg,
                'images': item.images,
                'is_available': item.is_available and item.has_any_variant_in_stock,
                'rating': item.rating,
                'reviews_count': item.reviews_count
            })    
    return data

@router.get('/create-embeddings')
async def create_restaurant_embeddings_api():
    print('---------------------------------------Creating restaurant embeddings--------------------------')
    await create_restaurant_embeddings()
    print('---------------------------------------Completed restaurant embeddings-------------------------')
    return