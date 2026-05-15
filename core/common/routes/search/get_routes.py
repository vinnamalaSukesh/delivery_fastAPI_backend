from ....food.models.menu import MenuItem
from ....food.models.restaurant import Restaurant
from fastapi import APIRouter, Query
import re

router = APIRouter(prefix="/search", tags=["search"])

@router.get("/restaurants")
async def search(
    q: str = Query(""), 
    skip: int = 0,
    skip_res: int | None = Query(None),
    limit: int = 10,
    latitude: float = Query(...),
    longitude: float = Query(...)
):  
    effective_skip = skip_res if skip_res is not None else skip

    # Use $geoWithin for all queries (MongoDB doesn't allow $near with count/text search)
    filter = {
        "location_coordinates": {
            "$geoWithin": {
                "$centerSphere": [[longitude, latitude], 5000 / 6378100]  # 5km radius in radians
            }
        },
        "status": "approved"
    }
    
    q = q.strip()
    if q:
        escaped = re.escape(q)
        filter["$or"] = [
            {"name": {"$regex": escaped, "$options": "i"}},
            {"description": {"$regex": escaped, "$options": "i"}},
            {"cuisine_types": {"$regex": escaped, "$options": "i"}},
            {"search_tags": {"$regex": escaped, "$options": "i"}},
        ]
    
    restaurants_raw = await Restaurant.find(filter).sort("-rating").skip(effective_skip).limit(limit).to_list()
    count = await Restaurant.find(filter).count()

    restaurants = [{
        'restaurant_id': str(r.id),
        'name': r.name,
        'description': r.description,
        'contact_no': r.contact_no,
        'is_pure_veg': r.is_pure_veg,
        'full_address': r.full_address,
        'region_id': str(r.region.ref.id) if getattr(r, "region", None) and getattr(r.region, "ref", None) else None,
        'allow_table_booking': r.allow_table_booking,
        'allow_take_away': r.allow_take_away,
        'commision_rate': r.commission_rate,
        'location_coordinates': r.location_coordinates if r else None,
        'is_open': r.is_open,
        'status': r.status,
        'rating': r.rating,
        'review_count': r.review_count,
        'images': [r.cover_image],
    } for r in restaurants_raw]

    return {"restaurants": restaurants, "count": count}

@router.get('/menu-items')
async def get_menu_items(
    q: str = Query(""), 
    skip: int = 0,
    skip_items: int | None = Query(None),
    limit: int = 10,
    latitude: float = Query(...),
    longitude: float = Query(...)
):
    effective_skip = skip_items if skip_items is not None else skip

    nearby_res_docs = await Restaurant.find({
        "location_coordinates": {
            "$geoWithin": {
                "$centerSphere": [[longitude, latitude], 5000 / 6378100]
            }
        },
        "status": "approved"
    }).to_list()
    
    if not nearby_res_docs:
        return {"menu_items": [], "count": 0}
    
    # Extract IDs - for DBRef Link fields, query using restaurant.$id
    nearby_ids = [doc.id for doc in nearby_res_docs]
    
    filter = {
        "restaurant.$id": {"$in": nearby_ids},
        "is_available": True
    }
    q = q.strip()
    if q:
        escaped = re.escape(q)
        filter["$or"] = [
            {"name": {"$regex": escaped, "$options": "i"}},
            {"description": {"$regex": escaped, "$options": "i"}},
        ]
    
    menu_items_raw = await MenuItem.find(filter).sort("-rating").skip(effective_skip).limit(limit).to_list()
    count = await MenuItem.find(filter).count()
    menu_items = [{
        "id": str(item.id),
        "name": item.name,
        "description": item.description,
        "price": item.min_price,
        "images": item.images,
        "restaurant_id": str(item.restaurant.ref.id),
        "category_id": str(item.category.ref.id),
        "is_veg": item.is_veg,
        "is_contains_egg": item.is_contains_egg,
        "spice_level": item.spice_level,
        "is_available": item.is_available,
        "variants": len(item.variants)
    } for item in menu_items_raw]

    return {"menu_items": menu_items, "count": count}