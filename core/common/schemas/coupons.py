from pydantic import BaseModel
from ..models.coupons import DiscountType, ItemTypes, UserSegments
from typing import List, Optional

class CouponSchema(BaseModel):
    code: str
    discount_type: DiscountType
    discount_value: float
    min_order_value: float
    max_discount_amount: Optional[float] = None
    start_date: str
    end_date: str
    usage_limit_per_user: int 
    total_usage_limit: int 
    is_active: bool = True

    applicable_item_categories: Optional[List[str]] = None #This when super admin create coupons
    applicable_restaurants: Optional[List[str]] = None  #This when seller create coupons
    applicable_regions: Optional[List[str]] = None #This when super admin create coupons
    applicable_item_types: Optional[List[ItemTypes]] = None #This when super admin create coupons
    user_segments: Optional[List[UserSegments]] = None #This when super admin create coupons