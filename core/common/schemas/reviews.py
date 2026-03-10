from pydantic import BaseModel
from typing import List, Optional

class ItemRating(BaseModel):
    item: str
    item_name: str      
    rating: int
    comment: Optional[str] = None  

class CreateReviewSchema(BaseModel):
    restaurant: str
    order: str
    rating: int
    delivery_rating: Optional[int] = None
    delivery_partner: Optional[str] = None
    text: Optional[str] = None 
    images: Optional[List[str]] = []
    items: Optional[List[ItemRating]] = []

