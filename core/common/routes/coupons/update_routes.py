from fastapi import APIRouter, Depends
from beanie import PydanticObjectId
from ...models.coupons import Coupon
from ....common.models.auth import User
from ....services.jwt import getCurrentUserId
from ....services.http import *
from datetime import datetime
from bson import DBRef
from ...schemas.coupons import CouponSchema

router = APIRouter()

@router.post('/create')
async def create_coupon(coupon: CouponSchema, user: PydanticObjectId = Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError("User not authenticated")
    
    coupon = await Coupon(
        code=coupon.code,
        discount_type=coupon.discount_type,
        discount_value=coupon.discount_value,
        min_order_value=coupon.min_order_value,
        max_discount_amount=coupon.max_discount_amount,
        start_date=coupon.start_date,
        end_date=coupon.end_date,
        usage_limit_per_user=coupon.usage_limit_per_user,
        total_usage_limit=coupon.total_usage_limit,
        is_active=coupon.is_active,
        total_used=0,
        created_by_role=coupon.created_by_role,
        createdBy=DBRef("users", PydanticObjectId(user['id'])),
        applicable_item_categories=coupon.applicable_item_categories,
        applicable_restaurants=coupon.applicable_restaurants,
        applicable_regions=coupon.applicable_regions,
        applicable_item_types=coupon.applicable_item_types,
        created_at=datetime.utcnow()
    )
    await coupon.insert()
    return {"message": "Coupon created successfully", "coupon_id": str(coupon.id)}

@router.put('/update/{coupon_id}')
async def update_coupon(coupon_id: str, coupon: CouponSchema, user: PydanticObjectId = Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError("User not authenticated")
    
    existing_coupon = await Coupon.get(PydanticObjectId(coupon_id))
    if not existing_coupon:
        return NotFoundError("Coupon not found")
    
    if existing_coupon.createdBy.id != user['id']:
        return UnauthorizedError("You do not have permission to update this coupon")
    
    existing_coupon.code = coupon.code
    existing_coupon.type = coupon.type
    existing_coupon.discount_type = coupon.discount_type
    existing_coupon.discount_value = coupon.discount_value
    existing_coupon.min_order_value = coupon.min_order_value
    existing_coupon.max_discount_amount = coupon.max_discount_amount
    existing_coupon.start_date = coupon.start_date
    existing_coupon.end_date = coupon.end_date
    existing_coupon.usage_limit_per_user = coupon.usage_limit_per_user
    existing_coupon.total_usage_limit = coupon.total_usage_limit
    existing_coupon.is_active = coupon.is_active
    existing_coupon.applicable_item_categories = coupon.applicable_item_categories
    existing_coupon.applicable_restaurants = coupon.applicable_restaurants
    existing_coupon.applicable_regions = coupon.applicable_regions
    existing_coupon.applicable_item_types = coupon.applicable_item_types
    
    await existing_coupon.save()
    return {"message": "Coupon updated successfully", "coupon_id": str(existing_coupon.id)}

@router.delete('/delete/{coupon_id}')
async def delete_coupon(coupon_id: str, user: PydanticObjectId = Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError("User not authenticated")
    
    existing_coupon = await Coupon.get(PydanticObjectId(coupon_id))
    if not existing_coupon:
        return NotFoundError("Coupon not found")
    
    if existing_coupon.createdBy.id != user['id']:
        return UnauthorizedError("You do not have permission to delete this coupon")
    
    await existing_coupon.delete()
    return {"message": "Coupon deleted successfully"}