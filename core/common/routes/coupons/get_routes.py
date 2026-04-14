from fastapi import APIRouter, Depends, Body
from beanie import PydanticObjectId
from ...models.coupons import Coupon
from ....services.jwt import getCurrentUserId
from ....services.http import *
from ...models.auth import User, Role, Region
from ...models.coupons import ItemTypes, UserSegments, CouponType
from bson import DBRef
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
from ....food.models.restaurant import Restaurant
from ....food.models.menu import MenuCategories

router = APIRouter()
class Filters(BaseModel):
    regions: Optional[List[str]] = None
    item_type: Optional[ItemTypes] = None
    item_categories: Optional[List[MenuCategories]] = None
    restaurants: Optional[List[Restaurant]] = None
@router.get('/available')
async def get_coupons(user = Depends(getCurrentUserId), filters: Filters = Body(...)):
    if not user:
        return UnauthorizedError('Unauthorized')
    
    if Role.SUPER_ADMIN in user.roles:
        coupons = await Coupon.find_all().to_list()
        return coupons
    elif(Role.ADMIN in user.roles):
        user = await User.get(PydanticObjectId(user.id))
        regions = await Region.find(user.id in Region.admins).first_or_none()
        if not regions:
            return NotFoundError('No region found for the admin')
        
        query_conditions = {
            "is_active": True,
            "$expr": {"$lt": ["$total_used", "$total_usage_limit"]},
            "$or": [
                {"applicable_regions": {"$in": [regions.id]}},
                # {"applicable_regions": {"$size": 0}},
                # {"applicable_regions": None}
            ]
        }
        
        coupons = await Coupon.find(query_conditions).to_list()
        return coupons
    elif(Role.SELLER in user.roles):
        own_restaurants = await Restaurant.find(Restaurant.owner == DBRef("users", PydanticObjectId(user.id))).to_list()

        query_conditions = {
            "createdBy": DBRef("users", PydanticObjectId(user.id)),
            "applicable_restaurants": {"$in": [restaurant.id for restaurant in own_restaurants]},
            "$expr": {"$lt": ["$total_used", "$total_usage_limit"]}
        }
        coupons = await Coupon.find(query_conditions).to_list()
        return coupons
    else:
        user = await User.get(PydanticObjectId(user.id))
        now = datetime.now()
        
        #User specific coupons
        query_conditions = {
            "is_active": True,
            type: CouponType.USER_SPECIFIC,
            "$expr": {"$lt": ["$total_used", "$total_usage_limit"]},
            "start_date": {"$lte": now},
            "end_date": {"$gte": now},
            "$or": [
                {"user_segments": {"$in": user.segments}},
            ]}
         
        #Region specific coupons
        if filters.regions:
            query_conditions["$or"].append({
                "applicable_regions": {"$in": filters.regions}, 
                "type": CouponType.REGION_SPECIFIC, 
                "start_date": {"$lte": now},
                "end_date": {"$gte": now},
                "is_active": True,
            })
        #Restaurant specific coupons
        if filters.restaurants:
            query_conditions["$or"].append({
                "applicable_restaurants": {"$in": filters.restaurants},
                "type": CouponType.RESTAURANT_SPECIFIC,
                "start_date": {"$lte": now},
                "end_date": {"$gte": now},
                "is_active": True,
            })
        #Item type specific coupons
        if filters.item_type:
            query_conditions["$or"].append({
                "applicable_item_types": filters.item_type,
                "type": CouponType.ITEM_TYPE_SPECIFIC,
                "start_date": {"$lte": now},
                "end_date": {"$gte": now},
                "is_active": True,
            })
        #Item category specific coupons
        if filters.item_categories:
            query_conditions["$or"].append({
                "applicable_item_categories": {"$in": filters.item_categories},
                "type": CouponType.ITEM_CATEGORY_SPECIFIC,
                "start_date": {"$lte": now},
                "end_date": {"$gte": now},
                "is_active": True,
            })
        
        coupons = await Coupon.find(query_conditions).to_list()
        return coupons
