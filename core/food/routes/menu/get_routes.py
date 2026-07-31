from beanie import PydanticObjectId
from fastapi import APIRouter, Depends, Body
from ...schemas.menu import MenuFilterSchema
from ....services.jwt import getCurrentUserId
from ....services.http import UnauthorizedError, NotFoundError
from ...models.restaurant import Restaurant
from ...models.menu import MenuItem, GlobalMenu
from ....common.models.globals import GlobalCatalog
from bson import DBRef
from pydantic import BaseModel, Field
from ....common.models.staff import StoreType
from ....services.staff import get_staff_store_ids
from ....agent.create_embeddings import create_menu_item_embeddings

router = APIRouter(prefix="/menu", tags=["menu"])
class GlobalMenuNameFilter(BaseModel):
    query: str

class GlobalMenuNameProjection(BaseModel):
    id: PydanticObjectId = Field(alias="_id")
    name: str


async def _get_menu_item_by_id(item_id: str):
    try:
        object_id = PydanticObjectId(item_id)
    except Exception:
        return None

    return await MenuItem.get(object_id)


async def _get_global_menu_owner_ref(user: dict):
    if 'store_manager' in user['roles']:
        restaurant_ids = await get_staff_store_ids(user['id'], Role.STORE_MANAGER, StoreType.RESTAURANT)
        if not restaurant_ids:
            return None
        restaurant = await Restaurant.get(restaurant_ids[0])
        if not restaurant:
            return None
        return restaurant.owner
    return None

@router.post('/global-menu-names')
async def get_global_menu_names(offset: int = 0, limit: int = 10, user = Depends(getCurrentUserId), filter: GlobalMenuNameFilter = Body(...)):
    if not user or 'store_manager' not in user['roles']:
        return UnauthorizedError('Authentication required to access global menu.')

    restaurant_ids = await get_staff_store_ids(user['id'], Role.STORE_MANAGER, StoreType.RESTAURANT)
    restaurant = await Restaurant.get(restaurant_ids[0]) if restaurant_ids else None
    if not restaurant:
        return NotFoundError('Restaurant not found for the current user.')

    menu_items = await GlobalMenu.find(
        GlobalMenu.owner == restaurant.owner,
        {"name": {"$regex": filter.query, "$options": "i"}}
    ).project(GlobalMenuNameProjection).skip(offset).limit(limit).to_list()
    return [{"id": str(item.id), "name": item.name} for item in menu_items]

@router.post('/{restaurant_id}')
async def get_menu(restaurant_id: str, offset: int = 0, limit: int = 5, filters: MenuFilterSchema = Body(...), user = Depends(getCurrentUserId)):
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
            '$in': [DBRef('menu_categories', PydanticObjectId(cat_id)) for cat_id in filters.selected_categories]
        }
        
    if filters.spice_levels:
        search_criteria['spice_level'] = {'$in': [s.value for s in filters.spice_levels]}
        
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
    
    menu_items_raw = await MenuItem.find(search_criteria).skip(offset).limit(limit).to_list()
    count = await MenuItem.find(search_criteria).count()
    menu_items = [{
        "id": str(item.id),
        "name": item.name,
        "description": item.description,
        "price": item.min_price,
        "images": item.images,
        "restaurant_id": str(item.restaurant.ref.id),
        "category_id": str(item.category.ref.id),
        "is_veg": item.is_veg,
        "is_contains_egg": item.is_contains_egg,
        "spice_level": item.spice_level,
        "is_available": item.is_available,
        "variants": len(item.variants)
    } for item in menu_items_raw]
    return {"menu_items": menu_items, "count": count}
    
@router.get('/menu/{item_id}')
async def get_menu_item(item_id: str):
    menu_item = await MenuItem.get(PydanticObjectId(item_id))
    if not menu_item:
        return NotFoundError('Menu item not found.')
    return menu_item

@router.get('/global-menu')
async def get_global_menu(offset: int = 0, limit: int = 10, user = Depends(getCurrentUserId)):
    print(f"User: {user}")
    if not user or ('store_manager' not in user['roles'] and 'seller' not in user['roles']):
        return UnauthorizedError('Authentication required to access global menu.')

    user_ref = DBRef('users', PydanticObjectId(user['id']))
    if 'store_manager' in user['roles']:
        restaurant_ids = await get_staff_store_ids(user['id'], Role.STORE_MANAGER, StoreType.RESTAURANT)
        restaurant = await Restaurant.get(restaurant_ids[0]) if restaurant_ids else None
        global_menu = []

        if not restaurant:
            return NotFoundError('Restaurant not found for the current user.')
        owner_id = restaurant.owner.ref.id
        if restaurant.business_type == 'franchise' or restaurant.business_type == 'external_merchant':
            global_menu = await GlobalMenu.find(GlobalMenu.owner == DBRef('users', owner_id)).skip(offset).limit(limit).to_list()
        else:
            global_menu = await GlobalCatalog.find().skip(offset).limit(limit).to_list() 
        if not global_menu:
            return NotFoundError('Global menu not found for the current user.')
        
    elif 'seller' in user['roles']:
        global_menu = await GlobalMenu.find(GlobalMenu.owner == user_ref).skip(offset).limit(limit).to_list()
        if not global_menu:
            return NotFoundError('Global menu not found for the current user.')
    else:
        return UnauthorizedError('User does not have access to global menu.')
    
    return global_menu

@router.get('/global-menu/{item_id}')
async def get_global_menu_item(item_id: str, user = Depends(getCurrentUserId)):
    if not user or 'store_manager' not in user['roles']:
        return UnauthorizedError('Authentication required to access global menu.')

    owner_ref = await _get_global_menu_owner_ref(user)
    if not owner_ref:
        return NotFoundError('Restaurant not found for the current user.')

    menu_item = await GlobalMenu.find_one(
        GlobalMenu.id == PydanticObjectId(item_id),
        GlobalMenu.owner == owner_ref
    )
    if not menu_item:
        return NotFoundError('Global menu item not found.')
    return menu_item

@router.get('/create-menu-item-embeddings')
async def create_menu_item_embeddings_api():
    print('---------------------------------------Creating menu item embeddings--------------------------')
    await create_menu_item_embeddings()
    print('---------------------------------------Completed menu item embeddings-------------------------')
    return