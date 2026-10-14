from beanie import Document, Link
from pydantic import BaseModel, Field
import pymongo
from ..models.cart import Cart, AddonGroup
from ..models.auth import User, DeliveryPartner
from ..models.address import Address
from typing import List, Optional, Dict, Any
from enum import Enum
from ...food.models.restaurant import Restaurant
from ...food.models.menu import MenuItem
from datetime import datetime, timezone

class OrderStatus(str, Enum):
    AWAITING_PAYMENT = "awaiting_payment"
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    PREPARING = "preparing"
    READY_FOR_PICKUP = "ready_for_pickup"
    DRIVER_ASSIGNED = "driver_assigned"
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERED = "delivered"
    REFUNDED = "refunded"
    FAILED = "failed"

class PaymentMethod(str, Enum):
    CASH = "cash"
    ONLINE = "online"
    WALLET = "wallet"
    UPI = "upi"
    CARD = "card"
    BANK_TRANSFER = "bank_transfer"  # Delivery partner payouts (RazorpayX)

class PaymentStatus(str, Enum):
    PENDING = "pending"
    PAID = "paid"
    FAILED = "failed"
    REFUNDED = "refunded"

class OrderType(str, Enum):
    DELIVERY = "delivery"
    TAKE_AWAY = "take_away"
    TABLE_RESERVATION = "table_reservation"

class OrderFor(str, Enum):
    FOOD = "food"
    GROCERY = "grocery"
    PHARMACY = "pharmacy"

class StatusUpdate(BaseModel):
    status: OrderStatus
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class OrderItem(BaseModel):
    item: Link[MenuItem]
    name: str
    variant: Optional[str] = None
    price: float
    quantity: int
    addons: List[AddonGroup] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)

class Order(Document):
    """One order = one restaurant. A cart can only hold items from a single
    restaurant (enforced in POST /orders/create), so the order itself carries the
    restaurant, line items, delivery assignment and fulfilment timeline."""
    user: Link[User]
    restaurant: Link[Restaurant]
    items: List[OrderItem] = Field(default_factory=list)
    items_price: float
    tax_fee: float = 0.0
    delivery_fee: float = 0.0
    platform_fee: float = 0.0
    coupons_discount: float = 0.0
    coupon_code: Optional[str] = None
    gift_card_discount: float = 0.0
    wallet_amount_used: float = 0.0
    total_price: float # Price before applying discounts
    final_price: float # Price after applying discounts
    currency: str = "INR"
    
    payment_method: PaymentMethod = PaymentMethod.CASH
    payment_status: PaymentStatus = PaymentStatus.PENDING
    transaction_id: Optional[str] = None

    order_type: OrderType = OrderType.DELIVERY
    order_for: OrderFor = OrderFor.FOOD
    status: OrderStatus = OrderStatus.PENDING
    instructions: Optional[str] = None

    is_refunded: bool = False
    refund_amount: Optional[float] = None
    refund_reason: Optional[str] = None

    # Fulfilment / delivery
    delivery_partner: Optional[Link[DeliveryPartner]] = None
    # Stored by id, not copied in: addresses are soft-delete only, and editing one
    # creates a new address (see address/update_routes.py), so an order keeps pointing
    # at exactly the address it was placed with.
    delivery_address: Optional[Link[Address]] = None
    pickup_time: Optional[datetime] = None
    otp: Optional[str] = None
    # Who the rider calls/hands over to. Defaults to the buyer's phone at order time,
    # but can be someone else (e.g. a gift). Only shown to the rider once they accept.
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    delivery_time: Optional[datetime] = None
    preparation_time: Optional[datetime] = None
    total_time: Optional[datetime] = None
    # Set once this order's delivery_fee has been included in a partner
    # payout (see payout_service.py) so it's never paid out twice. Cleared
    # back to None if that payout ends up FAILED.
    delivery_payout: Optional[Link["PaymentTransaction"]] = None

    update_status: List[StatusUpdate] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    class Settings:
        name = "orders"
        indexes = [
            pymongo.IndexModel([("restaurant", pymongo.ASCENDING), ("status", pymongo.ASCENDING)]),
            pymongo.IndexModel([("delivery_partner", pymongo.ASCENDING), ("status", pymongo.ASCENDING)]),
        ]

    async def load_delivery_address(self) -> Optional[Address]:
        """The order's Address document (resolved even if it was since soft-deleted), or
        None for orders without one (take-away). Also replaces the Link on `self`, so a
        response serialising this order includes the address details."""
        if self.delivery_address is None:
            return None
        if isinstance(self.delivery_address, Link):
            await self.fetch_link(Order.delivery_address)
        return None if isinstance(self.delivery_address, Link) else self.delivery_address

class TableReservation(Document):
    restaurant: Link[Restaurant]
    user: Link[User]
    reservation_time: datetime
    number_of_people: int
    special_requests: Optional[str] = None
    status: OrderStatus = OrderStatus.PENDING
    booking_charges: float = 0.0
    transaction_id: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    class Settings:
        name = "table_reservations"

class PaymentGateway(str, Enum):
    RAZORPAY = "razorpay"
    RAZORPAYX = "razorpayx"  # Payouts to delivery partners - a separate product/credentials from RAZORPAY above.
    STRIPE = "stripe"
    PAYPAL = "paypal"
    MANUAL = "manual"

class TransactionType(str, Enum):
    PAYMENT = "payment" # Money coming in
    REFUND = "refund"   # Money going out
    PAYOUT = "payout"   # Money going out to a delivery partner

class PaymentTransaction(Document):
    user: Link[User]

    # Polymorphic relationship (Can link to Order OR TableReservation OR a
    # delivery partner payout). We make them optional so one transaction
    # belongs to one entity.
    order: Optional[Link[Order]] = None
    reservation: Optional[Link[TableReservation]] = None
    delivery_partner: Optional[Link[DeliveryPartner]] = None
    # Which delivered Orders this payout covers, so they're never
    # counted again in a later payout run - see payout_service.py.
    covered_order_ids: Optional[List[str]] = None
    # None for the automatic weekly job, set to the acting admin for a manual initiate.
    initiated_by: Optional[Link[User]] = None

    # Amount details
    amount: float
    currency: str = "INR" # or USD, etc.

    # Payment Processing details
    payment_gateway: PaymentGateway
    payment_method: PaymentMethod # (UPI, CARD, etc. - reuse your existing Enum)
    transaction_type: TransactionType = TransactionType.PAYMENT
    status: PaymentStatus # (PENDING, PAID, FAILED - reuse your existing Enum)

    # External IDs (Critical for reconciliation)
    # The ID generated by your system (e.g., order_id sent to Razorpay)
    external_order_id: Optional[str] = None
    # The ID generated by the Gateway (e.g., pay_29384723, or a RazorpayX payout id)
    gateway_transaction_id: Optional[str] = None
    # The signature/token provided by gateway to verify authenticity
    gateway_signature: Optional[str] = None

    # Debugging / Meta data
    # Store the full JSON response from the gateway here for debugging
    gateway_response: Dict[str, Any] = Field(default_factory=dict)
    error_message: Optional[str] = None

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "payment_transactions"
        indexes = [
            pymongo.IndexModel([("gateway_transaction_id", pymongo.ASCENDING)]),
            pymongo.IndexModel([("external_order_id", pymongo.ASCENDING)]),
            pymongo.IndexModel([("order", pymongo.ASCENDING)]),
            pymongo.IndexModel([("reservation", pymongo.ASCENDING)]),
            pymongo.IndexModel([("delivery_partner", pymongo.ASCENDING)]),
        ]

# Order.delivery_payout points at PaymentTransaction, which is defined after Order
# (PaymentTransaction links back to Order), so resolve that forward reference here.
Order.model_rebuild()