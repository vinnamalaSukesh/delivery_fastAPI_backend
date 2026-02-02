from beanie import PydanticObjectId
from fastapi import APIRouter, Depends, Body
from ...schemas.menu import AddMenuItemSchema, MenuItemVariant, SpiceLevel, MenuAddonGroup, MenuAddon
from ....services.jwt import getCurrentUserId
from ....services.http import UnauthorizedError, NotFoundError
from ...models.restaurant import RestaurantUserLinks
from ...models.menu import MenuItem, MenuCategories, MenuItemVariant
from bson import DBRef
from pydantic import BaseModel

router = APIRouter(prefix="/menu", tags=["menu"])
@router.post('/{store_id}/add')
async def add_menu_item(store_id: str = '', user = Depends(getCurrentUserId), item: AddMenuItemSchema = Body(...)):
    if not user or 'seller' not in user['roles']:
        return UnauthorizedError('User not authorized to add menu items.')
    
    store = await RestaurantUserLinks.find_one(RestaurantUserLinks.store == DBRef('Store', PydanticObjectId(store_id)))
    if not store:
        return NotFoundError('Store not found.')
    menu_category = await MenuCategories.get(PydanticObjectId(item.category))

    menu_item = MenuItem(
        store=store.store,
        name=item.name,
        description=item.description,
        category=menu_category,
        is_veg=item.is_veg,
        is_contains_egg=item.is_contains_egg,
        spice_level=item.spice_level,
        images=item.images,
        is_available=item.is_available,
        tax_rate=item.tax_rate
    )
    await menu_item.insert()
    print(f'Inserted Menu Item ID: {menu_item.id}')

    for variant in item.variants:
        addon_groups = []
        for group in variant.addon_groups:
            addons = []
            for addon in group.addons:
                addon_obj = MenuAddon(
                    name=addon.name,
                    price=addon.price,
                    is_veg=addon.is_veg,
                    is_contains_egg=addon.is_contains_egg
                )
                addons.append(addon_obj)
                
            addon_group = MenuAddonGroup(
                name=group.name,
                min=group.min,
                max=group.max,
                addons=addons
            )
            addon_groups.append(addon_group.model_dump()) 
            
        variant = MenuItemVariant(
            menu_item=menu_item,
            name=variant.name,
            price=variant.price,
            discount_price=variant.discount_price,
            calories=variant.calories,
            preparation_time=variant.preparation_time,
            in_stock=variant.in_stock,
            addon_groups=addon_groups
        )
        await variant.insert()
        print(f'Inserted variant ID: {variant.id}')

    return {"message": "Menu item added successfully", "menu_item_id": str(menu_item.id)}

@router.put('/{item_id}')
async def update_menu_item(item_id: str = '', user = Depends(getCurrentUserId), item: AddMenuItemSchema = Body(...)):
    if not user or 'seller' not in user['roles']:
        return UnauthorizedError('User not authorized to update menu items.')
    
    menu_item = await MenuItem.get(PydanticObjectId(item_id))
    if not menu_item:
        return NotFoundError('Menu item not found.')

    menu_category = await MenuCategories.get(PydanticObjectId(item.category))

    menu_item.name = item.name
    menu_item.description = item.description
    menu_item.category = menu_category
    menu_item.is_veg = item.is_veg
    menu_item.is_contains_egg = item.is_contains_egg
    menu_item.spice_level = item.spice_level
    menu_item.images = item.images
    menu_item.is_available = item.is_available
    menu_item.tax_rate = item.tax_rate
    await menu_item.save()

    return {"message": "Menu item updated successfully", "menu_item_id": str(menu_item.id)}
