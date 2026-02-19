from fastapi import APIRouter, Depends
from beanie import PydanticObjectId
from ...models.cart import Cart, CartItem, CartType, AddonGroup, Addon
from ...models.auth import User
from ....services.jwt import getCurrentUserId
from bson import DBRef
from ...schemas.cart import AddToCartItemSchema
from ....food.models.restaurant import Restaurant
from ....services.http import *

router = APIRouter()
@router.put("/{cart_type}/add")
async def add_to_cart(cart_type: CartType, cart: AddToCartItemSchema, user = Depends(getCurrentUserId)):
    cart = await Cart.find_one({"user": DBRef("user", PydanticObjectId(user["id"])), "type": cart_type})
    user = await User.get(PydanticObjectId(user["id"]))
    if not cart:
        cart = await Cart(user=user, type=cart_type, items=[]).insert()
    
    restaurant = await Restaurant.get(PydanticObjectId(cart.item.store.id))
    if not restaurant:
        return NotFoundError("Restaurant not found")
    item = await restaurant.get_menu_item(PydanticObjectId(cart.item))
    if not item:
        return NotFoundError("Item not found")
    
    addon_groups = []
    for addon_group in cart.addons:
        addons = []
        for addon in addon_group.addons:
            a = await restaurant.get_addon(PydanticObjectId(addon.id))
            if not a:
                return NotFoundError(f"Addon {addon.id} not found")
            addons.append(Addon(id=a.id, name=a.name, price=a.price))
        addon_groups.append(AddonGroup(id=group.id, name=group.name, addons=addons))
    
    return cart