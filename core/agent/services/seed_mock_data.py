import math
import random
from datetime import datetime, timezone

import h3

from ...config import settings
from ...common.models.auth import User, Role
from ...common.models.store import VerificationStatus, BusinessType, LocationCoordinates
from ...food.models.restaurant import Restaurant, Tables
from ...food.models.menu import (
    MenuItem, MenuCategories, MenuItemVariant, SpiceLevel, AvailableDays,
)

CENTER_LAT = 12.93094158725751
CENTER_LONG = 77.61020941121433
MAX_SEED_RADIUS_KM = 3.0  # safely under the requested 5km

CATEGORY_NAMES = ["Starters", "Main Course", "Desserts", "Beverages", "Sides"]

RESTAURANT_TEMPLATES = [
    {"name": "Green Leaf Kitchen", "is_pure_veg": True, "allow_table_booking": True,
     "opening_time": "09:00", "closing_time": "23:00", "operating_days": [d.value for d in AvailableDays]},
    {"name": "Spice Route", "is_pure_veg": True, "allow_table_booking": False,
     "opening_time": "11:00", "closing_time": "22:00", "operating_days": [d.value for d in AvailableDays]},
    {"name": "Grill House", "is_pure_veg": False, "allow_table_booking": True,
     "opening_time": "12:00", "closing_time": "23:30", "operating_days": [d.value for d in AvailableDays]},
    {"name": "Weekend Diner", "is_pure_veg": False, "allow_table_booking": False,
     "opening_time": "10:00", "closing_time": "21:00", "operating_days": ["Saturday", "Sunday"]},
    {"name": "Midnight Bites", "is_pure_veg": True, "allow_table_booking": False,
     "opening_time": "18:00", "closing_time": "02:00", "operating_days": [d.value for d in AvailableDays]},
]


def _random_point_within_radius(center_lat: float, center_long: float, max_km: float) -> tuple[float, float]:
    angle = random.uniform(0, 2 * math.pi)
    distance_km = max_km * math.sqrt(random.uniform(0, 1))
    delta_lat = (distance_km / 111.32) * math.cos(angle)
    delta_long = (distance_km / (111.32 * math.cos(math.radians(center_lat)))) * math.sin(angle)
    return center_lat + delta_lat, center_long + delta_long


async def _get_or_create_mock_owner() -> User:
    owner = await User.find_one(User.email == settings.super_admin_email)
    if owner:
        return owner
    owner = User(
        name="Mock Restaurant Owner",
        phone="9999900000",
        roles=[Role.SELLER],
        is_active=True,
        created_at=datetime.now(timezone.utc),
    )
    await owner.insert()
    return owner


async def _get_or_create_menu_categories() -> list[MenuCategories]:
    categories = []
    for name in CATEGORY_NAMES:
        category = await MenuCategories.find_one(MenuCategories.name == name)
        if not category:
            category = MenuCategories(name=name)
            await category.insert()
        categories.append(category)
    return categories


async def _create_mock_restaurant(index: int, owner: User) -> Restaurant:
    template = RESTAURANT_TEMPLATES[index]
    lat, long = _random_point_within_radius(CENTER_LAT, CENTER_LONG, MAX_SEED_RADIUS_KM)
    h3_index = h3.latlng_to_cell(lat, long, 9)

    tables_for_booking = []
    if template["allow_table_booking"]:
        tables_for_booking = [
            Tables(capacity=2, images=[], tag="Table for 2", description="Cozy 2-seater", booking_charges=0.0),
            Tables(capacity=4, images=[], tag="Table for 4", description="Family table", booking_charges=0.0),
        ]

    restaurant = Restaurant(
        store_code=f"MOCK-{index:03d}",
        name=template["name"],
        description=f"Mock seed restaurant #{index} for local testing.",
        business_type=BusinessType.PROPRIETARY_OUTLET,
        full_address=f"{template['name']}, Bengaluru",
        landmark="Near mock landmark",
        city="Bengaluru",
        state="Karnataka",
        pincode="560001",
        google_maps_link="https://maps.google.com",
        search_tags=[template["name"].lower()],
        min_order_value=99.0,
        packaging_charges=10.0,
        gst_number=f"MOCKGST{index:03d}",
        contact_no="9999900000",
        opening_time=template["opening_time"],
        closing_time=template["closing_time"],
        operating_days=template["operating_days"],
        location_coordinates=LocationCoordinates(lat=lat, long=long),
        h3_index=h3_index,
        is_open=True,
        status=VerificationStatus.APPROVED,
        owner=owner,
        cuisine_types=["Indian"],
        is_pure_veg=template["is_pure_veg"],
        average_prep_time=25,
        pricing_for_two=400.0,
        fssai_number=f"MOCKFSSAI{index:03d}",
        fssai_certificate="",
        cover_image="",
        allow_table_booking=template["allow_table_booking"],
        allow_take_away=True,
        tables_for_booking=tables_for_booking,
        rating=round(random.uniform(3.5, 4.8), 1),
        review_count=random.randint(10, 500),
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    await restaurant.insert()
    return restaurant


async def _create_mock_menu_item(index: int, restaurant: Restaurant, category: MenuCategories) -> None:
    spice_levels = list(SpiceLevel)
    spice_level = spice_levels[index % len(spice_levels)]
    is_veg = True if restaurant.is_pure_veg else (index % 2 == 0)
    is_contains_egg = (not is_veg) and (index % 3 == 0)
    price = float(100 + (index % 10) * 40)

    item = MenuItem(
        restaurant=restaurant,
        name=f"{category.name} Special {index}",
        description=f"Mock menu item #{index} in {category.name}.",
        category=category,
        is_veg=is_veg,
        is_contains_egg=is_contains_egg,
        spice_level=spice_level,
        variants=[MenuItemVariant(name="Regular", price=price)],
        min_price=price,
        max_price=price,
        has_any_variant_in_stock=True,
        is_available=True,
        rating=round(random.uniform(3.0, 5.0), 1),
        review_count=random.randint(0, 200),
    )
    await item.insert()


async def seed_mock_delivery_data() -> dict:
    owner = await _get_or_create_mock_owner()
    categories = await _get_or_create_menu_categories()

    restaurants = []
    for i in range(len(RESTAURANT_TEMPLATES)):
        restaurants.append(await _create_mock_restaurant(i, owner))

    for i in range(50):
        restaurant = restaurants[i % len(restaurants)]
        category = categories[i % len(categories)]
        await _create_mock_menu_item(i, restaurant, category)

    return {"restaurants": len(restaurants), "menu_items": 50, "categories": len(categories)}