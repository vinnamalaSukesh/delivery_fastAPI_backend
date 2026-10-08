from beanie import Document, Link
from pydantic import BaseModel
from datetime import datetime
from enum import Enum
from ..models.order import TransactionType
from .auth import User, Region
from .soft_delete import SoftDeleteDocument
from ...food.models.restaurant import Restaurant
from ...food.models.menu import MenuCategories
from pymongo import ASCENDING, IndexModel
from typing import Optional, List

class DiscountType(str, Enum):
    PERCENTAGE = "PERCENTAGE"
    FLAT_AMOUNT = "FLAT_AMOUNT"
    FREE_DELIVERY = "FREE_DELIVERY"
class CreatedBYRole(str, Enum):
    SUPER_ADMIN = "SUPER_ADMIN"
    SELLER = "SELLER"
class ItemTypes(str, Enum):
    FOOD = "FOOD"
    GROCERY = "GROCERY"
    PHARMACY = "PHARMACY"
    ALL = "ALL"
class UserSegments(str, Enum):
    NEW_USERS = "NEW_USERS"
    HIGH_SPENDERS = "HIGH_SPENDERS"
    ACTIVE_USERS = "ACTIVE_USERS"
    DORMANT_15DAYS = "DORMANT_15DAYS"
    CHURN_RISK_30_DAYS = "CHURN_RISK_30_DAYS"
    BUDGET_SHOPPERS = "BUDGET_SHOPPERS"
    FREQUENT_BUYERS = "FREQUENT_BUYERS"
    CART_ABANDONED = "CART_ABANDONED"
    ORDER_CANCELLED_VICTIMS = "ORDER_CANCELLED_VICTIMS"
    PREMIUM_MEMBERS = "PREMIUM_MEMBERS"
    BIRTHDAY_MONTHS = "BIRTHDAY_MONTH"
    STUDENTS = "STUDENTS"
class CouponType(str, Enum):
    RESTAURANT_SPECIFIC = "RESTAURANT_SPECIFIC"
    REGION_SPECIFIC = "REGION_SPECIFIC"
    CATEGORY_SPECIFIC = "CATEGORY_SPECIFIC"
    USER_SPECIFIC = "USER_SPECIFIC"
    ITEM_SPECIFIC = "ITEM_SPECIFIC"
class Coupon(SoftDeleteDocument):
    code: str
    type: CouponType
    discount_type: DiscountType
    discount_value: float
    min_order_value: float
    max_discount_amount: Optional[float] = None
    start_date: datetime
    end_date: datetime
    usage_limit_per_user: int 
    total_usage_limit: int 
    is_active: bool = True
    total_used: int = 0

    created_by_role: CreatedBYRole
    createdBy : Link[User]
    applicable_item_categories: Optional[List[Link[MenuCategories]]] = None
    applicable_restaurants: Optional[List[Link[Restaurant]]] = None
    applicable_regions: Optional[List[Link[Region]]] = None
    applicable_item_types: Optional[List[ItemTypes]] = None
    user_segments: Optional[List[UserSegments]] = None
    created_at: datetime
    
    class Settings:
        name = "coupons"
        indexes = [
            IndexModel([("code", ASCENDING)], unique=True),
            IndexModel([("type", ASCENDING)]),
            IndexModel([("createdBy", ASCENDING)]),
            IndexModel([("created_by_role", ASCENDING)]),
            IndexModel([("end_date", ASCENDING)]), 
        ]

class GiftCard(Document):
    code: str
    amount: float
    is_redeemed: bool = False
    redeemed_by: Optional[Link[User]] = None
    redeemed_at: Optional[datetime] = None
    createdBy : Link[User]
    created_at: datetime
    expiry_date: Optional[datetime] = None
    class Settings:
        name = "gift_cards"
        indexes = [
            IndexModel([("code", ASCENDING)], unique=True),
            IndexModel([("createdBy", ASCENDING)]),
            IndexModel([("created_at", ASCENDING)]),
        ]

class Wallet(Document):
    user: Link[User]
    balance: float = 0.0
    last_updated: Optional[datetime] = None
    
    class Settings:
        name = "wallets"
        indexes = [
            IndexModel([("user", ASCENDING)], unique=True),
            IndexModel([("last_updated", ASCENDING)]),
        ]

class TransactionStatus(str, Enum):
    PENDING = "PENDING"
    SUCCESSFUL = "SUCCESSFUL"
    FAILED = "FAILED"
    REFUNDED = "REFUNDED"
    CANCELED = "CANCELED"
class TransactionType(str, Enum):
    CREDIT = "CREDIT"
    DEBIT = "DEBIT"
class TransactionSource(str, Enum):
    ONLINE_PAYMENT = "ONLINE_PAYMENT"
    GIFT_CARD = "GIFT_CARD"
    REFUND = "REFUND"
    ORDER_PAYMENT = "ORDER_PAYMENT"
class TransactionDestination(str, Enum):
    WALLET = "WALLET"
    BANK_ACCOUNT = "BANK_ACCOUNT"
    ORDER = "ORDER"
    REFUND = "REFUND"
class TransactionTo(str, Enum):
    CUSTOMER = "CUSTOMER"
    SELLER = "SELLER"
    DELIVERY_PARTNER = "DELIVERY_PARTNER"
    OWNER = "OWNER"
class Transaction(Document):
    user: Link[User]

    amount: float
    currency: str = "USD"
    
    transaction_type: TransactionType
    transaction_to: TransactionTo
    source: Optional[TransactionSource] = None
    destination: Optional[TransactionDestination] = None
    
    status: TransactionStatus 
    idempotency_key: str
    transaction_id: str 
    gateway_reference: Optional[str] = None 
    reference_id: Optional[str] = None 
    
    gateway: str
    upi_id: Optional[str] = None
    card_type: Optional[str] = None
    card_category: Optional[str] = None
    card_last_4: Optional[str] = None
    bank_last_4: Optional[str] = None
    bank_ifsc_code: Optional[str] = None
    
    description: str
    failure_reason: Optional[str] = None
    ip_address: Optional[str] = None
    metadata: Optional[dict] = None 
    
    created_at: datetime
    updated_at: datetime

    class Settings:
        name = "transactions"
        indexes = [
            IndexModel([("user", ASCENDING)]),
            IndexModel([("status", ASCENDING)]),
            IndexModel([("created_at", ASCENDING)]),
            IndexModel([("idempotency_key", ASCENDING)], unique=True),
            IndexModel([("transaction_id", ASCENDING)], unique=True),
            IndexModel([("user", ASCENDING)]),
            IndexModel([("status", ASCENDING)])
        ]