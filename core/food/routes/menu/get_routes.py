from beanie import PydanticObjectId
from fastapi import APIRouter, Depends, Body
from ...schemas.menu import MenuFilterSchema
from ....services.jwt import getCurrentUserId
from ....services.http import UnauthorizedError, NotFoundError
from ...models.restaurant import Restaurant
from ...models.menu import MenuItem, GlobalMenu
from bson import DBRef

router = APIRouter(prefix="/menu", tags=["menu"])
@router.post('/{restaurant_id}')
async def get_menu(restaurant_id: str, offset: int = 0, limit: int = 10, filters: MenuFilterSchema = Body(...), user = Depends(getCurrentUserId)):
    search_criteria = {}    
    
    restaurant = await Restaurant.find_one({ Restaurant.id: PydanticObjectId(restaurant_id)})
    if not restaurant:
        return NotFoundError('Store not found or user does not have access.')
    search_criteria['restaurant'] = DBRef('restaurants', PydanticObjectId(restaurant_id))

    if filters.is_veg:
        search_criteria['is_veg'] = filters.is_veg
        
    if filters.is_contains_egg:
        search_criteria['is_contains_egg'] = filters.is_contains_egg
        
    if filters.selected_categories and len(filters.selected_categories) > 0:
        search_criteria['category'] = {
            '$in': [DBRef('MenuCategories', PydanticObjectId(cat_id)) for cat_id in filters.selected_categories]
        }
        
    if filters.spice_level != 'none' and filters.spice_level is not None:
        search_criteria['spice_level'] = filters.spice_level
        
    if filters.search:
        search_criteria['name'] = {'$regex': filters.search, '$options': 'i'}
        
    if filters.in_stock:
        search_criteria['has_any_variant_in_stock'] = filters.in_stock

    if filters.min_price is not None or filters.max_price is not None:
        price_criteria = {}
        if filters.min_price is not None:
            price_criteria['$gte'] = filters.min_price
        if filters.max_price is not None:
            price_criteria['$lte'] = filters.max_price
        search_criteria['variants.price'] = price_criteria

    menu_items = await MenuItem.find(search_criteria).skip(offset).limit(limit).to_list()
    return menu_items
    
@router.post('/global-menu')
async def get_global_menu(offset: int = 0, limit: int = 10, user = Depends(getCurrentUserId)):
    if not user or 'seller' not in user['roles']:
        return UnauthorizedError('Authentication required to access global menu.')
    
    menu_items = await GlobalMenu.find(GlobalMenu.owner == DBRef('users', PydanticObjectId(user['id']))).skip(offset).limit(limit).to_list()
    return menu_items