from fastapi import APIRouter, Depends
from ...models.review import Review, ItemRating
from ....services.jwt import getCurrentUserId
from bson import DBRef
from beanie import PydanticObjectId
router = APIRouter(prefix="/reviews", tags=["reviews"])

@router.get('/order/{order_id}')
async def get_review_for_order(order_id: str, user: dict = Depends(getCurrentUserId)):
    review = await Review.find_one(Review.order == DBRef("restaurant_orders", PydanticObjectId(order_id)))
    return review

@router.get('/restaurant/{restaurant_id}')
async def get_reviews(restaurant_id: str, user: dict = Depends(getCurrentUserId), offset: int = 0, limit: int = 10):
    reviews = await Review.find(Review.restaurant == DBRef("restaurants", PydanticObjectId(restaurant_id))).skip(offset).limit(limit).to_list()
    return reviews

@router.get('/menu-item/{menu_item_id}')
async def get_menu_item_reviews(menu_item_id: str, user: dict = Depends(getCurrentUserId), offset: int = 0, limit: int = 10):
    reviews = await ItemRating.find(ItemRating.item == DBRef("menu_items", PydanticObjectId(menu_item_id))).skip(offset).limit(limit).to_list()
    return reviews
