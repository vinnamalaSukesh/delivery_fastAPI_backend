from ....food.models.menu import MenuItem
from ....food.models.restaurant import Restaurant
from fastapi import APIRouter, Query

router = APIRouter(prefix="/global-search", tags=["search"])
import asyncio
from fastapi import APIRouter, Query
from beanie.operators import Text

router = APIRouter()

@router.get("/")
async def search(
    q: str = Query(..., min_length=1, description="The search term"), 
    skip_items: int = 0, 
    skip_res: int = 0, 
    limit: int = 10
):
    item_task = MenuItem.find(Text(q), is_available=True).skip(skip_items).limit(limit).to_list()
    res_task = Restaurant.find(Text(q), status='approved').skip(skip_res).limit(limit).to_list()
    menu_items, restaurants = await asyncio.gather(item_task, res_task)

    return { "menu_items": menu_items, "restaurants": restaurants }