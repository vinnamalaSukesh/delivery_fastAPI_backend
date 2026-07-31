from typing import Literal, Optional

from langchain_core.tools import tool
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, Field

from ...common.models.globals import Config
from ...services.store_hours import resolve_check_datetime
from .restaurant_search import search_restaurants, format_restaurant_results
from .menu_item_search import search_menu_items


class FindRestaurantMenuArgs(BaseModel):
    search_scope: Literal["restaurant", "menu_item"] = Field(
        description=(
            "'restaurant' for questions about restaurants themselves (location, hours, "
            "table booking, pure-veg restaurants). 'menu_item' for questions about "
            "specific dishes/food to eat or order."
        )
    )
    query_text: Optional[str] = Field(
        default=None,
        description=(
            "Free-text description of the food/dish the customer wants, e.g. 'spicy paneer', "
            "'birthday cake'. Omit for restaurant-attribute-only searches or unfiltered menu browsing."
        ),
    )
    is_veg: Optional[bool] = Field(default=None, description="True for vegetarian-only.")
    is_contains_egg: Optional[bool] = Field(default=None, description="Menu-item scope only.")
    spice_level: Optional[Literal["none", "mild", "medium", "hot"]] = Field(default=None)
    allow_table_booking: Optional[bool] = Field(default=None, description="Restaurant scope only.")
    open_day: Optional[str] = Field(
        default=None, description="Day name, e.g. 'Friday'. Omit for 'today'."
    )
    open_time: Optional[str] = Field(
        default=None, description="24hr 'HH:MM', e.g. '19:00'. Omit for 'now'."
    )
    radius_km: Optional[float] = Field(default=None, description="Omit to use platform default radius.")
    min_rating: Optional[float] = Field(default=None, description="Restaurant scope only, 0-5.")
    limit: int = Field(default=5)


@tool(args_schema=FindRestaurantMenuArgs)
async def find_restaurant_menu(
    search_scope,
    query_text=None,
    is_veg=None,
    is_contains_egg=None,
    spice_level=None,
    allow_table_booking=None,
    open_day=None,
    open_time=None,
    radius_km=None,
    min_rating=None,
    limit=5,
    config: RunnableConfig = None,
) -> str:
    """Search for restaurants or menu items matching the customer's request."""
    configurable = (config or {}).get("configurable", {})
    lat, long = configurable.get("lat"), configurable.get("long")
    if lat is None or long is None:
        return "I need your current location to search nearby - please enable location sharing."

    app_config = await Config.get_instance()

    if search_scope == "restaurant":
        open_day, open_time = resolve_check_datetime(app_config.timezone, open_day, open_time)
        restaurants = await search_restaurants(
            lat, long, radius_km, is_veg, allow_table_booking, min_rating, open_day, open_time, limit
        )
        return format_restaurant_results(restaurants)

    vector_db = configurable["vector_db"]
    embedding_model = configurable["embedding_model"]
    return await search_menu_items(
        lat, long, radius_km, is_veg, is_contains_egg, spice_level, query_text, limit, vector_db, embedding_model
    )