from fastapi import APIRouter, Depends
from ...models.menu import MenuCategories
from ....services.jwt import getCurrentUserId
from ....services.http import UnauthorizedError

router = APIRouter(prefix='/menu_categories', tags=['Food Categories'])
@router.get('/')
async def get_all_categories():
    categories = await MenuCategories.find().to_list()
    print(f'Fetched categories: {categories}')
    return categories