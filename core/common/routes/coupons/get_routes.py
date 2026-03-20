from fastapi import APIRouter, Depends
from beanie import PydanticObjectId
from ...models.coupons import Coupon

router = APIRouter()
@router.get('/')
async def get_coupons():
    coupons = await Coupon.find().to_list()
    return coupons
