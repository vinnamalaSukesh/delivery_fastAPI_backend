import uuid
from pathlib import Path
from fastapi import APIRouter, Request
from qdrant_client.models import Distance, VectorParams, PointStruct
from ...food.models.restaurant import Restaurant
from ...food.models.menu import MenuItem
from ...services.vectorDB import get_vector_client
from ...services.embeddings_model import get_text_embeddings_model
from langchain_core.documents import Document

router = APIRouter(prefix="/embeddings", tags=["Embeddings"])

RESTAURANT_COLLECTION = "restaurants"
MENU_ITEM_COLLECTION = "menu_items"
POLICIES_COLLECTION = "policies"

DOCS_DIR = Path(__file__).resolve().parent.parent / "docs"

def format_menu_item_for_embedding(item: MenuItem, restaurant_name: str = "") -> str:
    """Combines MenuItem attributes into a searchable textual document."""

    # Extract variant & pricing info
    variant_details = []
    for v in item.variants:
        variant_details.append(f"{v.name} (Price: ₹{v.price})")
    variants_str = ", ".join(variant_details) if variant_details else f"Price: ₹{item.min_price}"

    # Dietary tags
    dietary = "Pure Veg" if item.is_veg else ("Contains Egg" if item.is_contains_egg else "Non-Veg")

    category_name = item.category.name if item.category else ""

    text = (
        f"Item Name: {item.name}\n"
        f"Category: {category_name}\n"
        f"Restaurant: {restaurant_name}\n"
        f"Description: {item.description}\n"
        f"Dietary Info: {dietary}\n"
        f"Spice Level: {item.spice_level.value}\n"
        f"Variants & Options: {variants_str}\n"
        f"Rating: {item.rating} ({item.review_count} reviews)"
    )
    return text.strip()


def format_restaurant_for_embedding(restaurant: Restaurant) -> str:
    """Combines Restaurant attributes into a searchable textual document."""
    cuisines = ", ".join(restaurant.cuisine_types)
    veg_type = "Pure Vegetarian Restaurant" if restaurant.is_pure_veg else "Serves both Veg & Non-Veg"
    tags = ", ".join(restaurant.search_tags)

    text = (
        f"Restaurant Name: {restaurant.name}\n"
        f"Description: {restaurant.description}\n"
        f"Cuisines Offered: {cuisines}\n"
        f"Dietary Type: {veg_type}\n"
        f"City: {restaurant.city}, {restaurant.state}\n"
        f"Search Tags: {tags}\n"
        f"Pricing for Two: ₹{restaurant.pricing_for_two}\n"
        f"Average Prep Time: {restaurant.average_prep_time} mins"
    )
    return text.strip()

async def format_policy_embeddings():
    with open(DOCS_DIR / "delivery_shipping_policy.md") as f:
        delivery_shipping_policy = f.read()
        delivery_embedding = Document(
            id="delivery_shipping_policy",
            page_content=delivery_shipping_policy,
            metadata={"type": "policy", "name": "Delivery & Shipping Policy"}
        )
    with open(DOCS_DIR / "return_refund_policy.md") as f:
        return_refund_policy = f.read()
        return_refund_embedding = Document(
            id="return_refund_policy",
            page_content=return_refund_policy,
            metadata={"type": "policy", "name": "Return & Refund Policy"}
        )
    with open(DOCS_DIR / "order_cancellation_policy.md") as f:
        order_cancellation_policy = f.read()
        order_cancellation_embedding = Document(
            id="order_cancellation_policy",
            page_content=order_cancellation_policy,
            metadata={"type": "policy", "name": "Order Cancellation Policy"}
        )
    return [delivery_embedding, return_refund_embedding, order_cancellation_embedding]

def mongo_id_to_point_id(mongo_id: str) -> str:
    """Qdrant point IDs must be an unsigned int or a UUID - Mongo's ObjectId hex string is neither,
    so we deterministically derive a UUID from it (same mongo_id always maps to the same point)."""
    return str(uuid.uuid5(uuid.NAMESPACE_OID, mongo_id))


async def ensure_collection(client, name: str, vector_size: int):
    if not await client.collection_exists(name):
        await client.create_collection(
            collection_name=name,
            vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
        )


@router.get("/create")
async def create_embeddings(request: Request):
    client = get_vector_client()
    embeddings_model = get_text_embeddings_model()

    restaurants = await Restaurant.find_all().to_list()
    restaurant_id_name_map = {str(r.id): r.name for r in restaurants}
    menu_items = await MenuItem.find(MenuItem.is_available == True, fetch_links=True).to_list()

    restaurant_docs = [
        Document(
            id=str(r.id),
            page_content=format_restaurant_for_embedding(r),
            metadata={"type": "restaurant", "mongo_id": str(r.id), "name": r.name}
        )
        for r in restaurants
    ]

    menu_item_docs = [
        Document(
            id=str(item.id),
            page_content=format_menu_item_for_embedding(item, restaurant_id_name_map.get(str(item.restaurant.id), "")),
            metadata={
                "type": "menu_item",
                "mongo_id": str(item.id),
                "name": item.name,
                "restaurant_id": str(item.restaurant.id),
                "category": item.category.name if item.category else "",
            }
        )
        for item in menu_items
    ]

    policy_docs = await format_policy_embeddings()

    restaurants_indexed = 0
    if restaurant_docs:
        vectors = await embeddings_model.aembed_documents([d.page_content for d in restaurant_docs])
        await ensure_collection(client, RESTAURANT_COLLECTION, len(vectors[0]))
        await client.upsert(
            collection_name=RESTAURANT_COLLECTION,
            points=[
                PointStruct(
                    id=mongo_id_to_point_id(doc.id),
                    vector=vector,
                    payload={"text": doc.page_content, **doc.metadata},
                )
                for doc, vector in zip(restaurant_docs, vectors)
            ],
        )
        restaurants_indexed = len(restaurant_docs)

    menu_items_indexed = 0
    if menu_item_docs:
        vectors = await embeddings_model.aembed_documents([d.page_content for d in menu_item_docs])
        await ensure_collection(client, MENU_ITEM_COLLECTION, len(vectors[0]))
        await client.upsert(
            collection_name=MENU_ITEM_COLLECTION,
            points=[
                PointStruct(
                    id=mongo_id_to_point_id(doc.id),
                    vector=vector,
                    payload={"text": doc.page_content, **doc.metadata},
                )
                for doc, vector in zip(menu_item_docs, vectors)
            ],
        )
        menu_items_indexed = len(menu_item_docs)

    policy_indexed = 0
    if policy_docs:
        vectors = await embeddings_model.aembed_documents([d.page_content for d in policy_docs])
        await ensure_collection(client, POLICIES_COLLECTION, len(vectors[0]))
        await client.upsert(
            collection_name=POLICIES_COLLECTION,
            points=[
                PointStruct(
                    id=mongo_id_to_point_id(doc.id),
                    vector=vector,
                    payload={"text": doc.page_content, "policy_id": doc.id, **doc.metadata},
                )
                for doc, vector in zip(policy_docs, vectors)
            ],
        )
        policy_indexed = len(policy_docs)

    return {"restaurants_indexed": restaurants_indexed, "menu_items_indexed": menu_items_indexed, "policies_indexed": policy_indexed}

@router.get("/delete")
async def clear_embeddings():
    client = get_vector_client()
    await client.delete_collection(RESTAURANT_COLLECTION)
    await client.delete_collection(MENU_ITEM_COLLECTION)
    await client.delete_collection(POLICIES_COLLECTION)
    return {"message": "All embeddings cleared from Qdrant."}

@router.get("/search/restaurants")
async def search_restaurants_endpoint(request: Request, query: str, limit: int = 5):
    client = get_vector_client()
    embeddings_model = get_text_embeddings_model()
    vector = await embeddings_model.aembed_query(query)
    results = await client.query_points(
        collection_name=RESTAURANT_COLLECTION,
        query=vector,
        limit=limit,
    )
    return [{"score": p.score, **p.payload} for p in results.points]


@router.get("/search/menu-items")
async def search_menu_items_endpoint(request: Request, query: str, limit: int = 5):
    client = get_vector_client()
    embeddings_model = get_text_embeddings_model()
    vector = await embeddings_model.aembed_query(query)
    results = await client.query_points(
        collection_name=MENU_ITEM_COLLECTION,
        query=vector,
        limit=limit,
    )
    return [{"score": p.score, **p.payload} for p in results.points]