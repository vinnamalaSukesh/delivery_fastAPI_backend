from ...food.models.restaurant import Restaurant
from ...common.models.globals import Config
from ...services.store_hours import is_open_at


async def find_nearby_restaurant_ids(
    lat: float,
    long: float,
    radius_km: float,
    is_veg: bool | None = None,
) -> list:
    filter_dict = {
        "location_coordinates": {
            "$geoWithin": {"$centerSphere": [[long, lat], radius_km * 1000 / 6378100]}
        },
        "status": "approved",
    }
    if is_veg is not None:
        filter_dict["is_pure_veg"] = is_veg

    restaurants = await Restaurant.find(filter_dict).to_list()
    return restaurants


async def search_restaurants(
    lat: float,
    long: float,
    radius_km: float | None,
    is_veg: bool | None,
    allow_table_booking: bool | None,
    min_rating: float | None,
    open_day: str | None,
    open_time: str | None,
    limit: int,
) -> list[Restaurant]:
    config = await Config.get_instance()
    radius_km = radius_km or config.max_delivery_distance_km

    filter_dict = {
        "location_coordinates": {
            "$geoWithin": {"$centerSphere": [[long, lat], radius_km * 1000 / 6378100]}
        },
        "status": "approved",
    }
    if is_veg is not None:
        filter_dict["is_pure_veg"] = is_veg
    if allow_table_booking is not None:
        filter_dict["allow_table_booking"] = allow_table_booking
    if min_rating is not None:
        filter_dict["rating"] = {"$gte": min_rating}

    candidates = await Restaurant.find(filter_dict).sort("-rating").limit(limit * 4).to_list()

    if open_day and open_time:
        candidates = [
            r for r in candidates
            if is_open_at(r.opening_time, r.closing_time, r.operating_days, open_day, open_time)
        ]

    return candidates[:limit]


def format_restaurant_results(restaurants: list[Restaurant]) -> str:
    if not restaurants:
        return "No restaurants found matching that search."

    lines = []
    for r in restaurants:
        lines.append(
            f"id: {r.id} | name: {r.name} | cuisine: {', '.join(r.cuisine_types)} | "
            f"pure_veg: {r.is_pure_veg} | rating: {r.rating} ({r.review_count} reviews) | "
            f"table_booking: {r.allow_table_booking} | hours: {r.opening_time}-{r.closing_time} | "
            f"address: {r.full_address}"
        )
    return "\n".join(lines)