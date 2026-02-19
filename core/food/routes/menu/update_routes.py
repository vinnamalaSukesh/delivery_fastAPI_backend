from beanie import PydanticObjectId
from fastapi import APIRouter, Depends, Body, Path
from core.food.models.restaurant import Restaurant
from ...schemas.menu import AddMenuItemSchema, MenuItemVariant, SpiceLevel, MenuAddonGroup, MenuAddon, updateMenuItemSchema
from ....services.jwt import getCurrentUserId
from ....services.http import UnauthorizedError, NotFoundError
from ...models.restaurant import Restaurant
from ...models.menu import MenuItem, MenuCategories, MenuItemVariant, GlobalMenu
from bson import DBRef
from pydantic import BaseModel

router = APIRouter(prefix="/menu", tags=["menu"])
@router.post('/{restaurant_id}/add')
async def add_menu_item(restaurant_id: str = '', user = Depends(getCurrentUserId), item: AddMenuItemSchema = Body(...)):
    if not user or 'seller' not in user['roles']:
        return UnauthorizedError('User not authorized to add menu items.')
    
    restaurant = await Restaurant.find_one({'_id': PydanticObjectId(restaurant_id), 'owner': DBRef('users', PydanticObjectId(user['id']))})
    if not restaurant: 
        return NotFoundError('Restaurant not found.')
    menu_category = await MenuCategories.get(PydanticObjectId(item.category))
    global_menu = None

    if isinstance(item.global_menu, PydanticObjectId):
        global_menu = await MenuItem.get(PydanticObjectId(item.global_menu))
        if not global_menu:
            return NotFoundError('Global menu item not found.')
    else:
        global_menu = await GlobalMenu(
            owner=DBRef('users', PydanticObjectId(user['id'])),
            name=item.name,
            description=item.description,
            category=menu_category,
            is_veg=item.is_veg,
            is_contains_egg=item.is_contains_egg,
            spice_level=item.spice_level,
            images=item.images,
            tax_rate=item.tax_rate
        ).insert()

    if not global_menu:
        return NotFoundError('Global menu item not found.')
    
    variants = []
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
                addons.append(addon_obj.model_dump())
            
            addon_group = MenuAddonGroup(
                name=group.name,
                min=group.min,
                max=group.max,
                addons=addons
            )
            addon_groups.append(addon_group.model_dump())

        variant = MenuItemVariant(
            name=variant.name,
            price=variant.price,
            discount_price=variant.discount_price,
            calories=variant.calories,
            preparation_time=variant.preparation_time,
            in_stock=variant.in_stock,
            addon_groups=addon_groups
        )
        variants.append(variant)
    if not variants:
        return {"message": "At least one variant is required to add a menu item."}
    
    menu_item = MenuItem(
        restaurant=restaurant,
        name=global_menu.name,
        description=global_menu.description,
        category=menu_category,
        is_veg=global_menu.is_veg,
        is_contains_egg=global_menu.is_contains_egg,
        spice_level=global_menu.spice_level,
        variants=variants,
        min_price= min([v.discount_price for v in variants]) if variants else 0,
        max_price= max([v.discount_price for v in variants]) if variants else 0,
        images=global_menu.images,
        is_available= any((v.in_stock for v in variants)),
        tax_rate=global_menu.tax_rate,
        has_any_variant_in_stock= any((v.in_stock for v in variants))
    )
    await menu_item.insert()
    return {"message": "Menu item added successfully", "menu_item_id": str(menu_item.id)}

@router.put('/{item_id}')
async def update_menu_item(item_id: str = Path(...), user = Depends(getCurrentUserId), item: updateMenuItemSchema = Body(...)):
    if not user or 'seller' not in user['roles']:
        return UnauthorizedError('User not authorized to update menu items.')
    
    menu_item = await MenuItem.get(PydanticObjectId(item_id))
    if not menu_item:
        return NotFoundError('Menu item not found.')

    restaurant = await Restaurant.get(PydanticObjectId(menu_item.restaurant.ref.id))
    if restaurant.owner.ref.id != PydanticObjectId(user['id']):
        return UnauthorizedError('User not authorized to update this menu item.')
    if item.name is not None:
        menu_item.name = item.name
    if item.description is not None:
        menu_item.description = item.description
    if item.category is not None:
        menu_category = await MenuCategories.get(PydanticObjectId(item.category))
        if not menu_category:
            return NotFoundError('Menu category not found.')
        menu_item.category = menu_category
    if item.is_veg is not None:
        menu_item.is_veg = item.is_veg
    if item.is_contains_egg is not None:
        menu_item.is_contains_egg = item.is_contains_egg
    if item.spice_level is not None:
        menu_item.spice_level = item.spice_level
    if item.images is not None:
        menu_item.images = item.images
    if item.is_available is not None:
        menu_item.is_available = item.is_available
    if item.tax_rate is not None:
        menu_item.tax_rate = item.tax_rate
    if item.variants is not None:
        variants = []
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
                    addons.append(addon_obj.model_dump())
                
                addon_group = MenuAddonGroup(
                    name=group.name,
                    min=group.min,
                    max=group.max,
                    addons=addons
                )
                addon_groups.append(addon_group.model_dump())

            variant = MenuItemVariant(
                name=variant.name,
                price=variant.price,
                discount_price=variant.discount_price,
                calories=variant.calories,
                preparation_time=variant.preparation_time,
                in_stock=variant.in_stock,
                addon_groups=addon_groups
            )
            variants.append(variant.model_dump())
        menu_item.variants = variants
        menu_item.min_price = min([v.discount_price for v in variants]) if variants else 0
        menu_item.max_price = max([v.discount_price for v in variants]) if variants else 0
        menu_item.has_any_variant_in_stock = any((v.in_stock for v in variants))
    await menu_item.save()

    return {"message": "Menu item updated successfully", "menu_item_id": str(menu_item.id)}

