from fastapi import APIRouter, Depends, Body
from ...models.menu import MenuCategories
from ....common.models.auth import Role
from ....services.audit import log_admin_action
from ....services.auth_dependencies import require_role
from pydantic import BaseModel

router = APIRouter(prefix='/menu_categories', tags=['Food Categories'])
class CategoryCreatePayload(BaseModel):
    name: str
@router.post('/add')
async def create_new_category(
    payload: CategoryCreatePayload = Body(...),
    user=Depends(require_role(Role.SUPER_ADMIN, message="Only super admins can create menu categories")),
):
    new_category = MenuCategories(name=payload.name)
    await new_category.save()

    await log_admin_action(
        user, action="menu_category.create", entity_type="menu_category", entity_id=new_category.id,
        description=f"Created global menu category '{new_category.name}'"
    )

    return {'status': 'Category created', 'category_id': str(new_category.id)}


