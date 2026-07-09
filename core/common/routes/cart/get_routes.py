from fastapi import APIRouter, Depends
from beanie import PydanticObjectId
from ...models.cart import Cart, CartItem, CartType
from ...models.auth import User
from ....services.jwt import getCurrentUserId
from bson import DBRef
from ....services.http import *

router = APIRouter()

@router.get("/{cart_type}")
async def get_cart(cart_type: CartType, user = Depends(getCurrentUserId)):
    if not user:
        return UnauthorizedError("User not authenticated")
    
    cart = await Cart.find_one({"user": DBRef("users", PydanticObjectId(user["id"])), "type": cart_type})
    if not cart:
        user = await User.get(PydanticObjectId(user["id"]))
        cart = await Cart(user=user, type=cart_type, items=[]).insert()
    del cart.user
    return cart

