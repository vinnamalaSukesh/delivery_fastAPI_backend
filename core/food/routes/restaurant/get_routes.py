from fastapi import APIRouter, Depends, Body
# from core.food.models.restaurant import Restaurant, RestaurantUserLinks
from core.common.models.auth import Role
from typing import Optional
from core.services.http import UnauthorizedError
from ....common.models.store import Store
from ....common.models.bank import BankDetails
from ....common.models.auth import Region
from ...models.restaurant import Restaurant
from ....services.jwt import getCurrentUserId
from beanie.operators import In
from bson import DBRef
from beanie import PydanticObjectId
from pydantic import BaseModel
router = APIRouter()

class Filters(BaseModel):
    offset: int | None = 0
    limit: int | None = 20
    is_veg: bool | None = None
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
    
    restaurants = []
    if role == Role.SELLER:
        restaurants= await Restaurant.find_many(Restaurant.owner == DBRef('users', PydanticObjectId(user['id']))).skip(filters.offset).limit(filters.limit).to_list()

    elif role == Role.ADMIN:
        regions = await Region.find_many(In(Region.admins, [DBRef('users', PydanticObjectId(user['id']))])).to_list()
        region_ids = [DBRef('regions', PydanticObjectId(region.id)) for region in regions]
        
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
        search_criteria.append(In(Restaurant.region, region_ids))

        restaurants = await Restaurant.find_many(*search_criteria).skip(filters.offset).limit(filters.limit).to_list()
    
    #for public users
    elif(role == Role.CUSTOMER or role == ''):
        search_criteria = []
        if filters.is_veg:
            search_criteria.append(Restaurant.is_pure_veg == filters.is_veg)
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
            search_criteria.append({
                "location_coordinates": {
                    "$near": {
                        "$geometry": {
                            "type": "Point",
                            "coordinates": [filters.latitude, filters.longitude]
                        },
                        "$maxDistance": 5000
                    }
                }
            })
        print(f'search_criteria: {search_criteria}')
        restaurants = await Restaurant.find_many(*search_criteria).skip(filters.offset).limit(filters.limit).to_list()

    data = []
    for restaurant in restaurants:
        if restaurant:
            data.append({
                'restaurant_id': str(restaurant.id),
                'name': restaurant.name,
                'description': restaurant.description,
                'contact_no': restaurant.contact_no,
                'is_pure_veg': restaurant.is_pure_veg,
                'full_address': restaurant.full_address,
                'region_id': str(restaurant.region.ref.id),
                'allow_table_booking': restaurant.allow_table_booking,
                'allow_take_away': restaurant.allow_take_away,
                'commision_rate': restaurant.commission_rate,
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
    
    bankDetails = await BankDetails.get(restaurant.bank_details.ref.id)
    return {
        'restaurant_id': str(restaurant.id),
        'store_code': restaurant.store_code,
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
        'region': str(restaurant.region.ref.id),

        'name': restaurant.name,
        'description': restaurant.description,
        'cuisine_types': restaurant.cuisine_types,
        'search_tags': restaurant.cuisine_types,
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
        'status': restaurant.status,
        'rating': restaurant.rating,
        'review_count': restaurant.review_count,
        'allow_table_booking': restaurant.allow_table_booking,
        'allow_take_away': restaurant.allow_take_away,
        'tables_for_booking': restaurant.tables_for_booking,

        'fssai_number': restaurant.fssai_number,
        'fssai_certificate': restaurant.fssai_certificate,
        'gst_number': restaurant.gst_number,
        'commission_rate': restaurant.commission_rate,

        'account_holder_name': bankDetails.account_holder_name,
        'account_number': bankDetails.account_number,
        'bank_name': bankDetails.bank_name,
        'branch_name': bankDetails.branch_name,
        'ifsc_code': bankDetails.ifsc_code,
        'account_type': bankDetails.account_type,
        'upi_id': bankDetails.upi_id,
        'bank_verified': bankDetails.is_verified
    }

