from beanie import PydanticObjectId
from fastapi import APIRouter, Depends, Body, Path
from core.food.models.restaurant import Restaurant
from ...schemas.menu import AddMenuItemSchema, MenuItemVariant, SpiceLevel, MenuAddonGroup, MenuAddon, updateMenuItemSchema, UpdateGlobalMenuItemSchema
from ....common.models.globals import GlobalCatalog
from ....services.http import UnauthorizedError, NotFoundError
from ...models.restaurant import Restaurant
from ...models.menu import MenuItem, MenuCategories, MenuItemVariant, GlobalMenu
from bson import DBRef
from ....common.models.staff import StoreType
from ....services.staff import is_store_staff
from ....common.models.auth import Role
from ....services.auth_dependencies import require_role

router = APIRouter(prefix="/menu", tags=["menu"])
@router.post('/{restaurant_id}/add')
async def add_menu_item(
    restaurant_id: str = '',
    user = Depends(require_role(Role.STORE_MANAGER, message="User not authorized to add menu items.")),
    item: AddMenuItemSchema = Body(...),
):
    restaurant = await Restaurant.get(PydanticObjectId(restaurant_id))
    if not restaurant or not await is_store_staff(user['id'], restaurant.id, StoreType.RESTAURANT, roles=[Role.STORE_MANAGER]):
        return NotFoundError('Restaurant not found.')
    menu_category = await MenuCategories.get(PydanticObjectId(item.category))
    global_menu = await GlobalMenu.get_active(PydanticObjectId(item.global_menu)) if item.global_menu else None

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
        available_days=item.available_days if item.available_days else [],
        available_times=item.available_times if item.available_times else [],
        min_price= min([v.discount_price for v in variants]) if variants else 0,
        max_price= max([v.discount_price for v in variants]) if variants else 0,
        images=item.images if item.images else [],
        is_available= any((v.in_stock for v in variants)),
        tax_rate=global_menu.tax_rate,
        has_any_variant_in_stock= any((v.in_stock for v in variants))
    )
    await menu_item.insert()
    return {"message": "Menu item added successfully", "menu_item_id": str(menu_item.id)}

@router.put('/{item_id}')
async def update_menu_item(
    item_id: str = Path(...),
    user = Depends(require_role(Role.STORE_MANAGER, message="User not authorized to update menu items.")),
    item: updateMenuItemSchema = Body(...),
):
    menu_item = await MenuItem.get_active(PydanticObjectId(item_id))
    if not menu_item:
        return NotFoundError('Menu item not found.')

    restaurant_id = PydanticObjectId(menu_item.restaurant.ref.id)
    if not await is_store_staff(user['id'], restaurant_id, StoreType.RESTAURANT, roles=[Role.STORE_MANAGER]):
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
            variants.append(variant)
        menu_item.variants = variants
        menu_item.min_price = min([v.discount_price for v in variants]) if variants else 0
        menu_item.max_price = max([v.discount_price for v in variants]) if variants else 0
        menu_item.has_any_variant_in_stock = any((v.in_stock for v in variants))
    await menu_item.save()

    return {"message": "Menu item updated successfully", "menu_item_id": str(menu_item.id)}

@router.delete('/{item_id}')
async def delete_menu_item(item_id: str = Path(...), user = Depends(require_role(Role.STORE_MANAGER, message="User not authorized to delete menu items."))):
    menu_item = await MenuItem.get_active(PydanticObjectId(item_id))
    if not menu_item:
        return NotFoundError('Menu item not found.')

    restaurant_id = PydanticObjectId(menu_item.restaurant.ref.id)
    if not await is_store_staff(user['id'], restaurant_id, StoreType.RESTAURANT, roles=[Role.STORE_MANAGER]):
        return UnauthorizedError('User not authorized to delete this menu item.')

    # Soft delete: past orders and reviews still reference this item.
    await menu_item.soft_delete(by=PydanticObjectId(user['id']))
    return {"message": "Menu item deleted successfully", "menu_item_id": str(item_id)}

@router.post('/global-menu/new-item')
async def add_global_menu_item(
    user = Depends(require_role(Role.SELLER, message="User not authorized to add global menu items.")),
    item: UpdateGlobalMenuItemSchema = Body(...),
):
    category = await MenuCategories.get(PydanticObjectId(item.category))
    if not category:
        return NotFoundError('Menu category not found.')

    global_menu_item = await GlobalMenu(
        owner=DBRef('users', PydanticObjectId(user['id'])),
        name=item.name,
        description=item.description,
        category=category,
        is_veg=item.is_veg,
        is_contains_egg=item.is_contains_egg,
        spice_level=item.spice_level,
        tax_rate=item.tax_rate
    ).insert()

    return {"message": "Global menu item added successfully", "global_menu_id": str(global_menu_item.id)}

@router.post('/global-menu/bulk-add')
async def add_global_menu_bulk(
    user = Depends(require_role(Role.SELLER, message="User not authorized to add global menu items.")),
    items: list[str] = Body(...),
):
    added_items = []
    for item_id in items:
        menu_item = await GlobalCatalog.get_active(PydanticObjectId(item_id))
        if not menu_item:
            continue
        
        global_menu_item = await GlobalMenu(
            owner=DBRef('users', PydanticObjectId(user['id'])),
            name=menu_item.name,
            description=menu_item.description,
            category=menu_item.category,
            is_veg=menu_item.is_veg,
            is_contains_egg=menu_item.is_contains_egg,
            spice_level=menu_item.spice_level,
            tax_rate=menu_item.tax_rate
        ).insert()
        added_items.append(str(global_menu_item.id))

    return {"message": "Global menu items added successfully", "added_global_menu_ids": added_items}

@router.put('/global-menu/{global_menu_id}')
async def update_global_menu_item(
    user = Depends(require_role(Role.SELLER, message="User not authorized to update global menu items.")),
    global_menu_id: str = Path(...),
    item: UpdateGlobalMenuItemSchema = Body(...),
):
    global_menu_item = await GlobalMenu.get_active(PydanticObjectId(global_menu_id))
    if not global_menu_item:
        return NotFoundError('Global menu item not found.')

    if global_menu_item.owner.ref.id != PydanticObjectId(user['id']):
        return UnauthorizedError('User not authorized to update this global menu item.')

    global_menu_item.name = item.name
    global_menu_item.description = item.description
    category = await MenuCategories.get(PydanticObjectId(item.category))
    if not category:
        return NotFoundError('Menu category not found.')
    global_menu_item.category = category
    global_menu_item.is_veg = item.is_veg
    global_menu_item.is_contains_egg = item.is_contains_egg
    global_menu_item.spice_level = item.spice_level
    global_menu_item.tax_rate = item.tax_rate

    await global_menu_item.save()
    return {"message": "Global menu item updated successfully", "global_menu_id": str(global_menu_item.id)}

@router.delete('/global-menu/{global_menu_id}')
async def delete_global_menu_item(
    user = Depends(require_role(Role.SELLER, message="User not authorized to delete global menu items.")),
    global_menu_id: str = Path(...),
):
    global_menu_item = await GlobalMenu.get_active(PydanticObjectId(global_menu_id))
    if not global_menu_item:
        return NotFoundError('Global menu item not found.')

    if global_menu_item.owner.ref.id != PydanticObjectId(user['id']):
        return UnauthorizedError('User not authorized to delete this global menu item.')

    # Soft delete: menu items created from this global item still link to it.
    await global_menu_item.soft_delete(by=PydanticObjectId(user['id']))
    return {"message": "Global menu item deleted successfully", "global_menu_id": str(global_menu_id)}