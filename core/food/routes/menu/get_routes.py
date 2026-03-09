from beanie import PydanticObjectId
from fastapi import APIRouter, Depends, Body
from ...schemas.menu import MenuFilterSchema
from ....services.jwt import getCurrentUserId
from ....services.http import UnauthorizedError, NotFoundError
from ...models.restaurant import Restaurant
from ...models.menu import MenuItem, GlobalMenu
from bson import DBRef
from pydantic import BaseModel

router = APIRouter(prefix="/menu", tags=["menu"])
class GlobalMenuNameFilter(BaseModel):
    query: str
@router.post('/global-menu-names')
async def get_global_menu_names(offset: int = 0, limit: int = 10, user = Depends(getCurrentUserId), filter: GlobalMenuNameFilter = Body(...)):
    if not user or not any(role in user['roles'] for role in ['seller', 'store_manager']):
        return UnauthorizedError('Authentication required to access global menu.')
    
    menu_items = await GlobalMenu.find(GlobalMenu.owner == DBRef('users', PydanticObjectId(user['id'])), {"name": {"$regex": filter.query, "$options": "i"}}).skip(offset).limit(limit).to_list()
    menu_names = [{ "name": item.name, "id": str(item.id)} for item in menu_items]
    return menu_names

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
    
@router.get('/global-menu')
async def get_global_menu(offset: int = 0, limit: int = 10, user = Depends(getCurrentUserId)):
    if not user or not any(role in user['roles'] for role in ['seller', 'store_manager']):
        return UnauthorizedError('Authentication required to access global menu.')
    
    menu_items = await GlobalMenu.find(GlobalMenu.owner == DBRef('users', PydanticObjectId(user['id']))).skip(offset).limit(limit).to_list()
    return menu_items

@router.get('/global-menu/{item_id}')
async def get_global_menu_item(item_id: str, user = Depends(getCurrentUserId)):
    if not user or not any(role in user['roles'] for role in ['seller', 'store_manager']):
        return UnauthorizedError('Authentication required to access global menu.')
    
    menu_item = await GlobalMenu.find_one(GlobalMenu.id == PydanticObjectId(item_id), GlobalMenu.owner == DBRef('users', PydanticObjectId(user['id'])))
    if not menu_item:
        return NotFoundError('Global menu item not found.')
    return menu_item