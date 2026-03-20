from fastapi import APIRouter, Depends
from ...models.order import RestaurantOrder, ItemRating
from ....food.models.menu import MenuItem
from ....food.models.restaurant import Restaurant
from ...schemas.reviews import CreateReviewSchema
from ...models.review import Review
from ....services.jwt import getCurrentUserId
from bson import DBRef
from beanie import PydanticObjectId
from ....services.http import *
router = APIRouter(prefix="/reviews", tags=["reviews"])

@router.post('/create')
async def create_review(review: CreateReviewSchema, user: str = Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError("User must be logged in to submit a review")
    order = await RestaurantOrder.get(PydanticObjectId(review.order))
    if not order:
        return NotFoundError("Order not found")
    if str(order.user.ref.id) != user:
        return UnauthorizedError("User can only review their own orders")
    review = Review(
        user=DBRef("users", PydanticObjectId(user)),
        restaurant=DBRef("restaurants", PydanticObjectId(review.restaurant)),
        order=DBRef("restaurant_orders", PydanticObjectId(review.order)),
        rating=review.rating,
        delivery_rating=review.delivery_rating,
        delivery_partner=DBRef("delivery_partners", PydanticObjectId(review.delivery_partner)) if review.delivery_partner else None,
        text=review.text,
        images=review.images
    )
    
    await review.insert()
    for item in review.items:
        item_rating = ItemRating(
            item=DBRef("menu_items", PydanticObjectId(item.item)),
            item_name=item.item_name,
            rating=item.rating,
            comment=item.comment,
            review=DBRef("reviews", review.id)
        )
        await item_rating.insert()
        menu_item = await MenuItem.get(PydanticObjectId(item.item))
        if menu_item:
            menu_item.total_rating = (menu_item.total_rating * menu_item.review_count + item.rating) / (menu_item.review_count + 1)
            menu_item.review_count += 1
            await menu_item.save()
    restaurant = await Restaurant.get(PydanticObjectId(review.restaurant))
    if restaurant:
        restaurant.total_rating = (restaurant.total_rating * restaurant.review_count + review.rating) / (restaurant.review_count + 1)
        restaurant.review_count += 1
        await restaurant.save()

    return {"message": "Review created successfully", "review_id": str(review.id)}

