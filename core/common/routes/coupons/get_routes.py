from fastapi import APIRouter, Depends, Body
from beanie import PydanticObjectId
from ...models.coupons import Coupon
from ....services.jwt import getCurrentUserId
from ....services.http import *
from ...models.auth import User, Role, Region
from ...models.coupons import ItemTypes, UserSegments, CouponType, Wallet, GiftCard
from bson import DBRef
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
from ....food.models.restaurant import Restaurant
from ....food.models.menu import MenuCategories

router = APIRouter()


def _get_user_id(user):
    return user.get('id') if isinstance(user, dict) else getattr(user, 'id', None)


class Filters(BaseModel):
    regions: Optional[List[str]] = None
    # item_type: Optional[ItemTypes] = None  neglecting this because we are implementing only food delivery for now
    item_categories: Optional[List[MenuCategories]] = None
    restaurants: Optional[List[Restaurant]] = None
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
        regions = await Region.find({"admins": user_id}).first_or_none()
        if not regions:
            return NotFoundError('No region found for the admin')
        
        query_conditions = {
            "is_active": True,
            "type": CouponType.REGION_SPECIFIC,
            "$expr": {"$lt": ["$total_used", "$total_usage_limit"]},
            "applicable_regions": {"$in": [regions.id]}
        }
        
        coupons = await Coupon.find(query_conditions).to_list()
        return coupons
    elif(Role.SELLER in user['roles']):
        own_restaurants = await Restaurant.find(Restaurant.owner == DBRef("users", PydanticObjectId(user_id))).to_list()
        restaurant_ids = [restaurant.id for restaurant in own_restaurants]

        query_conditions = {
            "is_active": True,
            "type": CouponType.RESTAURANT_SPECIFIC,
            "applicable_restaurants": {"$in": restaurant_ids},
            "$expr": {"$lt": ["$total_used", "$total_usage_limit"]}
        }
        coupons = await Coupon.find(query_conditions).to_list()
        return coupons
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
                "applicable_regions": {"$in": filters.regions}
            })

        if filters.restaurants:
            eligibility_or.append({
                "type": CouponType.RESTAURANT_SPECIFIC,
                "applicable_restaurants": {"$in": filters.restaurants}
            })

        if filters.item_categories:
            eligibility_or.append({
                "type": CouponType.CATEGORY_SPECIFIC,
                "applicable_item_categories": {"$in": filters.item_categories}
            })

        if filters.item_type:
            eligibility_or.append({
                "type": CouponType.ITEM_SPECIFIC,
                "applicable_item_types": {"$in": [filters.item_type]}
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