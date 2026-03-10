from beanie import Document, Link
from pydantic import BaseModel, Field
from typing import List, Optional
from enum import Enum
from datetime import datetime, timezone
from pymongo import IndexModel, ASCENDING

from ..models.auth import User, DeliveryPartner
from ...food.models.restaurant import Restaurant
from ...food.models.menu import MenuItem
from ..models.order import RestaurantOrder

class ReviewStatus(str, Enum):
    PENDING = "pending"       # Waiting for automated profanity check
    PUBLISHED = "published"   # Visible to everyone
    HIDDEN = "hidden"         # Hidden by admin (spam/abusive)
class Review(Document):
    user: Link[User]
    restaurant: Link[Restaurant]
    order: Link[RestaurantOrder] 
    rating: int = Field(ge=1, le=5) 
    delivery_rating: Optional[int] = Field(default=None, ge=1, le=5)
    delivery_partner: Optional[Link[DeliveryPartner]] = None 

    text: Optional[str] = None 
    images: List[str] = Field(default_factory=list)
    
    merchant_reply: Optional[str] = None
    merchant_replied_at: Optional[datetime] = None

    status: ReviewStatus = ReviewStatus.PUBLISHED
    likes_count: int = 0 
    
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "reviews"
        indexes = [
            IndexModel([("restaurant", ASCENDING)]),  # To fetch all reviews for a restaurant
            IndexModel([("user", ASCENDING)]),  # To fetch all reviews by a user
            IndexModel([("order", ASCENDING)]),  # Ensure 1 review per order
            IndexModel([("created_at", ASCENDING)]),  # To sort by newest
            IndexModel([("restaurant", ASCENDING), ("rating", ASCENDING)])  # To filter "Show only 5 star reviews"
        ]
class ItemRating(Document):
    item: Link[MenuItem]
    item_name: str      
    rating: int = Field(ge=1, le=5)
    comment: Optional[str] = None  
    review : Link[Review]  