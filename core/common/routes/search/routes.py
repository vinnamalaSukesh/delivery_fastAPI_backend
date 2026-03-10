from fastapi import APIRouter, Query
from ....food.models.restaurant import Restaurants
from ....food.models.menu import Menu
import re

router = APIRouter(tags=['Search Operations'])

@router.get("/search")
async def search(q: str = Query(..., min_length=1)):
    # Search for restaurants
    restaurant_query = {
        "$or": [
            {"name": {"$regex": q, "$options": "i"}},
            {"description": {"$regex": q, "$options": "i"}},
            {"cuisine": {"$regex": q, "$options": "i"}}
        ]
    }
    restaurants = await Restaurants.find(restaurant_query).to_list()

    # Search for menu items
    menu_item_query = {
        "$or": [
            {"name": {"$regex": q, "$options": "i"}},
            {"description": {"$regex": q, "$options": "i"}}
        ]
    }
    menu_items = await Menu.find(menu_item_query).to_list()

    return {"menu_items": menu_items, "restaurants": restaurants}
