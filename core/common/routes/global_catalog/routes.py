from beanie import PydanticObjectId
from fastapi import APIRouter, Query, Depends
from ...models.globals import GlobalCatalog
from ...models.auth import Role
from ...schemas.catalog import GlobalCatalog as GlobalCatalogSchema
from ....food.models.menu import MenuCategories
from ....services.auth_dependencies import require_role
from bson import DBRef

router = APIRouter(tags=['Global Catalog Operations'])
@router.get("/global-catalog-names/{type}")
async def get_global_catalog(type: str, skip: int = Query(0, ge=0), limit: int = Query(20, ge=1)):
    items = await GlobalCatalog.find(GlobalCatalog.type == type).skip(skip).limit(limit).to_list()
    items = [item.name for item in items]
    return items

@router.get("/global-catalog/{type}")
async def get_global_catalog(type: str, skip: int = Query(0, ge=0), limit: int = Query(20, ge=1)):
    items = await GlobalCatalog.find(GlobalCatalog.type == type).skip(skip).limit(limit).to_list()
    total_count = await GlobalCatalog.find(GlobalCatalog.type == type).count()
    return {"items": items, "total_count": total_count}

@router.post("/global-catalog")
async def create_global_catalog(item: GlobalCatalogSchema, user=Depends(require_role(Role.SUPER_ADMIN))):
    new_item = GlobalCatalog(
        name=item.name,
        description=item.description,
        category= DBRef(collection="menu_categories", id=item.category),
        is_veg=item.is_veg,
        is_contains_egg=item.is_contains_egg,
        spice_level=item.spice_level,
        images=item.images,
        tax_rate=item.tax_rate,
        type="food"
    )
    await new_item.insert()
    return new_item

@router.put("/global-catalog/{item_id}")
async def update_global_catalog(item_id: str, item: GlobalCatalogSchema, user=Depends(require_role(Role.SUPER_ADMIN))):
    updated_item = await GlobalCatalog.find_one(GlobalCatalog.id == PydanticObjectId(item_id))
    if not updated_item:
        return {"error": "Item not found"}
    category = await MenuCategories.find_one(MenuCategories.id == PydanticObjectId(item.category))
    if not category:
        return {"error": "Category not found"}
    updated_item.name = item.name
    updated_item.description = item.description 
    updated_item.category = category
    updated_item.is_veg = item.is_veg
    updated_item.is_contains_egg = item.is_contains_egg
    updated_item.spice_level = item.spice_level
    updated_item.images = item.images
    updated_item.tax_rate = item.tax_rate
    updated_item.type = "food"
    await updated_item.save()
    return updated_item

@router.delete("/global-catalog/{item_id}")
async def delete_global_catalog(item_id: str, user=Depends(require_role(Role.SUPER_ADMIN))):
    item = await GlobalCatalog.find_one(GlobalCatalog.id == PydanticObjectId(item_id))
    if not item:
        return {"error": "Item not found"}
    await item.soft_delete(by=PydanticObjectId(user['id']))
    return {"message": "Item deleted successfully"}