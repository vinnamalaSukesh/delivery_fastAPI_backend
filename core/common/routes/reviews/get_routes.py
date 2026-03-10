from fastapi import APIRouter, Depends
from ...models.order import RestaurantOrder, ItemRating
from ...models.review import Review
from ....services.jwt import getCurrentUserId
from bson import DBRef
from beanie import PydanticObjectId
router = APIRouter(prefix="/reviews", tags=["reviews"])

@router.get('/{restaurant_id}')
async def get_reviews(restaurant_id: str, user_id: int = Depends(getCurrentUserId), offset: int = 0, limit: int = 10):
    reviews = await Review.find(Review.restaurant == DBRef("restaurants", PydanticObjectId(restaurant_id))).skip(offset).limit(limit).all()
    return reviews

@router.get('/{menu_item_id}')
async def get_menu_item_reviews(menu_item_id: str, user_id: int = Depends(getCurrentUserId), offset: int = 0, limit: int = 10):
    reviews = await ItemRating.find(ItemRating.item == DBRef("menu_items", PydanticObjectId(menu_item_id))).skip(offset).limit(limit).all()
    return reviews

@router.get('/{delivery_person_id}')
async def get_delivery_person_reviews(delivery_person_id: str, user_id: int = Depends(getCurrentUserId), offset: int = 0, limit: int = 10):
    reviews = await Review.find(Review.delivery_partner == DBRef("users", PydanticObjectId(delivery_person_id))).skip(offset).limit(limit).all()
    return reviews