from fastapi import APIRouter
from ...models.auth import User, Region
from beanie.operators import In
from bson import DBRef
from beanie import PydanticObjectId
from ....agent.services.create_embeddings import clear_vector_db, create_restaurant_embeddings, create_menu_item_embeddings
from ....agent.services.seed_mock_data import seed_mock_delivery_data

router = APIRouter()

@router.get('/seed-mock-data')
async def seed_mock_data_api():
    result = await seed_mock_delivery_data()
    return {"message": "Mock delivery data seeded successfully", **result}

@router.get('/create-embeddings')
async def create_embeddings_api():
    print('---------------------------------------Creating embeddings--------------------------')
    await create_restaurant_embeddings()
    await create_menu_item_embeddings()
    print('---------------------------------------Completed embeddings-------------------------')
    return {"message": "Embeddings created successfully"}

@router.get('/delete-embeddings')
async def delete_embeddings_api():
    await clear_vector_db()
    return {"message": "Embeddings deleted successfully"}
@router.get('/admins')
async def get_admins():
    admins = await User.find_many(In(User.roles, ['admin'])).to_list()
    admin_list = [{"id": str(admin.id), "name": admin.name, "phone": admin.phone, "email": admin.email} for admin in admins]
    return admin_list

@router.get('/regions')
async def get_regions():
    regions = await Region.find_all().to_list()
    region_list = [{"id": str(region.id), "name": region.name, "code": region.code, "h3_indices": region.h3_indices, "resolution": region.resolution, "admins": region.admins, "is_active": region.is_active} for region in regions]
    for region in region_list:
        admin_names = []
        for admin_id in region['admins']:
            admin_user = await User.find_one(User.id == PydanticObjectId(admin_id))
            if admin_user:
                admin_names.append(admin_user.name)
        region['admins'] = admin_names
    return region_list

@router.get('/regions/{admin_id}')
async def get_regions_by_admin(admin_id: str):
    regions = await Region.find_many(In(Region.admins, [admin_id])).to_list()
    region_list = [{"id": str(region.id), "name": region.name, "code": region.code, "h3_indices": region.h3_indices, "resolution": region.resolution, "admins": region.admins, "is_active": region.is_active} for region in regions]
    for region in region_list:
        admin_names = []
        for admin_id_str in region['admins']:
            admin_user = await User.find_one(User.id == PydanticObjectId(admin_id_str))
            if admin_user:
                admin_names.append(admin_user.name)
        region['admins'] = admin_names
    return region_list