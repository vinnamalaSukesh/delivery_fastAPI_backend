from fastapi import APIRouter, Depends, Body
from beanie import PydanticObjectId
from ...models.coupons import Coupon
from ....services.jwt import getCurrentUserId
from ....services.http import *
from ...models.auth import User, Role, Region
from ...models.coupons import ItemTypes
from bson import DBRef
from pydantic import BaseModel
from typing import Optional
from datetime import datetime

router = APIRouter()
class Filters(BaseModel):
    region: Optional[str] = None
    item_type: Optional[ItemTypes] = None

@router.get('/admin')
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
        
        now = datetime.now()
        query_conditions = {
            "is_active": True,
            "start_date": {"$lte": now},
            "end_date": {"$gte": now},
            "$expr": {"$lt": ["$total_used", "$total_usage_limit"]},
            "$or": [
                {"applicable_regions": {"$in": [regions.id]}},
                {"applicable_regions": {"$size": 0}},
                {"applicable_regions": None}
            ]
        }
        
        coupons = await Coupon.find(query_conditions).to_list()
        return coupons
    elif(Role.SELLER in user.roles):
        now = datetime.now()
        query_conditions = {
            "createdBy": DBRef("users", PydanticObjectId(user.id)),
            "is_active": True,
            "start_date": {"$lte": now},
            "end_date": {"$gte": now},
            "$expr": {"$lt": ["$total_used", "$total_usage_limit"]}
        }
        coupons = await Coupon.find(query_conditions).to_list()
        return coupons
    else:
        user = await User.get(PydanticObjectId(user.id))
        now = datetime.now()
        
        # Build query conditions
        query_conditions = {
            # Basic validity checks
            "is_active": True,
            "start_date": {"$lte": now},
            "end_date": {"$gte": now},
            "$expr": {"$lt": ["$total_used", "$total_usage_limit"]},
            
            # All targeting conditions must be satisfied using $and
            "$and": []
        }
        
        # User segments condition
        user_segment_condition = {
            "$or": [
                {"user_segments": {"$in": user.user_segments}} if user.user_segments else {"user_segments": {"$size": 0}},
                {"user_segments": {"$size": 0}},
                {"user_segments": None}
            ]
        }
        query_conditions["$and"].append(user_segment_condition)
        
        # Region condition
        if filters.region:
            region_condition = {
                "$or": [
                    {"applicable_regions": {"$in": [PydanticObjectId(filters.region)]}},
                    {"applicable_regions": {"$size": 0}},
                    {"applicable_regions": None}
                ]
            }
            query_conditions["$and"].append(region_condition)
        else:
            # If no region filter, only include coupons with no region restrictions
            region_condition = {
                "$or": [
                    {"applicable_regions": {"$size": 0}},
                    {"applicable_regions": None}
                ]
            }
            query_conditions["$and"].append(region_condition)
        
        # Item type condition
        if filters.item_type:
            item_type_condition = {
                "$or": [
                    {"applicable_item_types": {"$in": [filters.item_type]}},
                    {"applicable_item_types": {"$size": 0}},
                    {"applicable_item_types": None}
                ]
            }
            query_conditions["$and"].append(item_type_condition)
        else:
            # If no item type filter, only include coupons with no item type restrictions
            item_type_condition = {
                "$or": [
                    {"applicable_item_types": {"$size": 0}},
                    {"applicable_item_types": None}
                ]
            }
            query_conditions["$and"].append(item_type_condition)
        
        coupons = await Coupon.find(query_conditions).to_list()
        return coupons