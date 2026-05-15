from fastapi import APIRouter, Depends, Body
from beanie import PydanticObjectId
from ...models.coupons import Coupon, CreatedBYRole, GiftCard, Wallet
from ....common.models.auth import User, Role
from ....services.jwt import getCurrentUserId
from ....services.http import *
from datetime import datetime, timedelta
from bson import DBRef
from ...schemas.coupons import CouponSchema
from pydantic import BaseModel
router = APIRouter()


def _get_user_id(user):
    return user.get('id') if isinstance(user, dict) else getattr(user, 'id', None)

@router.post('/create')
async def create_coupon(coupon: CouponSchema, user: PydanticObjectId = Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError("User not authenticated")
    
    # Determine created_by_role from user's roles
    created_by_role = CreatedBYRole.SUPER_ADMIN if Role.SUPER_ADMIN in user['roles'] else CreatedBYRole.SELLER
    
    # Parse datetime strings
    from dateutil import parser
    start_date = parser.parse(coupon.start_date) if isinstance(coupon.start_date, str) else coupon.start_date
    end_date = parser.parse(coupon.end_date) if isinstance(coupon.end_date, str) else coupon.end_date
    
    new_coupon = Coupon(
        code=coupon.code,
        type=coupon.type,
        discount_type=coupon.discount_type,
        discount_value=coupon.discount_value,
        min_order_value=coupon.min_order_value,
        max_discount_amount=coupon.max_discount_amount,
        start_date=start_date,
        end_date=end_date,
        usage_limit_per_user=coupon.usage_limit_per_user,
        total_usage_limit=coupon.total_usage_limit,
        is_active=coupon.is_active,
        total_used=0,
        created_by_role=created_by_role,
        createdBy=DBRef("users", PydanticObjectId(user['id'])),
        applicable_item_categories=coupon.applicable_item_categories,
        applicable_regions=coupon.applicable_regions,
        applicable_item_types=coupon.applicable_item_types,
        user_segments=coupon.user_segments,
        created_at=datetime.utcnow()
    )
    await new_coupon.insert()
    return {"message": "Coupon created successfully", "coupon_id": str(new_coupon.id)}

@router.put('/update/{coupon_id}')
async def update_coupon(coupon_id: str, coupon: CouponSchema, user: PydanticObjectId = Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError("User not authenticated")
    
    existing_coupon = await Coupon.get(PydanticObjectId(coupon_id))
    if not existing_coupon:
        return NotFoundError("Coupon not found")
    
    if existing_coupon.createdBy.ref.id != user['id']:
        return UnauthorizedError("You do not have permission to update this coupon")
    
    # Parse datetime strings
    from dateutil import parser
    start_date = parser.parse(coupon.start_date) if isinstance(coupon.start_date, str) else coupon.start_date
    end_date = parser.parse(coupon.end_date) if isinstance(coupon.end_date, str) else coupon.end_date
    
    existing_coupon.code = coupon.code
    existing_coupon.type = coupon.type
    existing_coupon.discount_type = coupon.discount_type
    existing_coupon.discount_value = coupon.discount_value
    existing_coupon.min_order_value = coupon.min_order_value
    existing_coupon.max_discount_amount = coupon.max_discount_amount
    existing_coupon.start_date = start_date
    existing_coupon.end_date = end_date
    existing_coupon.usage_limit_per_user = coupon.usage_limit_per_user
    existing_coupon.total_usage_limit = coupon.total_usage_limit
    existing_coupon.is_active = coupon.is_active
    existing_coupon.applicable_item_categories = coupon.applicable_item_categories
    existing_coupon.applicable_regions = coupon.applicable_regions
    existing_coupon.applicable_item_types = coupon.applicable_item_types
    existing_coupon.user_segments = coupon.user_segments
    
    await existing_coupon.save()
    return {"message": "Coupon updated successfully", "coupon_id": str(existing_coupon.id)}

@router.delete('/delete/{coupon_id}')
async def delete_coupon(coupon_id: str, user: PydanticObjectId = Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError("User not authenticated")
    
    existing_coupon = await Coupon.get(PydanticObjectId(coupon_id))
    if not existing_coupon:
        return NotFoundError("Coupon not found")
    
    if existing_coupon.createdBy.ref.id != user['id']:
        return UnauthorizedError("You do not have permission to delete this coupon")
    
    await existing_coupon.delete()
    return {"message": "Coupon deleted successfully"}

class CreateGiftCardSchema(BaseModel):
    amount: float
@router.post('/buy-gift-card')
async def buy_gift_card(payload: CreateGiftCardSchema = Body(...), user: PydanticObjectId = Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError("User not authenticated")

    user_id = _get_user_id(user)
    if not user_id:
        return UnauthorizedError("User not authenticated")

    gift_card = GiftCard(
        code=f"GIFT-{PydanticObjectId()}",
        amount=payload.amount,
        is_redeemed=False,
        redeemed_by=None,
        redeemed_at=None,
        createdBy=DBRef("users", PydanticObjectId(user_id)),
        created_at=datetime.utcnow(),
        expiry_date=datetime.utcnow() + timedelta(days=365)
    )
    await gift_card.insert()
    return {"message": "Gift card created successfully", "gift_card_id": str(gift_card.id)}

class RedeemGiftCardSchema(BaseModel):
    gift_card_id: str
@router.post('/redeem-gift-card')
async def redeem_gift_card(user: PydanticObjectId = Depends(getCurrentUserId), payload: RedeemGiftCardSchema = Body(...)):
    if not user:
        return UnauthorizedError("User not authenticated")

    user_id = _get_user_id(user)
    if not user_id:
        return UnauthorizedError("User not authenticated")
    
    gift_card = await GiftCard.find_one(GiftCard.code == payload.gift_card_id)
    if not gift_card:
        return NotFoundError("Gift card not found")
    
    if gift_card.is_redeemed:
        return BadRequestError("Gift card has already been redeemed")
    
    user_doc = await User.get(PydanticObjectId(user_id))
    if not user_doc:
        return NotFoundError("User not found")

    gift_card.is_redeemed = True
    gift_card.redeemed_by = user_doc
    gift_card.redeemed_at = datetime.utcnow()
    await gift_card.save()

    wallet = await Wallet.find_one({"user.$id": PydanticObjectId(user_id)})
    if not wallet:
        wallet = await Wallet(user=user_doc, balance=0, last_updated=datetime.utcnow()).insert()

    wallet.balance += gift_card.amount
    wallet.last_updated = datetime.utcnow()
    await wallet.save()
    return {"message": "Gift card redeemed successfully", "amount": gift_card.amount}

