from fastapi import APIRouter, Depends, Body
from ...models.menu import MenuCategories
from ....services.jwt import getCurrentUserId
from ....services.http import UnauthorizedError
from pydantic import BaseModel

router = APIRouter(prefix='/menu_categories', tags=['Food Categories'])
class CategoryCreatePayload(BaseModel):
    name: str
@router.post('/add')
async def create_new_category(payload: CategoryCreatePayload = Body(...), user=Depends(getCurrentUserId)):
    print(f'Creating new category with payload: {payload}')
    if not user or 'seller' not in user['roles']:
        return UnauthorizedError('User not authorized to create categories')
    new_category = MenuCategories(name=payload.name)
    await new_category.save()
    return {'status': 'Category created', 'category_id': str(new_category.id)}


