from fastapi import APIRouter, Depends
from ...models.order import Order
from ...models.auth import DeliveryPartner
from ....food.models.menu import MenuItem
from ....food.models.restaurant import Restaurant
from ...schemas.reviews import CreateReviewSchema
from ...models.review import Review, ItemRating
from ....services.jwt import getCurrentUserId
from bson import DBRef
from beanie import PydanticObjectId
from ....services.http import *
router = APIRouter(prefix="/reviews", tags=["reviews"])

@router.post('/create')
async def create_review(payload: CreateReviewSchema, user: dict = Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError("User must be logged in to submit a review")
    order = await Order.get(PydanticObjectId(payload.order))
    if not order:
        return NotFoundError("Order not found")
    if str(order.user.ref.id) != str(user["id"]):
        return UnauthorizedError("User can only review their own orders")

    existing_review = await Review.find_one(Review.order == DBRef("orders", PydanticObjectId(payload.order)))
    if existing_review:
        return ConflictError("This order has already been reviewed")

    review = Review(
        user=DBRef("users", PydanticObjectId(user["id"])),
        restaurant=DBRef("restaurants", PydanticObjectId(payload.restaurant)),
        order=DBRef("orders", PydanticObjectId(payload.order)),
        rating=payload.rating,
        delivery_rating=payload.delivery_rating,
        text=payload.text,
        images=payload.images
    )

    await review.insert()

    # A delivery rating also counts toward the rider's own running average.
    if payload.delivery_rating and order.delivery_partner:
        partner = await DeliveryPartner.get(order.delivery_partner.ref.id)
        if partner:
            count = partner.review_count or 0
            partner.rating = ((partner.rating or 0.0) * count + payload.delivery_rating) / (count + 1)
            partner.review_count = count + 1
            await partner.save()

    for item in payload.items:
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
            menu_item.rating = (menu_item.rating * menu_item.review_count + item.rating) / (menu_item.review_count + 1)
            menu_item.review_count += 1
            await menu_item.save()

    restaurant = await Restaurant.get(PydanticObjectId(payload.restaurant))
    if restaurant:
        restaurant.rating = (restaurant.rating * restaurant.review_count + payload.rating) / (restaurant.review_count + 1)
        restaurant.review_count += 1
        await restaurant.save()

    return {"message": "Review created successfully", "review_id": str(review.id)}
