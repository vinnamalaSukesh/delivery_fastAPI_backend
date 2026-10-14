import os
import logging
from celery import Celery
from celery.schedules import crontab
from datetime import datetime, timedelta, timezone
import asyncio
from ..config import settings

logger = logging.getLogger(__name__)

# --- delivery-assignment tuning ---
OFFER_TIMEOUT_SECONDS = 20
TOP_N_CANDIDATES = 3
RADII_KM = (1.0, 2.0, 5.0)
MAX_ROUNDS = 6  # ~2 minutes of cascading before giving up (logged only, per v1 scope)
# An accepted order still not picked up after this long counts as abandoned by the partner.
ABANDON_AFTER_MINUTES = 20
# True: reset the order to the pool and re-match. False: only record the outcome.
RETURN_ABANDONED_TO_POOL = True
# An accepted, not-yet-picked-up order whose partner has written no Firebase location for this
# long counts as lost contact: the partner is unassigned and the order re-matched.
LOST_CONTACT_AFTER_SECONDS = 120

DEFAULT_BROKER_URL = "redis://localhost:6379/0"

def get_redis_url() -> str:
    """
    Broker URL for the worker/beat process, resolved once at import time from the DB Config
    (same document and same logic the API server uses, via get_celery_service). This runs
    before any event loop or Beanie init exists, so it reads the document with a short
    synchronous pymongo call. Changes made in the admin panel need a worker restart.
    """
    from pymongo import MongoClient
    from ..common.models.globals import Config, DEV_CONFIG_ID
    from .celery_service import get_celery_service

    mongo = None
    try:
        mongo = MongoClient(settings.database_url, serverSelectionTimeoutMS=5000)
        doc = mongo[settings.database_name][Config.__name__].find_one({"_id": Config.config_id()})
        if doc is None:
            # Same first-boot fallback as Config.get_fresh(): a new environment inherits dev's config
            doc = mongo[settings.database_name][Config.__name__].find_one({"_id": DEV_CONFIG_ID})
        if doc is None:
            raise LookupError("Config document not found")
        # model_construct, not model_validate: Beanie isn't initialised in this process yet, and
        # building a Document normally raises CollectionWasNotInitialized. Defaults still apply.
        config = Config.model_construct(**{k: v for k, v in doc.items() if k != "_id"})
        return get_celery_service(config).get_broker_url()
    except Exception as e:
        logger.warning(f"Could not resolve Celery broker from DB Config, using {DEFAULT_BROKER_URL}: {e}")
        return DEFAULT_BROKER_URL
    finally:
        if mongo is not None:
            mongo.close()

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
    "sync-user-segments-daily": {
        "task": "core.services.celery_worker.update_user_coupon_assignments",
        "schedule": crontab(hour=18, minute=30),  # 00:00 IST (the app's timezone is UTC)
    },
    "abandoned-delivery-check-every-2-min": {
        "task": "core.services.celery_worker.abandoned_delivery_check_task",
        "schedule": 120.0,
    },
    "lost-contact-check-every-30-sec": {
        "task": "core.services.celery_worker.lost_contact_check_task",
        "schedule": 30.0,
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
    
    # PyMongo's async collection: .aggregate() is a coroutine returning the cursor.
    collection = Order.get_pymongo_collection()
    cursor = await collection.aggregate(pipeline)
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
def process_delivery_assignment_task(order_id: str, round_number: int = 0):
    asyncio.run(_process_delivery_assignment(order_id, round_number))


async def _process_delivery_assignment(order_id: str, round_number: int):
    from ..database import init_db
    from ..common.models.globals import Config
    from ..common.models.order import Order, OrderStatus
    from ..common.models.delivery_offer import DeliveryOffer, OfferOutcome
    from .redis_service import get_redis_service
    from . import geo_service
    from . import firebase_service
    from . import maps_service
    import firebase_admin
    from beanie import PydanticObjectId

    await init_db()
    order = await Order.get(PydanticObjectId(order_id))
    # Idempotency / race guards: stop if already assigned, cancelled, or no longer awaiting pickup.
    if not order or order.delivery_partner is not None:
        return
    if order.status != OrderStatus.READY_FOR_PICKUP:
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

        # Anything from earlier rounds still unanswered has timed out by now.
        await DeliveryOffer.find(
            DeliveryOffer.order_id == order.id,
            DeliveryOffer.outcome == OfferOutcome.OFFERED,
        ).update({"$set": {"outcome": OfferOutcome.EXPIRED.value}})

        if round_number >= MAX_ROUNDS:
            logger.error(f"No delivery partner found for order {order_id} after {MAX_ROUNDS} rounds")
            # Clean up any offers written in earlier rounds of this cascade
            # that nobody accepted/rejected in time - otherwise they sit in
            # Firebase forever and can shadow a partner's next real offer
            # (delivery_boy_app previously picked an arbitrary entry from
            # /delivery_offers/{uid} rather than the most recent one).
            offered = await geo_service.get_offered_partners(redis, order_id)
            if offered and firebase_app:
                await firebase_service.clear_offers_for_order(firebase_app, offered, order_id)
            await geo_service.clear_offer_tracking(redis, order_id)
            return

        restaurant = await order.restaurant.fetch()
        lng, lat = restaurant.location_coordinates.long, restaurant.location_coordinates.lat

        already_offered = await geo_service.get_offered_partners(redis, order_id)
        candidates = await geo_service.get_nearby_online_partners(
            redis, lng, lat, limit=TOP_N_CANDIDATES, radii_km=RADII_KM, exclude=already_offered,
        )
        if not candidates:
            # Nobody new to offer to right now - try again after the timeout in case
            # someone comes online / frees up (bounded by MAX_ROUNDS above).
            process_delivery_assignment_task.apply_async(
                args=[order_id, round_number + 1], countdown=OFFER_TIMEOUT_SECONDS,
            )
            return

        drop_address = await order.load_delivery_address()
        drop_location = drop_address.location if drop_address else None
        drop_lat, drop_lng = (drop_location.lat, drop_location.long) if drop_location else (None, None)

        payout_amount = order.delivery_fee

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
            "order_id": order_id,
            "restaurant_id": str(restaurant.id),
            "restaurant_name": restaurant.name,
            # Lets the client pick the most recently written offer if more than
            # one ever ends up under /delivery_offers/{uid} at once, instead of
            # an arbitrary object key.
            "offered_at": datetime.now(timezone.utc).isoformat(),
            "pickup": {"lat": lat, "lng": lng, "address": restaurant.full_address},
            "drop": {
                # Address.location is a {long, lat} object (same as the restaurant's).
                "lat": drop_lat,
                "lng": drop_lng,
                "address": drop_address.full_address if drop_address else None,
            },
            "payout_amount": payout_amount,
            "eta_minutes": eta_minutes,
            "route_distance_km": route_distance_km,
            "route_polyline": route_polyline,
            "round": round_number,
            # How long the partner has to respond before the next round goes out;
            # the app shows it as a countdown.
            "timeout_seconds": OFFER_TIMEOUT_SECONDS,
        }
        partner_ids = [c["partner_id"] for c in candidates]
        for candidate in candidates:
            payload = {**offer_payload_base, "distance_km": candidate["distance_km"]}
            if firebase_app:
                await firebase_service.write_offer(firebase_app, candidate["partner_id"], order_id, payload)

        # Best-effort push so partners whose app is closed still hear about the offer.
        # Sent once per round to everyone just offered; distance is per-candidate, so
        # use the nearest one's for the shared message.
        from . import push_service
        await push_service.notify_offer(
            partner_ids,
            order_id=order_id,
            restaurant_name=restaurant.name,
            payout_amount=payout_amount,
            distance_km=min((c["distance_km"] for c in candidates), default=None),
            timeout_seconds=OFFER_TIMEOUT_SECONDS,
        )

        await geo_service.record_offered_partners(
            redis, order_id, partner_ids, ttl_seconds=OFFER_TIMEOUT_SECONDS * (MAX_ROUNDS + 1)
        )
        offered_at = datetime.now(timezone.utc)
        await DeliveryOffer.insert_many([
            DeliveryOffer(
                order_id=order.id,
                partner_id=PydanticObjectId(c["partner_id"]),
                round_number=round_number,
                distance_km=c["distance_km"],
                payout=payout_amount,
                offered_at=offered_at,
            )
            for c in candidates
        ])
        process_delivery_assignment_task.apply_async(
            args=[order_id, round_number + 1], countdown=OFFER_TIMEOUT_SECONDS,
        )
    finally:
        await redis.close()


@celery_app.task(name="core.services.celery_worker.abandoned_delivery_check_task")
def abandoned_delivery_check_task():
    asyncio.run(_abandoned_delivery_check())


async def _abandoned_delivery_check():
    """Finds orders a partner accepted but never picked up within ABANDON_AFTER_MINUTES,
    records the offer as abandoned and (optionally) returns the order to the pool."""
    from ..database import init_db
    from ..common.models.globals import Config
    from ..common.models.order import Order, OrderStatus, StatusUpdate
    from ..common.models.delivery_offer import DeliveryOffer, OfferOutcome
    from ..common.models.delivery_partner import DeliveryPartner
    from .redis_service import get_redis_service
    from . import geo_service

    await init_db()
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=ABANDON_AFTER_MINUTES)
    stale = await Order.find(
        Order.status == OrderStatus.DRIVER_ASSIGNED,
        Order.updated_at < cutoff,
        fetch_links=False,
    ).to_list()
    if not stale:
        return

    config = await Config.get_instance()
    redis = get_redis_service(config).create_client()
    try:
        for order in stale:
            if not order.delivery_partner:
                continue
            # order.delivery_partner points at a DeliveryPartner doc; offers, Redis and
            # Firebase are all keyed by the partner's User id.
            partner_doc = await DeliveryPartner.get(order.delivery_partner.ref.id)
            if not partner_doc:
                continue
            partner_id = partner_doc.user.ref.id
            now = datetime.now(timezone.utc)
            await DeliveryOffer.find(
                DeliveryOffer.order_id == order.id,
                DeliveryOffer.partner_id == partner_id,
                DeliveryOffer.outcome == OfferOutcome.ACCEPTED,
            ).update({"$set": {"outcome": OfferOutcome.ABANDONED_AFTER_ACCEPT.value, "responded_at": now}})
            logger.warning(f"Order {order.id} abandoned by partner {partner_id} after accepting")
            if not RETURN_ABANDONED_TO_POOL:
                continue

            order.status = OrderStatus.READY_FOR_PICKUP
            order.delivery_partner = None
            order.updated_at = now
            order.update_status.append(StatusUpdate(status=OrderStatus.READY_FOR_PICKUP, timestamp=now))
            await order.save()
            await geo_service.mark_online(redis, str(partner_id))
            # Keep this partner out of the next offer round for the same order.
            await geo_service.record_offered_partners(
                redis, str(order.id), [str(partner_id)], ttl_seconds=OFFER_TIMEOUT_SECONDS * (MAX_ROUNDS + 1)
            )
            process_delivery_assignment_task.delay(str(order.id), round_number=0)
    finally:
        await redis.close()


def _get_delivery_firebase_app(config):
    """The "delivery" Firebase app, initialised from Config on first use in this worker process."""
    import firebase_admin
    try:
        return firebase_admin.get_app("delivery")
    except ValueError:
        pass
    if not (config.firebase_enabled and config.firebase_service_account_json and config.firebase_database_url):
        return None
    try:
        import json as _json
        from firebase_admin import credentials as _firebase_credentials
        cred = _firebase_credentials.Certificate(_json.loads(config.firebase_service_account_json))
        return firebase_admin.initialize_app(cred, {"databaseURL": config.firebase_database_url}, name="delivery")
    except Exception as e:
        logger.warning(f"Firebase not available in worker, skipping: {e}")
        return None


@celery_app.task(name="core.services.celery_worker.lost_contact_check_task")
def lost_contact_check_task():
    asyncio.run(_lost_contact_check())


async def _lost_contact_check():
    """Finds DRIVER_ASSIGNED orders (accepted, not yet picked up) whose partner has written no
    Firebase tracking location for LOST_CONTACT_AFTER_SECONDS, unassigns that partner and
    re-runs matching. Once picked up the food is with the partner, so those orders are left alone.
    Redis `last_seen` is not used: a busy partner no longer pings Redis, only Firebase tracking."""
    from ..database import init_db
    from ..common.models.globals import Config
    from ..common.models.order import Order, OrderStatus, StatusUpdate
    from ..common.models.delivery_offer import DeliveryOffer, OfferOutcome
    from ..common.models.delivery_partner import DeliveryPartner
    from .redis_service import get_redis_service
    from . import geo_service
    from . import firebase_service

    await init_db()
    now = datetime.now(timezone.utc)
    # Grace period: an order accepted moments ago can't be judged yet.
    cutoff = now - timedelta(seconds=LOST_CONTACT_AFTER_SECONDS)
    candidates = await Order.find(
        Order.status == OrderStatus.DRIVER_ASSIGNED,
        Order.updated_at < cutoff,
        fetch_links=False,
    ).to_list()
    if not candidates:
        return

    config = await Config.get_instance()
    firebase_app = _get_delivery_firebase_app(config)
    if firebase_app is None:
        return  # can't tell whether partners are reachable; don't unassign blindly
    redis = get_redis_service(config).create_client()
    try:
        for order in candidates:
            if not order.delivery_partner:
                continue
            try:
                loc = await firebase_service.get_tracking_location(firebase_app, str(order.id))
            except Exception as e:
                logger.warning(f"Lost-contact check: could not read tracking for order {order.id}: {e}")
                continue
            last_ts = None
            try:
                if loc and loc.get("updated_at"):
                    last_ts = datetime.fromisoformat(loc["updated_at"].replace("Z", "+00:00"))
            except (TypeError, ValueError):
                pass
            # No location written since accepting -> measure from the accept time.
            if last_ts is None:
                last_ts = order.updated_at if order.updated_at.tzinfo else order.updated_at.replace(tzinfo=timezone.utc)
            if (now - last_ts).total_seconds() <= LOST_CONTACT_AFTER_SECONDS:
                continue

            partner_doc = await DeliveryPartner.get(order.delivery_partner.ref.id)
            if not partner_doc:
                continue
            partner_id = partner_doc.user.ref.id

            # Re-read so a pickup/cancel that raced with this check isn't overwritten.
            fresh = await Order.get(order.id, fetch_links=False)
            if not fresh or fresh.status != OrderStatus.DRIVER_ASSIGNED or not fresh.delivery_partner:
                continue

            await DeliveryOffer.find(
                DeliveryOffer.order_id == order.id,
                DeliveryOffer.partner_id == partner_id,
                DeliveryOffer.outcome == OfferOutcome.ACCEPTED,
            ).update({"$set": {"outcome": OfferOutcome.LOST_CONTACT.value, "responded_at": now}})
            logger.warning(f"Order {order.id}: partner {partner_id} sent no location for "
                           f"{LOST_CONTACT_AFTER_SECONDS}s, unassigning")

            fresh.status = OrderStatus.READY_FOR_PICKUP
            fresh.delivery_partner = None
            fresh.updated_at = now
            fresh.update_status.append(StatusUpdate(status=OrderStatus.READY_FOR_PICKUP, timestamp=now))
            await fresh.save()
            # The old partner's tracking node would collide with the next partner's init.
            await firebase_service.cleanup_tracking_node(firebase_app, str(order.id))
            # Unreachable, so not back in the pool; their next heartbeat marks them online again.
            await geo_service.mark_offline(redis, str(partner_id))
            await geo_service.record_offered_partners(
                redis, str(order.id), [str(partner_id)], ttl_seconds=OFFER_TIMEOUT_SECONDS * (MAX_ROUNDS + 1)
            )
            process_delivery_assignment_task.delay(str(order.id), round_number=0)
    finally:
        await redis.close()