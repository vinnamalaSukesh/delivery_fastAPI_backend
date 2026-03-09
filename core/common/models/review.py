from beanie import Document, Link
from pydantic import BaseModel, Field
from typing import List, Optional
from enum import Enum
from datetime import datetime, timezone
from pymongo import IndexModel, ASCENDING

from ..models.auth import User, DeliveryPartner
from ...food.models.restaurant import Restaurant
from ...food.models.menu import MenuItem
from ..models.order import Order

class ReviewStatus(str, Enum):
    PENDING = "pending"       # Waiting for automated profanity check
    PUBLISHED = "published"   # Visible to everyone
    HIDDEN = "hidden"         # Hidden by admin (spam/abusive)

class ItemRating(BaseModel):
    item: Link[MenuItem]
    item_name: str        # Store name as string in case Menu Item is deleted later
    rating: int = Field(ge=1, le=5) # 1 to 5 stars
    comment: Optional[str] = None   # Optional specific comment like "Too salty"

class Review(Document):
    # --- Links ---
    user: Link[User]
    restaurant: Link[Restaurant]
    order: Link[Order]  # Crucial: Links review to a verified purchase
    
    # --- Ratings ---
    rating: int = Field(ge=1, le=5)  # Overall Restaurant Rating
    
    # Optional: Separate rating for delivery partner if you want to track them separately
    delivery_rating: Optional[int] = Field(default=None, ge=1, le=5)
    delivery_partner: Optional[Link[DeliveryPartner]] = None 
    item_ratings: List[ItemRating] = Field(default_factory=list)

    # --- Content ---
    text: Optional[str] = None # The main review text
    images: List[str] = Field(default_factory=list) # URLs to photos uploaded by user
    
    # --- Merchant Interaction ---
    merchant_reply: Optional[str] = None # The restaurant's response
    merchant_replied_at: Optional[datetime] = None

    # --- Meta ---
    status: ReviewStatus = ReviewStatus.PUBLISHED
    likes_count: int = 0 # Helpful votes from other users
    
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