"""Delivery-partner self-service endpoints: going online/offline, pinging live
location, and moving an assigned order through pickup -> out-for-delivery ->
delivered. All gated to Role.DELIVERY_PERSON.

Matching/offer broadcast lives in core/services/celery_worker.py
(process_delivery_assignment_task); this file only handles what a partner's
app calls directly.
"""

from datetime import datetime, timezone

from bson import DBRef, ObjectId
from beanie import PydanticObjectId
from beanie.operators import In
from fastapi import APIRouter, Depends, Request
from pymongo import ReturnDocument

from ....services.auth_dependencies import require_role
from ....services.http import *
from ....services import geo_service, firebase_service
from ....services.order_status import sync_parent_order_status
from ...models.auth import DeliveryPartner, Role
from ...models.order import Order, OrderStatus, RestaurantOrder, StatusUpdate
from ...schemas.delivery import DeliveredConfirmPayload, LocationPingPayload, PartnerStatusUpdatePayload

router = APIRouter()


async def _get_partner(user_id: PydanticObjectId):
    return await DeliveryPartner.find_one(DeliveryPartner.user == DBRef("users", user_id))


@router.get('/active-order')
async def get_active_order(
    user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can view their active order.")),
):
    """The partner app calls this on every load instead of trusting any
    locally-persisted state - a cached active order can silently drift from
    server truth (reassigned, cancelled, reset by an admin), leaving the app
    stuck showing a delivery that no longer exists."""
    partner = await _get_partner(user['id'])
    if not partner:
        return NotFoundError('Delivery partner profile not found')

    restaurant_order = await RestaurantOrder.find_one(
        RestaurantOrder.delivery_partner == DBRef("delivery_partners", partner.id),
        In(RestaurantOrder.status, [OrderStatus.DRIVER_ASSIGNED, OrderStatus.OUT_FOR_DELIVERY]),
    )
    if not restaurant_order:
        return {"active_order": None}

    restaurant = await restaurant_order.restaurant.fetch()
    drop = restaurant_order.delivery_address

    return {
        "active_order": {
            "restaurant_order_id": str(restaurant_order.id),
            "restaurant_id": str(restaurant.id),
            "restaurant_name": restaurant.name,
            "pickup": {
                "lat": restaurant.location_coordinates.lat,
                "lng": restaurant.location_coordinates.long,
                "address": restaurant.full_address,
            },
            "drop": {
                # Address.location is stored as [lat, lng], not GeoJSON - see
                # the matching note in celery_worker.py's offer payload.
                "lat": drop.location[0] if drop and drop.location else None,
                "lng": drop.location[1] if drop and drop.location else None,
                "address": drop.full_address if drop else None,
            },
            "stage": "out_for_delivery" if restaurant_order.status == OrderStatus.OUT_FOR_DELIVERY else "assigned",
        }
    }


@router.put('/status')
async def update_partner_status(
    payload: PartnerStatusUpdatePayload,
    request: Request,
    user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can update their status.")),
):
    partner = await _get_partner(user['id'])
    if not partner:
        return NotFoundError('Delivery partner profile not found')

    redis = request.app.state.redis
    partner_id = str(user['id'])

    if payload.status == "online":
        active = await RestaurantOrder.find_one(
            RestaurantOrder.delivery_partner == DBRef("delivery_partners", partner.id),
            In(RestaurantOrder.status, [OrderStatus.DRIVER_ASSIGNED, OrderStatus.OUT_FOR_DELIVERY]),
        )
        if active:
            return ConflictError('Cannot go online while on an active delivery')
        await geo_service.mark_online(redis, partner_id, payload.lng, payload.lat)
    else:
        await geo_service.mark_offline(redis, partner_id)

    return {"message": "Status updated", "partner_id": partner_id, "status": payload.status}


@router.post('/location')
async def ping_location(
    payload: LocationPingPayload,
    request: Request,
    user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can update their location.")),
):
    partner = await _get_partner(user['id'])
    if not partner:
        return NotFoundError('Delivery partner profile not found')

    redis = request.app.state.redis
    partner_id = str(user['id'])

    status = await geo_service.get_status(redis, partner_id)
    if status == geo_service.PartnerStatus.BUSY.value:
        return BadRequestError('Location pings are not accepted mid-delivery, write to Firebase tracking instead')

    await geo_service.ping_location(redis, partner_id, payload.lng, payload.lat)
    return {"message": "Location updated", "partner_id": partner_id}


@router.post('/orders/{restaurant_order_id}/accept')
async def accept_offer(
    restaurant_order_id: str,
    request: Request,
    user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can accept offers.")),
):
    partner = await _get_partner(user['id'])
    if not partner:
        return NotFoundError('Delivery partner profile not found')

    now = datetime.now(timezone.utc)
    collection = RestaurantOrder.get_pymongo_collection()
    updated = await collection.find_one_and_update(
        {
            "_id": ObjectId(restaurant_order_id),
            "delivery_partner": None,
            "status": OrderStatus.READY_FOR_PICKUP.value,
        },
        {
            "$set": {
                "delivery_partner": DBRef("delivery_partners", partner.id),
                "status": OrderStatus.DRIVER_ASSIGNED.value,
            },
            "$push": {"update_status": {"status": OrderStatus.DRIVER_ASSIGNED.value, "timestamp": now}},
        },
        return_document=ReturnDocument.AFTER,
    )
    if updated is None:
        return ConflictError('This order has already been assigned to another partner')

    restaurant_order = await RestaurantOrder.get(restaurant_order_id)
    await sync_parent_order_status(restaurant_order.order.ref.id)

    redis = request.app.state.redis
    partner_id = str(user['id'])
    await geo_service.mark_busy(redis, partner_id)

    offered = await geo_service.get_offered_partners(redis, restaurant_order_id)
    app = request.app.state.firebase_app
    await firebase_service.clear_offers_for_order(app, offered, restaurant_order_id)
    await geo_service.clear_offer_tracking(redis, restaurant_order_id)

    restaurant = await restaurant_order.restaurant.fetch()
    parent_order = await Order.get(restaurant_order.order.ref.id)
    drop = restaurant_order.delivery_address

    await firebase_service.init_tracking_node(app, restaurant_order_id, {
        "restaurant_order_id": restaurant_order_id,
        "delivery_partner_id": partner_id,
        "customer_id": str(parent_order.user.ref.id) if parent_order else None,
        "restaurant": {
            "name": restaurant.name,
            "lat": restaurant.location_coordinates.lat,
            "lng": restaurant.location_coordinates.long,
        },
        "drop": {
            "address": drop.full_address if drop else None,
            # Address.location is stored as [lat, lng], not GeoJSON - see the
            # matching note in celery_worker.py's offer payload.
            "lat": drop.location[0] if drop and drop.location else None,
            "lng": drop.location[1] if drop and drop.location else None,
        },
        "status": "assigned",
        "location": None,
        "assigned_at": now.isoformat(),
    })

    return {"message": "Offer accepted", "restaurant_order_id": restaurant_order_id, "status": "driver_assigned"}


@router.post('/orders/{restaurant_order_id}/cancel')
async def cancel_accepted_delivery(
    restaurant_order_id: str,
    request: Request,
    user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can cancel an accepted delivery.")),
):
    """Lets a partner back out of an order they already accepted but haven't
    picked up yet (e.g. stuck in traffic) - reverts to READY_FOR_PICKUP and
    re-triggers matching, mirroring what reject_offer does pre-acceptance."""
    partner = await _get_partner(user['id'])
    if not partner:
        return NotFoundError('Delivery partner profile not found')

    restaurant_order = await RestaurantOrder.get(restaurant_order_id)
    if not restaurant_order:
        return NotFoundError('Order not found')
    if not restaurant_order.delivery_partner or restaurant_order.delivery_partner.ref.id != partner.id:
        return UnauthorizedError('This order is not assigned to you')
    if restaurant_order.status != OrderStatus.DRIVER_ASSIGNED:
        return ValidationMismatchError(
            f'Cannot cancel from status "{restaurant_order.status.value}"',
            'STATUS_TRANSITION_INVALID',
            {'current_status': restaurant_order.status.value},
        )

    now = datetime.now(timezone.utc)
    restaurant_order.status = OrderStatus.READY_FOR_PICKUP
    restaurant_order.delivery_partner = None
    restaurant_order.update_status.append(StatusUpdate(status=OrderStatus.READY_FOR_PICKUP, timestamp=now))
    await restaurant_order.save()
    await sync_parent_order_status(restaurant_order.order.ref.id)

    redis = request.app.state.redis
    partner_id = str(user['id'])
    await geo_service.mark_online(redis, partner_id)
    await firebase_service.cleanup_tracking_node(request.app.state.firebase_app, restaurant_order_id)

    from ....services.celery_worker import OFFER_TIMEOUT_SECONDS, MAX_ROUNDS, process_delivery_assignment_task
    # Keep this partner out of the very next offer round - they just backed
    # out, re-offering them the same order immediately would be pointless.
    await geo_service.record_offered_partners(
        redis, restaurant_order_id, [partner_id], ttl_seconds=OFFER_TIMEOUT_SECONDS * (MAX_ROUNDS + 1)
    )
    process_delivery_assignment_task.delay(restaurant_order_id, round_number=0)

    return {
        "message": "Delivery cancelled, order returned to the pool",
        "restaurant_order_id": restaurant_order_id,
        "status": "ready_for_pickup",
    }


@router.post('/orders/{restaurant_order_id}/reject')
async def reject_offer(
    restaurant_order_id: str,
    request: Request,
    user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can reject offers.")),
):
    partner = await _get_partner(user['id'])
    if not partner:
        return NotFoundError('Delivery partner profile not found')

    redis = request.app.state.redis
    partner_id = str(user['id'])

    await geo_service.remove_offered_partner(redis, restaurant_order_id, partner_id)
    await firebase_service.clear_offer(request.app.state.firebase_app, partner_id, restaurant_order_id)

    remaining = await geo_service.get_offered_partners(redis, restaurant_order_id)
    if not remaining:
        restaurant_order = await RestaurantOrder.get(restaurant_order_id)
        if restaurant_order and restaurant_order.delivery_partner is None and restaurant_order.status == OrderStatus.READY_FOR_PICKUP:
            from ....services.celery_worker import process_delivery_assignment_task
            process_delivery_assignment_task.delay(restaurant_order_id, round_number=1)

    return {"message": "Offer declined"}


@router.put('/orders/{restaurant_order_id}/picked-up')
async def mark_picked_up(
    restaurant_order_id: str,
    request: Request,
    user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can update pickup status.")),
):
    partner = await _get_partner(user['id'])
    if not partner:
        return NotFoundError('Delivery partner profile not found')

    restaurant_order = await RestaurantOrder.get(restaurant_order_id)
    if not restaurant_order:
        return NotFoundError('Order not found')
    if not restaurant_order.delivery_partner or restaurant_order.delivery_partner.ref.id != partner.id:
        return UnauthorizedError('This order is not assigned to you')
    if restaurant_order.status != OrderStatus.DRIVER_ASSIGNED:
        return ValidationMismatchError(
            f'Cannot mark picked up from status "{restaurant_order.status.value}"',
            'STATUS_TRANSITION_INVALID',
            {'current_status': restaurant_order.status.value},
        )

    now = datetime.now(timezone.utc)
    restaurant_order.status = OrderStatus.OUT_FOR_DELIVERY
    restaurant_order.update_status.append(StatusUpdate(status=OrderStatus.OUT_FOR_DELIVERY, timestamp=now))
    await restaurant_order.save()
    await sync_parent_order_status(restaurant_order.order.ref.id)

    await firebase_service.update_tracking_status(request.app.state.firebase_app, restaurant_order_id, "out_for_delivery")

    return {"message": "Order picked up", "restaurant_order_id": restaurant_order_id, "status": "out_for_delivery"}


@router.put('/orders/{restaurant_order_id}/delivered')
async def mark_delivered(
    restaurant_order_id: str,
    payload: DeliveredConfirmPayload,
    request: Request,
    user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can mark orders delivered.")),
):
    partner = await _get_partner(user['id'])
    if not partner:
        return NotFoundError('Delivery partner profile not found')

    restaurant_order = await RestaurantOrder.get(restaurant_order_id)
    if not restaurant_order:
        return NotFoundError('Order not found')
    if not restaurant_order.delivery_partner or restaurant_order.delivery_partner.ref.id != partner.id:
        return UnauthorizedError('This order is not assigned to you')
    if restaurant_order.status != OrderStatus.OUT_FOR_DELIVERY:
        return ValidationMismatchError(
            f'Cannot mark delivered from status "{restaurant_order.status.value}"',
            'STATUS_TRANSITION_INVALID',
            {'current_status': restaurant_order.status.value},
        )
    if payload.otp != restaurant_order.otp:
        return BadRequestError('Invalid OTP')

    now = datetime.now(timezone.utc)
    restaurant_order.status = OrderStatus.DELIVERED
    restaurant_order.delivery_time = now
    restaurant_order.update_status.append(StatusUpdate(status=OrderStatus.DELIVERED, timestamp=now))
    await restaurant_order.save()
    await sync_parent_order_status(restaurant_order.order.ref.id)

    redis = request.app.state.redis
    await geo_service.mark_online(redis, str(user['id']))
    await firebase_service.cleanup_tracking_node(request.app.state.firebase_app, restaurant_order_id)

    return {"message": "Order delivered", "restaurant_order_id": restaurant_order_id, "status": "delivered"}
