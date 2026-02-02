from beanie import PydanticObjectId
from fastapi import APIRouter, Depends, Body
from ...schemas.menu import MenuFilterSchema
from ....services.jwt import getCurrentUserId
from ....services.http import UnauthorizedError, NotFoundError
from ...models.restaurant import RestaurantUserLinks
from ...models.menu import MenuItem, MenuCategories, MenuItemVariant
from bson import DBRef

router = APIRouter(prefix="/menu", tags=["menu"])
@router.post('/{store_id}')
async def get_menu(store_id: str, offset: int = 0, limit: int = 10, filters: MenuFilterSchema = Body(...), user = Depends(getCurrentUserId)):
    if not user or 'seller' not in user['roles']:
        return UnauthorizedError('User not authorized to view menu items.')
    
    user_oid = PydanticObjectId(user['id'])
    store_oid = PydanticObjectId(store_id)

    store_link = await RestaurantUserLinks.find_one(
        RestaurantUserLinks.store == DBRef('Store', store_oid), 
        RestaurantUserLinks.user == DBRef('users', user_oid),
        RestaurantUserLinks.role == 'seller'
    )
    if not store_link:
        return NotFoundError('Store not found or user does not have access.')

    search_criteria = {
        'store': store_link.store 
    }

    if filters.is_veg is not None:
        search_criteria['is_veg'] = filters.is_veg
        
    if filters.is_contains_egg is not None:
        search_criteria['is_contains_egg'] = filters.is_contains_egg
        
    if filters.selected_categories:
        search_criteria['category'] = {
            '$in': [DBRef('MenuCategories', PydanticObjectId(cat_id)) for cat_id in filters.selected_categories]
        }
        
    if filters.spice_level is not None:
        search_criteria['spice_level'] = filters.spice_level
        
    if filters.search:
        search_criteria['name'] = {'$regex': filters.search, '$options': 'i'}
        
    if filters.in_stock is not None:
        search_criteria['variants.in_stock'] = filters.in_stock
        
    price_filter = {}
    if filters.min_price is not None:
        price_filter['$gte'] = filters.min_price
    if filters.max_price is not None:
        price_filter['$lte'] = filters.max_price
    
    if price_filter:
        search_criteria['variants.price'] = price_filter

    menu_items = await MenuItem.find(search_criteria).skip(offset).limit(limit).to_list()
    
    return menu_items
    