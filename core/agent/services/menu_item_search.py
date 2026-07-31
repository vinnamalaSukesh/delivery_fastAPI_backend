from beanie.operators import In
from qdrant_client.models import Filter, FieldCondition, MatchValue, MatchAny

from ...food.models.menu import MenuItem
from ...common.models.globals import Config
from .restaurant_search import find_nearby_restaurant_ids

MENU_ITEM_COLLECTION = "menu_items"


async def search_menu_items(
    lat: float,
    long: float,
    radius_km: float | None,
    is_veg: bool | None,
    is_contains_egg: bool | None,
    spice_level: str | None,
    query_text: str | None,
    limit: int,
    vector_db,
    embedding_model,
) -> str:
    config = await Config.get_instance()
    radius_km = radius_km or config.max_delivery_distance_km

    nearby_restaurants = await find_nearby_restaurant_ids(lat, long, radius_km, is_veg)
    if not nearby_restaurants:
        return "No restaurants found nearby."

    restaurant_by_id = {r.id: r for r in nearby_restaurants}
    restaurant_ids = list(restaurant_by_id.keys())

    if query_text:
        items = await _semantic_search(
            restaurant_ids, is_veg, is_contains_egg, spice_level, query_text, limit, vector_db, embedding_model
        )
    else:
        items = await _structural_search(restaurant_ids, is_veg, is_contains_egg, spice_level, limit)

    return format_menu_item_results(items, restaurant_by_id)


async def _semantic_search(
    restaurant_ids, is_veg, is_contains_egg, spice_level, query_text, limit, vector_db, embedding_model
) -> list[MenuItem]:
    query_vector = list(embedding_model.embed([query_text]))[0].tolist()

    must = [
        FieldCondition(key="restaurant_id", match=MatchAny(any=[str(rid) for rid in restaurant_ids])),
        FieldCondition(key="is_available", match=MatchValue(value=True)),
    ]
    if is_veg is not None:
        must.append(FieldCondition(key="is_veg", match=MatchValue(value=is_veg)))
    if is_contains_egg is not None:
        must.append(FieldCondition(key="is_contains_egg", match=MatchValue(value=is_contains_egg)))
    if spice_level is not None:
        must.append(FieldCondition(key="spice_level", match=MatchValue(value=spice_level)))

    response = await vector_db.query_points(
        collection_name=MENU_ITEM_COLLECTION,
        query=query_vector,
        query_filter=Filter(must=must),
        limit=limit * 3,
    )

    ids = [point.payload["_id"] for point in response.points]
    if not ids:
        return []

    items = await MenuItem.find_many(In(MenuItem.id, ids)).to_list()
    items_by_id = {str(item.id): item for item in items}

    ordered = []
    for point_id in ids:
        item = items_by_id.get(point_id)
        if item and item.is_available and item.has_any_variant_in_stock:
            ordered.append(item)
    return ordered[:limit]


async def _structural_search(restaurant_ids, is_veg, is_contains_egg, spice_level, limit) -> list[MenuItem]:
    mongo_filter = {"restaurant.$id": {"$in": restaurant_ids}, "is_available": True}
    if is_veg is not None:
        mongo_filter["is_veg"] = is_veg
    if is_contains_egg is not None:
        mongo_filter["is_contains_egg"] = is_contains_egg
    if spice_level is not None:
        mongo_filter["spice_level"] = spice_level

    return await MenuItem.find(mongo_filter).sort("-rating").limit(limit).to_list()


def format_menu_item_results(items: list[MenuItem], restaurant_by_id: dict) -> str:
    if not items:
        return "No menu items found matching that search."

    lines = []
    for item in items:
        restaurant = restaurant_by_id.get(item.restaurant.ref.id)
        restaurant_name = restaurant.name if restaurant else str(item.restaurant.ref.id)
        lines.append(
            f"id: {item.id} | name: {item.name} | restaurant: {restaurant_name} | "
            f"price: {item.min_price} | spice_level: {item.spice_level.value} | "
            f"is_veg: {item.is_veg} | is_contains_egg: {item.is_contains_egg}"
        )
    return "\n".join(lines)