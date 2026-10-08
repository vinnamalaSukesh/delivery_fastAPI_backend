from fastapi import APIRouter, Depends
from beanie import PydanticObjectId
from core.food.models.menu import MenuItem
from ...models.cart import Cart, CartItem, CartType, AddonGroup, Addon
from ...models.auth import User
from ....services.jwt import getCurrentUserId
from bson import DBRef
from ...schemas.cart import UpdateToCartItemSchema, BulkRemoveFromCartSchema
from ....food.models.restaurant import Restaurant
from ....services.http import *

router = APIRouter()
@router.put("/{cart_type}/add")
async def add_to_cart(
    cart_type: CartType,
    item: UpdateToCartItemSchema,
    replace_cart: bool = False,
    user = Depends(getCurrentUserId),
):
    if not user or not user.get("id"):
        return UnauthorizedError("Authentication required")

    cart = await Cart.find_one({"user": DBRef("users", PydanticObjectId(user["id"])), "type": cart_type})
    current_user = await User.get(PydanticObjectId(user["id"]))
    if not cart:
        cart = await Cart(user=current_user, type=cart_type, items=[]).insert()
    restaurant = await Restaurant.get(PydanticObjectId(item.store))
    
    if not restaurant:
        return NotFoundError("Restaurant not found")
    menu_item = await MenuItem.get_active(PydanticObjectId(item.item))

    if not menu_item:
        return NotFoundError("Item not found")

    # One cart = one restaurant (an order has a single pickup point, delivery fee and
    # payout). Adding from another restaurant needs the client to confirm replacing
    # the cart, same as Swiggy's "Replace cart items?" prompt.
    if cart.items and any(ci.store.ref.id != restaurant.id for ci in cart.items):
        if not replace_cart:
            return ValidationMismatchError(
                "Your cart has items from another restaurant. Clear it to add items from this one.",
                "CART_RESTAURANT_MISMATCH",
                {"current_restaurant": str(cart.items[0].store.ref.id), "requested_restaurant": str(restaurant.id)},
            )
        cart.items = []

    addon_groups = []
    for addon_group in item.addons:
        addons = []
        for addon in addon_group.addons:
            addons.append(Addon(name=addon.name, price=addon.price))
        addon_groups.append(AddonGroup(name=addon_group.name, addons=addons))

    cart_item = CartItem(
        store= DBRef("restaurants", restaurant.id),
        item=DBRef("menu_items", menu_item.id),
        name=item.name,
        variant=item.variant,
        price=item.price,
        preparation_time=item.preparation_time,
        quantity=item.quantity,
        addons=addon_groups,
        metadata=item.metadata
    )
    cart.items.append(cart_item)
    await cart.save()
    return cart

@router.put("/{cart_type}/update")
async def remove_from_cart(cart_type: CartType, item: UpdateToCartItemSchema, user = Depends(getCurrentUserId)):
    if not user or not user.get("id"):
        return UnauthorizedError("Authentication required")

    cart = await Cart.find_one({"user": DBRef("users", PydanticObjectId(user["id"])), "type": cart_type})
    if not cart:
        return NotFoundError("Cart not found")
    
    for cart_item in cart.items:
        if str(cart_item.item.ref.id) == item.item and cart_item.variant == item.variant:
            cart_item.quantity = item.quantity
            addon_groups = []
            for addon_group in item.addons:
                addons = []
                for addon in addon_group.addons:
                    addons.append(Addon(name=addon.name, price=addon.price))
                addon_groups.append(AddonGroup(name=addon_group.name, addons=addons))
            cart_item.addons = addon_groups
            await cart.save()
            return {"message": "Cart updated successfully"}
    return NotFoundError("Item not found in cart")

@router.put("/{cart_type}/remove")
async def remove_from_cart(cart_type: CartType, items: BulkRemoveFromCartSchema, user = Depends(getCurrentUserId)):
    if not user or not user.get("id"):
        return UnauthorizedError("Authentication required")

    cart = await Cart.find_one({"user": DBRef("users", PydanticObjectId(user["id"])), "type": cart_type})
    if not cart:
        return NotFoundError("Cart not found")
    
    items_to_remove = set()
    for item in items.items:
        items_to_remove.add((str(item.item), item.variant))

    original_count = len(cart.items)
    cart.items = [
        cart_item for cart_item in cart.items
        if (str(cart_item.item.ref.id), cart_item.variant) not in items_to_remove
    ]

    if len(cart.items) == original_count:
        return NotFoundError("Item not found in cart")

    await cart.save()
    return {"message": "Items removed from cart successfully"}