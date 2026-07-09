from fastapi import APIRouter, Depends, Body
from beanie import PydanticObjectId
from ...models.coupons import Coupon
from ....services.jwt import getCurrentUserId
from ....services.http import *
from ...models.auth import User, Role, Region
from ...models.coupons import UserSegments, CouponType, Wallet, GiftCard
from bson import DBRef
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
from ....food.models.restaurant import Restaurant
import h3

router = APIRouter()


class RegionIdProjection(BaseModel):
    id: PydanticObjectId = Field(alias="_id")


def _get_user_id(user):
    return user.get('id') if isinstance(user, dict) else getattr(user, 'id', None)


class Filters(BaseModel):
    regions: Optional[List[str]] = None
    # item_type: Optional[ItemTypes] = None  neglecting this because we are implementing only food delivery for now
    item_categories: Optional[List[str]] = None
    restaurants: Optional[List[str]] = None


class LocationInput(BaseModel):
    latitude: float
    longitude: float
@router.post('/nearby-region')
async def get_nearby_regions(location: LocationInput, user = Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError('Unauthorized')

    regions = await Region.find({"is_active": True}).to_list()
    matched = []
    for region in regions:
        if not region.h3_indices:
            continue
        # region.resolution is metadata only and can drift from the actual
        # resolution of the stored cells, so derive it from the data itself.
        resolution = h3.get_resolution(region.h3_indices[0])
        cell = h3.latlng_to_cell(location.latitude, location.longitude, resolution)
        if cell in region.h3_indices:
            matched.append({"id": str(region.id), "name": region.name, "code": region.code})
    return {"regions": matched}


@router.post('/available')
async def get_coupons(user = Depends(getCurrentUserId), filters: Filters = Body(...)):
    if not user or not user.get('id') or not user.get('roles'):
        return UnauthorizedError('Unauthorized')

    user_id = _get_user_id(user)
    if not user_id:
        return UnauthorizedError('Unauthorized')
    
    if Role.SUPER_ADMIN in user['roles']:
        coupons = await Coupon.find_all().to_list()
        return coupons
    elif(Role.ADMIN in user['roles']):
        user_doc = await User.get(PydanticObjectId(user_id))
        regions = await Region.find({"admins": user_id}).project(RegionIdProjection).to_list()
        if not regions:
            return NotFoundError('No region found for the admin')

        region_refs = [DBRef("regions", region.id) for region in regions]

        query_conditions = {
            "is_active": True,
            "type": CouponType.REGION_SPECIFIC,
            "$expr": {"$lt": ["$total_used", "$total_usage_limit"]},
            "applicable_regions": {"$in": region_refs}
        }
        
        coupons = await Coupon.find(query_conditions).to_list()
        return coupons
    elif(Role.SELLER in user['roles']):
        own_restaurants = await Restaurant.find(Restaurant.owner == DBRef("users", PydanticObjectId(user_id))).to_list()
        restaurant_refs = [DBRef("restaurants", restaurant.id) for restaurant in own_restaurants]

        query_conditions = {
            "is_active": True,
            "type": CouponType.RESTAURANT_SPECIFIC,
            "applicable_restaurants": {"$in": restaurant_refs},
            "$expr": {"$lt": ["$total_used", "$total_usage_limit"]}
        }
        coupons = await Coupon.find(query_conditions).to_list()
        return coupons
    elif(Role.STORE_MANAGER in user['roles']):
        #No coupons for store managers as they are not allowed to create coupons
        return []
    else:
        user_doc = await User.get(PydanticObjectId(user_id))
        if not user_doc:
            return NotFoundError('User not found')
        now = datetime.now()
        
        #User specific coupons
        query_conditions = {
            "is_active": True,
            "start_date": {"$lte": now},
            "end_date": {"$gte": now},
            "$expr": {"$lt": ["$total_used", "$total_usage_limit"]}
        }
        
        eligibility_or = [
            {
                "type": CouponType.USER_SPECIFIC,
                "user_segments": {"$in": user_doc.user_segments or []}
            }
        ]
        # 3. Add filters "Additively"
        if filters.regions:
            eligibility_or.append({
                "type": CouponType.REGION_SPECIFIC,
                "applicable_regions": {"$in": [DBRef("regions", PydanticObjectId(r)) for r in filters.regions]}
            })

        if filters.restaurants:
            eligibility_or.append({
                "type": CouponType.RESTAURANT_SPECIFIC,
                "applicable_restaurants": {"$in": [DBRef("restaurants", PydanticObjectId(r)) for r in filters.restaurants]}
            })

        if filters.item_categories:
            eligibility_or.append({
                "type": CouponType.CATEGORY_SPECIFIC,
                "applicable_item_categories": {"$in": [DBRef("menu_categories", PydanticObjectId(c)) for c in filters.item_categories]}
            })

        # 4. Combine them
        query_conditions["$or"] = eligibility_or
        
        coupons = await Coupon.find(query_conditions).to_list()
        return coupons

@router.get('/wallet')
async def get_wallet_balance(user = Depends(getCurrentUserId)): 
    if not user:
        return UnauthorizedError('Unauthorized')

    user_id = user.get('id') if isinstance(user, dict) else getattr(user, 'id', None)
    if not user_id:
        return UnauthorizedError('Unauthorized')

    wallet = await Wallet.find_one({"user.$id": PydanticObjectId(user_id)})
    if not wallet:
        user_doc = await User.get(PydanticObjectId(user_id))
        if not user_doc:
            return NotFoundError('User not found')
        wallet = await Wallet(user=user_doc, balance=0, last_updated=datetime.now()).insert()
    return wallet

@router.get('/gift-cards')
async def get_gift_cards(user = Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError('Unauthorized')

    user_id = user.get('id') if isinstance(user, dict) else getattr(user, 'id', None)
    if not user_id:
        return UnauthorizedError('Unauthorized')

    gift_cards = await GiftCard.find({"createdBy.$id": PydanticObjectId(user_id)}).to_list()
    return gift_cards