import uuid
from pydantic import BaseModel
from qdrant_client.models import PointStruct, VectorParams, Distance
from ...food.models.restaurant import Restaurant
from ...food.models.menu import MenuItem
from ...common.models.globals import Config
from ...services.vector_db_service import get_vector_db_service
from .embedding_model import EMBEDDING_MODEL_NAME, EMBEDDING_DIM, get_embedding_model

RESTAURANT_COLLECTION = "restaurants"
MENU_ITEM_COLLECTION = "menu_items"

_embedding_model = get_embedding_model()

class RestaurantEmbeddings(BaseModel):
    name: str
    description: str
    search_tags: list[str]
    cuisine_types: list[str]
    is_pure_veg: bool
    city: str
    landmark: str

class MenuItemEmbeddings(BaseModel):
    name: str
    description: str
    restaurant_id: str
    category_id: str
    spice_level: int
    is_veg: bool
    is_contains_egg: bool
    #if use only text here how i am able to implement menu item image search  ex: if user uploads an image dont know the menu name and ask i want to order it

    #Metadata _id, restaurant (id, critical for filtering "items at this restaurant" or scoping search after a restaurant is picked), category id, min_price/max_price, is_available, has_any_variant_in_stock, rating, review_count.
    # MenuItem → skip:
    # full variants/addon_groups detail, tax_rate, available_days/available_times (freshness-sensitive, check live), images

async def create_restaurant_embeddings() -> None:
    #here connect to db and fetch restaurants and create embeddings for them
    restaurants = await Restaurant.find().to_list()
    texts = [
        f"""
        name: {rest.name}
        description: {rest.description}
        search_tags: {", ".join(rest.search_tags)}
        cuisine_types: {", ".join(rest.cuisine_types)}
        place: city: {rest.city} landmark: {rest.landmark}
        """
        for rest in restaurants
    ]
    vectors = list(_embedding_model.embed(texts))

    # testing only: build the client here directly instead of going through app.state,
    # since this isn't run inside a request lifecycle
    config = await Config.get_instance()
    client = get_vector_db_service(config).create_client()

    if not await client.collection_exists(RESTAURANT_COLLECTION):
        await client.create_collection(
            collection_name=RESTAURANT_COLLECTION,
            vectors_config=VectorParams(size=EMBEDDING_DIM, distance=Distance.COSINE),
        )

    points = [
        PointStruct(
            id=str(uuid.uuid5(uuid.NAMESPACE_OID, str(rest.id))),
            vector=vector.tolist(),
            payload={
                "_id": str(rest.id),
                "store_code": rest.store_code,
                "location_coordinates": {
                    "lat": rest.location_coordinates.lat,
                    "long": rest.location_coordinates.long,
                },
                "h3_index": rest.h3_index,
                "city": rest.city,
                "pincode": rest.pincode,
                "is_open": rest.is_open,
                "status": rest.status.value,
                "rating": rest.rating,
                "review_count": rest.review_count,
                "min_order_value": rest.min_order_value,
                "pricing_for_two": rest.pricing_for_two,
                "average_prep_time": rest.average_prep_time,
                "cover_image": rest.cover_image,
            },
        )
        for rest, vector in zip(restaurants, vectors)
    ]
    await client.upsert(collection_name=RESTAURANT_COLLECTION, points=points)
    await client.close()


async def create_menu_item_embeddings() -> None:
    #here connect to db and fetch menu items and create embeddings for them
    menu_items = await MenuItem.find().to_list()
    texts = [
        f"""
        name: {item.name}
        description: {item.description}
        spice_level: {item.spice_level.value}
        is_veg: {item.is_veg}
        is_contains_egg: {item.is_contains_egg}
        """
        for item in menu_items
    ]
    vectors = list(_embedding_model.embed(texts))

    # testing only: build the client here directly instead of going through app.state,
    # since this isn't run inside a request lifecycle
    config = await Config.get_instance()
    client = get_vector_db_service(config).create_client()

    if not await client.collection_exists(MENU_ITEM_COLLECTION):
        await client.create_collection(
            collection_name=MENU_ITEM_COLLECTION,
            vectors_config=VectorParams(size=EMBEDDING_DIM, distance=Distance.COSINE),
        )

    points = [
        PointStruct(
            id=str(uuid.uuid5(uuid.NAMESPACE_OID, str(item.id))),
            vector=vector.tolist(),
            payload={
                "_id": str(item.id),
                "restaurant_id": str(item.restaurant.ref.id),
                "category_id": str(item.category.ref.id),
                "min_price": item.min_price,
                "max_price": item.max_price,
                "is_available": item.is_available,
                "has_any_variant_in_stock": item.has_any_variant_in_stock,
                "rating": item.rating,
                "review_count": item.review_count,
                "is_veg": item.is_veg,
                "is_contains_egg": item.is_contains_egg,
                "spice_level": item.spice_level.value,
            },
        )
        for item, vector in zip(menu_items, vectors)
    ]
    await client.upsert(collection_name=MENU_ITEM_COLLECTION, points=points)
    await client.close()


async def clear_vector_db() -> None:
    config = await Config.get_instance()
    client = get_vector_db_service(config).create_client()

    for collection in (RESTAURANT_COLLECTION, MENU_ITEM_COLLECTION):
        if await client.collection_exists(collection):
            await client.delete_collection(collection)

    await client.close()
