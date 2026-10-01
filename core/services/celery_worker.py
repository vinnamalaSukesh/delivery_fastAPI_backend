import os
import logging
from celery import Celery
from datetime import datetime, timedelta, timezone
import asyncio
from ..config import settings

logger = logging.getLogger(__name__)

# --- delivery-assignment tuning ---
OFFER_TIMEOUT_SECONDS = 20
TOP_N_CANDIDATES = 3
RADII_KM = (1.0, 2.0, 5.0)
MAX_ROUNDS = 6  # ~2 minutes of cascading before giving up (logged only, per v1 scope)

def get_redis_url():
    """
    Get Redis URL with priority:
    1. CELERY_BROKER_URL environment variable (for Docker/custom setups)
    2. Individual Redis config from environment (for localhost setup)
    3. Default localhost
    """
    # Check if explicit broker URL is set (Docker or external)
    if settings.celery_broker_url:
        return settings.celery_broker_url
    
    # Build from individual components (localhost setup)
    protocol = "rediss" if settings.redis_ssl else "redis"

    if settings.redis_password:
        auth = f"{settings.redis_username}:{settings.redis_password}" if settings.redis_username else f":{settings.redis_password}"
        return f"{protocol}://{auth}@{settings.redis_host}:{settings.redis_port}/0"
    else:
        return f"{protocol}://{settings.redis_host}:{settings.redis_port}/0"

REDIS_URL = get_redis_url()
celery_app = Celery("worker", broker=REDIS_URL, backend=REDIS_URL)

async def _send_email(to_email: str, subject: str, body_content: str) -> None:
    from ..database import init_db
    from ..common.models.globals import Config
    from .email_service import get_email_service

    await init_db()
    config = await Config.get_instance()
    email_service = get_email_service(config)
    await email_service.send(to_email, subject, body_content)

@celery_app.task(name="core.services.celery_worker.send_welcome_email_task")
def send_welcome_email_task(to_email: str, name: str):
    subject = "Welcome to the Platform"
    body_content = f"Hello {name},<br><br>Welcome to our platform! Your seller account is ready."

    asyncio.run(_send_email(to_email, subject, body_content))
    return f"SUCCESS: Email sent to {to_email}"

@celery_app.task(name="core.services.celery_worker.send_gmail_task")
def send_gmail_task(email_to: str, subject: str, body_content: str):
    import time
    start_time = time.time()

    asyncio.run(_send_email(email_to, subject, body_content))

    end_time = time.time()
    execution_time = end_time - start_time
    return f"Email sent successfully to {email_to} in {execution_time:.2f} seconds"

celery_app.conf.beat_schedule = {
    "sync-user-segments-every-2-min": {
        "task": "core.services.celery_worker.update_user_coupon_assignments", # Update the path!
        "schedule": 120.0, # 120 seconds = 2 minutes
    },
}
celery_app.conf.timezone = 'UTC'

@celery_app.task(name="core.services.celery_worker.update_user_coupon_assignments")
def update_user_coupon_assignments():
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    
    return loop.run_until_complete(run_update_logic())

async def run_update_logic():
    # Import database models only when needed (not at module level)
    from ..database import init_db
    from ..common.models.auth import User
    from ..common.models.order import Order
    from ..common.models.coupons import UserSegments
    
    await init_db()  # Ensure DB is initialized
    now = datetime.now(timezone.utc)
    
    HIGH_SPENDER_LIMIT = 5000.0
    FREQUENT_BUYER_LIMIT = 10
    BUDGET_SHOPPER_LIMIT = 300.0
    NEW_USER_DAYS = 7

    pipeline = [
        {
            "$group": {
                "_id": "$user.$id", 
                "total_spent": {"$sum": "$final_price"},
                "order_count": {"$sum": 1},
                "last_order_date": {"$max": "$created_at"},
                "avg_order_value": {"$avg": "$final_price"},
                "cancelled_victim_count": {
                    "$sum": {
                        "$cond": [
                            {
                                "$and": [
                                    {"$eq": ["$status", "CANCELLED"]},
                                    {"$ne": ["$refund_reason", "User Cancelled"]}
                                ]
                            }, 1, 0
                        ]
                    }
                }
            }
        }
    ]
    
    # FIX: Use get_pymongo_collection()
    # In Beanie/Motor, .aggregate() is NOT awaited, but .to_list() IS.
    collection = Order.get_pymongo_collection()
    cursor = collection.aggregate(pipeline)
    order_stats = await cursor.to_list(length=None)
    
    stats_map = {str(stat["_id"]): stat for stat in order_stats}
    users = await User.find_all().to_list()

    for user in users:
        new_segments = set()
        user_id_str = str(user.id)
        stats = stats_map.get(user_id_str)

        if user.created_at:
            created_at = user.created_at.replace(tzinfo=timezone.utc) if user.created_at.tzinfo is None else user.created_at
            if created_at > (now - timedelta(days=NEW_USER_DAYS)):
                new_segments.add(UserSegments.NEW_USERS)

        if stats:
            last_order = stats["last_order_date"]
            if last_order.tzinfo is None:
                last_order = last_order.replace(tzinfo=timezone.utc)
            
            days_since_last_order = (now - last_order).days

            if stats["total_spent"] >= HIGH_SPENDER_LIMIT:
                new_segments.add(UserSegments.HIGH_SPENDERS)
            if stats["order_count"] >= FREQUENT_BUYER_LIMIT:
                new_segments.add(UserSegments.FREQUENT_BUYERS)
            if days_since_last_order <= 7:
                new_segments.add(UserSegments.ACTIVE_USERS)
            if 15 <= days_since_last_order < 30:
                new_segments.add(UserSegments.DORMANT_15DAYS)
            if days_since_last_order >= 30:
                new_segments.add(UserSegments.CHURN_RISK_30_DAYS)
            if stats["avg_order_value"] <= BUDGET_SHOPPER_LIMIT:
                new_segments.add(UserSegments.BUDGET_SHOPPERS)
            if stats["cancelled_victim_count"] > 0:
                new_segments.add(UserSegments.ORDER_CANCELLED_VICTIMS)

        target_segments = list(new_segments)
        current_segments = user.user_segments or []
        
        if set(current_segments) != set(target_segments):
            user.user_segments = target_segments
            # FIX: You MUST await the save operation
            await user.save()

    return f"Updated segments for {len(users)} users."


@celery_app.task(name="core.services.celery_worker.process_delivery_assignment_task")
def process_delivery_assignment_task(restaurant_order_id: str, round_number: int = 0):
    asyncio.run(_process_delivery_assignment(restaurant_order_id, round_number))


async def _process_delivery_assignment(restaurant_order_id: str, round_number: int):
    from ..database import init_db
    from ..common.models.globals import Config
    from ..common.models.order import Order, RestaurantOrder, OrderStatus
    from .redis_service import get_redis_service
    from . import geo_service
    from . import firebase_service
    from . import maps_service
    import firebase_admin
    from beanie import PydanticObjectId

    await init_db()
    restaurant_order = await RestaurantOrder.get(PydanticObjectId(restaurant_order_id))
    # Idempotency / race guards: stop if already assigned, cancelled, or no longer awaiting pickup.
    if not restaurant_order or restaurant_order.delivery_partner is not None:
        return
    if restaurant_order.status != OrderStatus.READY_FOR_PICKUP:
        return

    config = await Config.get_instance()
    redis = get_redis_service(config).create_client()
    try:
        # This task may run in a Celery worker process that never went through
        # the FastAPI app's lifespan, so the "delivery" Firebase app might not
        # exist yet here - initialize it from Config on first use per process,
        # same as the Redis client above and get_email_service() in _send_email.
        try:
            firebase_app = firebase_admin.get_app("delivery")
        except ValueError:
            firebase_app = None
            if config.firebase_enabled and config.firebase_service_account_json and config.firebase_database_url:
                try:
                    import json as _json
                    from firebase_admin import credentials as _firebase_credentials
                    cred = _firebase_credentials.Certificate(_json.loads(config.firebase_service_account_json))
                    firebase_app = firebase_admin.initialize_app(
                        cred, {"databaseURL": config.firebase_database_url}, name="delivery"
                    )
                except Exception as e:
                    logger.warning(f"Firebase not available in worker, skipping: {e}")

        if round_number >= MAX_ROUNDS:
            logger.error(f"No delivery partner found for restaurant_order {restaurant_order_id} after {MAX_ROUNDS} rounds")
            # Clean up any offers written in earlier rounds of this cascade
            # that nobody accepted/rejected in time - otherwise they sit in
            # Firebase forever and can shadow a partner's next real offer
            # (delivery_boy_app previously picked an arbitrary entry from
            # /delivery_offers/{uid} rather than the most recent one).
            offered = await geo_service.get_offered_partners(redis, restaurant_order_id)
            if offered and firebase_app:
                await firebase_service.clear_offers_for_order(firebase_app, offered, restaurant_order_id)
            await geo_service.clear_offer_tracking(redis, restaurant_order_id)
            return

        restaurant = await restaurant_order.restaurant.fetch()
        lng, lat = restaurant.location_coordinates.long, restaurant.location_coordinates.lat

        already_offered = await geo_service.get_offered_partners(redis, restaurant_order_id)
        candidates = await geo_service.get_nearby_online_partners(
            redis, lng, lat, limit=TOP_N_CANDIDATES, radii_km=RADII_KM, exclude=already_offered,
        )
        if not candidates:
            # Nobody new to offer to right now - try again after the timeout in case
            # someone comes online / frees up (bounded by MAX_ROUNDS above).
            process_delivery_assignment_task.apply_async(
                args=[restaurant_order_id, round_number + 1], countdown=OFFER_TIMEOUT_SECONDS,
            )
            return

        drop_location = restaurant_order.delivery_address.location if restaurant_order.delivery_address else None
        drop_lat, drop_lng = (drop_location[0], drop_location[1]) if drop_location else (None, None)

        parent_order = await Order.get(restaurant_order.order.ref.id)
        payout_amount = parent_order.delivery_fee if parent_order else 0.0

        route = None
        if drop_lat is not None and drop_lng is not None:
            route = await maps_service.get_route((lat, lng), (drop_lat, drop_lng), config.google_maps_api_key)
        if route:
            eta_minutes = round(route.duration_seconds / 60)
            route_distance_km = round(route.distance_meters / 1000, 2)
            route_polyline = route.encoded_polyline
        elif drop_lat is not None and drop_lng is not None:
            # Compute Routes unavailable (no key configured, or the call failed) -
            # straight-line distance + a rough average-speed estimate so the offer
            # still carries a usable distance/ETA instead of blocking on the API.
            route_distance_km = round(maps_service.haversine_km((lat, lng), (drop_lat, drop_lng)), 2)
            eta_minutes = round(route_distance_km / maps_service.AVERAGE_DELIVERY_SPEED_KMH * 60)
            route_polyline = None
        else:
            eta_minutes = None
            route_distance_km = None
            route_polyline = None

        offer_payload_base = {
            "restaurant_order_id": restaurant_order_id,
            "restaurant_id": str(restaurant.id),
            "restaurant_name": restaurant.name,
            # Lets the client pick the most recently written offer if more than
            # one ever ends up under /delivery_offers/{uid} at once, instead of
            # an arbitrary object key.
            "offered_at": datetime.now(timezone.utc).isoformat(),
            "pickup": {"lat": lat, "lng": lng, "address": restaurant.full_address},
            "drop": {
                # Address.location is stored as [lat, lng] (matches how user_web's
                # checkout form and the delivery-address payload build it) - not GeoJSON.
                "lat": drop_lat,
                "lng": drop_lng,
                "address": restaurant_order.delivery_address.full_address if restaurant_order.delivery_address else None,
            },
            "payout_amount": payout_amount,
            "eta_minutes": eta_minutes,
            "route_distance_km": route_distance_km,
            "route_polyline": route_polyline,
            "round": round_number,
        }
        partner_ids = [c["partner_id"] for c in candidates]
        for candidate in candidates:
            payload = {**offer_payload_base, "distance_km": candidate["distance_km"]}
            if firebase_app:
                await firebase_service.write_offer(firebase_app, candidate["partner_id"], restaurant_order_id, payload)

        await geo_service.record_offered_partners(
            redis, restaurant_order_id, partner_ids, ttl_seconds=OFFER_TIMEOUT_SECONDS * (MAX_ROUNDS + 1)
        )
        process_delivery_assignment_task.apply_async(
            args=[restaurant_order_id, round_number + 1], countdown=OFFER_TIMEOUT_SECONDS,
        )
    finally:
        await redis.close()