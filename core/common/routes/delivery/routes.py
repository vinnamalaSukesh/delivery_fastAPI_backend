"""Delivery-partner self-service endpoints: going online/offline, pinging live
location, and moving an assigned order through pickup -> out-for-delivery ->
delivered. All gated to Role.DELIVERY_PERSON.

Matching/offer broadcast lives in core/services/celery_worker.py
(process_delivery_assignment_task); this file only handles what a partner's
app calls directly.
"""

import logging
from datetime import datetime, timezone

from bson import DBRef, ObjectId
from beanie import PydanticObjectId
from beanie.operators import In
from fastapi import APIRouter, Depends, HTTPException, Request
from pymongo import ReturnDocument

from ....services.auth_dependencies import require_role
from ....services.http import *
from ....services import geo_service, firebase_service, maps_service
from ...models.auth import DeliveryPartner, OnboardingStatus, Role
from ...models.order import Order, OrderStatus, StatusUpdate
from ...models.delivery_offer import DeliveryOffer, OfferOutcome
from ...schemas.delivery import DeliveredConfirmPayload, LocationPingPayload, PartnerStatusUpdatePayload

router = APIRouter()
logger = logging.getLogger(__name__)

# How close the rider must be to the restaurant to mark an order picked up.
PICKUP_MAX_DISTANCE_M = 300
# A location older than this is treated as missing (the check is skipped, not failed).
PICKUP_LOCATION_MAX_AGE_S = 120


async def _get_partner(user_id: PydanticObjectId):
    """The partner's profile, for order operations. Pending, rejected and suspended
    partners can log in and use the onboarding routes, but never get past here."""
    partner = await DeliveryPartner.find_one(DeliveryPartner.user == DBRef("users", user_id))
    if partner and partner.onboarding_status != OnboardingStatus.APPROVED:
        raise HTTPException(
            status_code=403,
            detail=f"Your account is {partner.onboarding_status.value.replace('_', ' ')}. Orders are available once it is approved.",
        )
    return partner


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

    order = await Order.find_one(
        Order.delivery_partner == DBRef("delivery_partners", partner.id),
        In(Order.status, [OrderStatus.DRIVER_ASSIGNED, OrderStatus.OUT_FOR_DELIVERY]),
    )
    if not order:
        return {"active_order": None}

    restaurant = await order.restaurant.fetch()
    drop = await order.load_delivery_address()

    return {
        "active_order": {
            "order_id": str(order.id),
            "restaurant_id": str(restaurant.id),
            "restaurant_name": restaurant.name,
            "pickup": {
                "lat": restaurant.location_coordinates.lat,
                "lng": restaurant.location_coordinates.long,
                "address": restaurant.full_address,
            },
            "drop": {
                "lat": drop.location.lat if drop and drop.location else None,
                "lng": drop.location.long if drop and drop.location else None,
                "address": drop.full_address if drop else None,
            },
            "stage": "out_for_delivery" if order.status == OrderStatus.OUT_FOR_DELIVERY else "assigned",
            "contact_name": order.contact_name,
            "contact_phone": order.contact_phone,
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
        active = await Order.find_one(
            Order.delivery_partner == DBRef("delivery_partners", partner.id),
            In(Order.status, [OrderStatus.DRIVER_ASSIGNED, OrderStatus.OUT_FOR_DELIVERY]),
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


@router.post('/orders/{order_id}/accept')
async def accept_offer(
    order_id: str,
    request: Request,
    user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can accept offers.")),
):
    partner = await _get_partner(user['id'])
    if not partner:
        return NotFoundError('Delivery partner profile not found')

    now = datetime.now(timezone.utc)
    collection = Order.get_pymongo_collection()
    updated = await collection.find_one_and_update(
        {
            "_id": ObjectId(order_id),
            "delivery_partner": None,
            "status": OrderStatus.READY_FOR_PICKUP.value,
        },
        {
            "$set": {
                "delivery_partner": DBRef("delivery_partners", partner.id),
                "status": OrderStatus.DRIVER_ASSIGNED.value,
                "updated_at": now,
            },
            "$push": {"update_status": {"status": OrderStatus.DRIVER_ASSIGNED.value, "timestamp": now}},
        },
        return_document=ReturnDocument.AFTER,
    )
    if updated is None:
        return ConflictError('This order has already been assigned to another partner')

    order = await Order.get(order_id)

    await DeliveryOffer.find(
        DeliveryOffer.order_id == order.id,
        DeliveryOffer.partner_id == user['id'],
        DeliveryOffer.outcome == OfferOutcome.OFFERED,
    ).update({"$set": {"outcome": OfferOutcome.ACCEPTED.value, "responded_at": now}})
    # Everyone else still holding an open offer for this order lost the race.
    await DeliveryOffer.find(
        DeliveryOffer.order_id == order.id,
        DeliveryOffer.outcome == OfferOutcome.OFFERED,
    ).update({"$set": {"outcome": OfferOutcome.EXPIRED.value}})

    redis = request.app.state.redis
    partner_id = str(user['id'])
    await geo_service.mark_busy(redis, partner_id)

    offered = await geo_service.get_offered_partners(redis, order_id)
    app = request.app.state.firebase_app
    await firebase_service.clear_offers_for_order(app, offered, order_id)
    await geo_service.clear_offer_tracking(redis, order_id)

    restaurant = await order.restaurant.fetch()
    drop = await order.load_delivery_address()

    await firebase_service.init_tracking_node(app, order_id, {
        "order_id": order_id,
        "delivery_partner_id": partner_id,
        "customer_id": str(order.user.ref.id),
        "restaurant": {
            "name": restaurant.name,
            "lat": restaurant.location_coordinates.lat,
            "lng": restaurant.location_coordinates.long,
        },
        "drop": {
            "address": drop.full_address if drop else None,
            "lat": drop.location.lat if drop and drop.location else None,
            "lng": drop.location.long if drop and drop.location else None,
        },
        "status": "assigned",
        "location": None,
        "assigned_at": now.isoformat(),
    })

    return {"message": "Offer accepted", "order_id": order_id, "status": "driver_assigned"}


@router.post('/orders/{order_id}/cancel')
async def cancel_accepted_delivery(
    order_id: str,
    request: Request,
    user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can cancel an accepted delivery.")),
):
    """Lets a partner back out of an order they already accepted but haven't
    picked up yet (e.g. stuck in traffic) - reverts to READY_FOR_PICKUP and
    re-triggers matching, mirroring what reject_offer does pre-acceptance."""
    partner = await _get_partner(user['id'])
    if not partner:
        return NotFoundError('Delivery partner profile not found')

    order = await Order.get(order_id)
    if not order:
        return NotFoundError('Order not found')
    if not order.delivery_partner or order.delivery_partner.ref.id != partner.id:
        return UnauthorizedError('This order is not assigned to you')
    if order.status != OrderStatus.DRIVER_ASSIGNED:
        return ValidationMismatchError(
            f'Cannot cancel from status "{order.status.value}"',
            'STATUS_TRANSITION_INVALID',
            {'current_status': order.status.value},
        )

    now = datetime.now(timezone.utc)
    order.status = OrderStatus.READY_FOR_PICKUP
    order.delivery_partner = None
    order.updated_at = now
    order.update_status.append(StatusUpdate(status=OrderStatus.READY_FOR_PICKUP, timestamp=now))
    await order.save()

    await DeliveryOffer.find(
        DeliveryOffer.order_id == order.id,
        DeliveryOffer.partner_id == user['id'],
        DeliveryOffer.outcome == OfferOutcome.ACCEPTED,
    ).update({"$set": {"outcome": OfferOutcome.CANCELLED_AFTER_ACCEPT.value, "responded_at": now}})

    redis = request.app.state.redis
    partner_id = str(user['id'])
    await geo_service.mark_online(redis, partner_id)
    await firebase_service.cleanup_tracking_node(request.app.state.firebase_app, order_id)

    from ....services.celery_worker import OFFER_TIMEOUT_SECONDS, MAX_ROUNDS, process_delivery_assignment_task
    # Keep this partner out of the very next offer round - they just backed
    # out, re-offering them the same order immediately would be pointless.
    await geo_service.record_offered_partners(
        redis, order_id, [partner_id], ttl_seconds=OFFER_TIMEOUT_SECONDS * (MAX_ROUNDS + 1)
    )
    process_delivery_assignment_task.delay(order_id, round_number=0)

    return {
        "message": "Delivery cancelled, order returned to the pool",
        "order_id": order_id,
        "status": "ready_for_pickup",
    }

@router.post('/orders/{order_id}/reject')
async def reject_offer(
    order_id: str,
    request: Request,
    user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can reject offers.")),
):
    partner = await _get_partner(user['id'])
    if not partner:
        return NotFoundError('Delivery partner profile not found')

    redis = request.app.state.redis
    partner_id = str(user['id'])

    await DeliveryOffer.find(
        DeliveryOffer.order_id == PydanticObjectId(order_id),
        DeliveryOffer.partner_id == user['id'],
        DeliveryOffer.outcome == OfferOutcome.OFFERED,
    ).update({"$set": {"outcome": OfferOutcome.REJECTED.value, "responded_at": datetime.now(timezone.utc)}})

    await geo_service.remove_offered_partner(redis, order_id, partner_id)
    await firebase_service.clear_offer(request.app.state.firebase_app, partner_id, order_id)

    remaining = await geo_service.get_offered_partners(redis, order_id)
    if not remaining:
        order = await Order.get(order_id)
        if order and order.delivery_partner is None and order.status == OrderStatus.READY_FOR_PICKUP:
            from ....services.celery_worker import process_delivery_assignment_task
            process_delivery_assignment_task.delay(order_id, round_number=1)

    return {"message": "Offer declined"}


@router.put('/orders/{order_id}/picked-up')
async def mark_picked_up(
    order_id: str,
    request: Request,
    user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can update pickup status.")),
):
    partner = await _get_partner(user['id'])
    if not partner:
        return NotFoundError('Delivery partner profile not found')

    order = await Order.get(order_id)
    if not order:
        return NotFoundError('Order not found')
    if not order.delivery_partner or order.delivery_partner.ref.id != partner.id:
        return UnauthorizedError('This order is not assigned to you')
    if order.status != OrderStatus.DRIVER_ASSIGNED:
        return ValidationMismatchError(
            f'Cannot mark picked up from status "{order.status.value}"',
            'STATUS_TRANSITION_INVALID',
            {'current_status': order.status.value},
        )

    # The rider must be at the restaurant. A missing, stale or unreadable location
    # skips the check (and is logged) so a GPS glitch can't block a real pickup.
    restaurant = await order.restaurant.fetch()
    last = await firebase_service.get_tracking_location(request.app.state.firebase_app, order_id)
    age = None
    try:
        if last and last.get("lat") is not None and last.get("lng") is not None:
            updated_at = datetime.fromisoformat(last["updated_at"].replace("Z", "+00:00"))
            age = (datetime.now(timezone.utc) - updated_at).total_seconds()
    except (KeyError, TypeError, ValueError):
        age = None
    if age is not None and age <= PICKUP_LOCATION_MAX_AGE_S:
        metres = maps_service.haversine_km(
            (last["lat"], last["lng"]),
            (restaurant.location_coordinates.lat, restaurant.location_coordinates.long),
        ) * 1000
        if metres > PICKUP_MAX_DISTANCE_M:
            return BadRequestError(
                f'You are {round(metres)} m from the restaurant. '
                f'Get within {PICKUP_MAX_DISTANCE_M} m to mark pickup.'
            )
    else:
        logger.warning(f"Pickup distance check skipped for order {order_id}: no recent rider location")

    now = datetime.now(timezone.utc)
    order.status = OrderStatus.OUT_FOR_DELIVERY
    order.updated_at = now
    order.update_status.append(StatusUpdate(status=OrderStatus.OUT_FOR_DELIVERY, timestamp=now))
    await order.save()

    await firebase_service.update_tracking_status(request.app.state.firebase_app, order_id, "out_for_delivery")

    return {"message": "Order picked up", "order_id": order_id, "status": "out_for_delivery"}


@router.put('/orders/{order_id}/delivered')
async def mark_delivered(
    order_id: str,
    payload: DeliveredConfirmPayload,
    request: Request,
    user=Depends(require_role(Role.DELIVERY_PERSON, message="Only delivery partners can mark orders delivered.")),
):
    partner = await _get_partner(user['id'])
    if not partner:
        return NotFoundError('Delivery partner profile not found')

    order = await Order.get(order_id)
    if not order:
        return NotFoundError('Order not found')
    if not order.delivery_partner or order.delivery_partner.ref.id != partner.id:
        return UnauthorizedError('This order is not assigned to you')
    if order.status != OrderStatus.OUT_FOR_DELIVERY:
        return ValidationMismatchError(
            f'Cannot mark delivered from status "{order.status.value}"',
            'STATUS_TRANSITION_INVALID',
            {'current_status': order.status.value},
        )
    if payload.otp != order.otp:
        return BadRequestError('Invalid OTP')

    now = datetime.now(timezone.utc)
    order.status = OrderStatus.DELIVERED
    order.delivery_time = now
    order.updated_at = now
    order.update_status.append(StatusUpdate(status=OrderStatus.DELIVERED, timestamp=now))
    await order.save()

    partner.total_trips = (partner.total_trips or 0) + 1
    await partner.save()

    await DeliveryOffer.find(
        DeliveryOffer.order_id == order.id,
        DeliveryOffer.partner_id == user['id'],
        DeliveryOffer.outcome == OfferOutcome.ACCEPTED,
    ).update({"$set": {"outcome": OfferOutcome.COMPLETED.value, "responded_at": now}})

    redis = request.app.state.redis
    await geo_service.mark_online(redis, str(user['id']))
    await firebase_service.cleanup_tracking_node(request.app.state.firebase_app, order_id)

    return {"message": "Order delivered", "order_id": order_id, "status": "delivered"}
