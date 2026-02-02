from fastapi import APIRouter, Depends, Body
from core.food.models.restaurant import Restaurant, RestaurantUserLinks
from core.common.models.auth import Role
from typing import Optional
from ....common.models.store import Store
from ....common.models.bank import BankDetails
from ....common.models.auth import Region
from ...models.restaurant import Restaurant, RestaurantLegalInfo, RestaurantFilters
from ....services.jwt import getCurrentUserId
from beanie.operators import In
from bson import DBRef
from beanie import PydanticObjectId
from pydantic import BaseModel
router = APIRouter()

class Filters(BaseModel):
    offset: int | None = 0
    limit: int | None = 20
    is_pure_veg: bool | None = None
    status: str | None = None
    allow_table_booking: bool | None = None
    allow_take_away: bool | None = None
    latitude: float | None = None
    longitude: float | None = None
@router.post('/restaurants')
async def get_restaurants(user = Depends(getCurrentUserId), filters: Optional[Filters] = Body(...)):
    if not user:
        return UnboundLocalError("Unauthorized Access")
    
    stores_map = {}
    restaurants = []

    if user and Role.SELLER in user['roles']:
        stores = await RestaurantUserLinks.find_many(RestaurantUserLinks.user == DBRef('users', PydanticObjectId(user['id'])), RestaurantUserLinks.role == Role.SELLER).to_list()
        store_ids = [store.store.ref.id for store in stores]
        stores = await Store.find_many(In(Store.id, store_ids)).to_list()
        restaurants = await Restaurant.find_many(In(Restaurant.store, [DBRef('Store', store_id) for store_id in store_ids])).to_list()
        stores_map = {str(store.id): store for store in stores}

    elif user and Role.ADMIN in user['roles']:
        regions = await Region.find_many(In(Region.admins, [DBRef('users', PydanticObjectId(user['id']))])).to_list()
        region_ids = [DBRef('regions', PydanticObjectId(region.id)) for region in regions]
        
        search_criteria = []
        if filters.status is not None:
            search_criteria.append(RestaurantFilters.status == filters.status)
        if filters.is_pure_veg is not None:
            search_criteria.append(RestaurantFilters.is_pure_veg == filters.is_pure_veg)
        if filters.allow_table_booking is not None:
            search_criteria.append(RestaurantFilters.allow_table_booking == filters.allow_table_booking)
        if filters.allow_take_away is not None:
            search_criteria.append(RestaurantFilters.allow_take_away == filters.allow_take_away)
        search_criteria.append(In(RestaurantFilters.region, region_ids))

        filtered_restaurants = await RestaurantFilters.find_many(*search_criteria).skip(filters.offset).limit(filters.limit).to_list()
        
        restaurant_ids = [fr.restaurant.ref.id for fr in filtered_restaurants]
        store_ids = [fr.store.ref.id for fr in filtered_restaurants]
        stores = await Store.find_many(In(Store.id, store_ids)).to_list()
        restaurants = await Restaurant.find_many(In(Restaurant.id, restaurant_ids)).to_list()
        stores_map = {str(store.id): store for store in stores}
    
    #for public users
    else:
        search_criteria = []
        if filters.is_pure_veg is not None:
            search_criteria.append(RestaurantFilters.is_pure_veg == filters.is_pure_veg)
        if filters.allow_table_booking is not None:
            search_criteria.append(RestaurantFilters.allow_table_booking == filters.allow_table_booking)
        if filters.allow_take_away is not None:
            search_criteria.append(RestaurantFilters.allow_take_away == filters.allow_take_away)
        search_criteria.append(RestaurantFilters.status == 'approved')
        if filters.latitude is not None and filters.longitude is not None:
            search_criteria.append({
                "location_coordinates": {
                    "$near": {
                        "$geometry": {
                            "type": "Point",
                            "coordinates": [filters.longitude, filters.latitude]
                        },
                        "$maxDistance": 5000
                    }
                }
            })
        filtered_restaurants = await RestaurantFilters.find_many(*search_criteria).skip(filters.offset).limit(filters.limit).to_list()
        restaurant_ids = [fr.restaurant.ref.id for fr in filtered_restaurants]
        store_ids = [fr.store.ref.id for fr in filtered_restaurants]
        stores = await Store.find_many(In(Store.id, store_ids)).to_list()
        restaurants = await Restaurant.find_many(In(Restaurant.id, restaurant_ids)).to_list()
        stores_map = {str(store.id): store for store in stores}

        data = []
        for restaurant in restaurants:
            store = stores_map.get(str(restaurant.store.ref.id))
            legal_info = await RestaurantLegalInfo.get(restaurant.legal_info.ref.id)
            if store:
                data.append({
                    'restaurant_id': str(restaurant.id),
                    'store_id': str(store.id),
                    'name': restaurant.name,
                    'description': restaurant.description,
                    'contact_no': store.contact_no,
                    'is_pure_veg': restaurant.is_pure_veg,
                    'full_address': store.full_address,
                    'region_id': str(store.region.ref.id),
                    'allow_table_booking': restaurant.allow_table_booking,
                    'allow_take_away': restaurant.allow_take_away,
                    'commision_rate': legal_info.commission_rate,
                    'is_open': store.is_open,
                    'status': store.status,
                    'rating': restaurant.rating,
                    'review_count': restaurant.review_count,
                    'images': [restaurant.cover_image] + [img for img in restaurant.food_images + restaurant.interior_images],
                })
        return data
    
    data = []
    for restaurant in restaurants:
        store = stores_map.get(str(restaurant.store.ref.id))
        legal_info = await RestaurantLegalInfo.get(restaurant.legal_info.ref.id)
        if store:
            data.append({
                'restaurant_id': str(restaurant.id),
                'store_id': str(store.id),
                'name': restaurant.name,
                'description': restaurant.description,
                'contact_no': store.contact_no,
                'is_pure_veg': restaurant.is_pure_veg,
                'full_address': store.full_address,
                'region_id': str(store.region.ref.id),
                'allow_table_booking': restaurant.allow_table_booking,
                'allow_take_away': restaurant.allow_take_away,
                'commision_rate': legal_info.commission_rate,
                'is_open': store.is_open,
                'status': store.status,
                'rating': restaurant.rating,
                'review_count': restaurant.review_count,
                'cover_image': restaurant.cover_image
            })
    return data

@router.get('/{restaurant_id}')
async def get_restaurant(restaurant_id: str):
    restaurant = await Restaurant.get(PydanticObjectId(restaurant_id))
    if not restaurant:
        return None
    
    store = await Store.get(restaurant.store.ref.id)
    restaurant_filters = await RestaurantFilters.find_one(RestaurantFilters.restaurant == DBRef('Restaurant', PydanticObjectId(restaurant_id)))
    legalInfo = await RestaurantLegalInfo.get(restaurant.legal_info.ref.id)
    bankDetails = await BankDetails.get(restaurant.bank_details.ref.id)
    return {
        'restaurant_id': str(restaurant.id),
        'store_id': str(store.id),
        'store_code': store.store_code,
        'full_address': store.full_address,
        'landmark': store.landmark,
        'city': store.city,
        'state': store.state,
        'pincode': store.pincode,
        'google_maps_link': store.google_maps_link,
        'location_coordinates': restaurant_filters.location_coordinates if restaurant_filters else None,
        'contact_no': store.contact_no,
        'opening_time': store.opening_time,
        'closing_time': store.closing_time,
        'operating_days': store.operating_days,
        'is_open': store.is_open,
        'status': store.status,
        'region': str(store.region.ref.id),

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
        'status': store.status,
        'rating': restaurant.rating,
        'review_count': restaurant.review_count,
        'allow_table_booking': restaurant.allow_table_booking,
        'allow_take_away': restaurant_filters.allow_take_away,
        'tables_for_booking': restaurant.tables_for_booking,

        'fssai_number': legalInfo.fssai_number,
        'fssai_certificate': legalInfo.fssai_certificate,
        'gst_number': legalInfo.gst_number,
        'commission_rate': legalInfo.commission_rate,

        'account_holder_name': bankDetails.account_holder_name,
        'account_number': bankDetails.account_number,
        'bank_name': bankDetails.bank_name,
        'branch_name': bankDetails.branch_name,
        'ifsc_code': bankDetails.ifsc_code,
        'account_type': bankDetails.account_type,
        'upi_id': bankDetails.upi_id,
        'bank_verified': bankDetails.is_verified
    }

