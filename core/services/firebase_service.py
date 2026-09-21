"""Firebase Realtime DB integration - the channel for pushing delivery offers to
partner apps and for live location tracking during an active delivery (no
websocket layer, no backend-relayed location pings while a partner is busy).

Every function takes the initialized `firebase_admin.App` (`request.app.state.firebase_app`,
or resolved from `firebase_admin.get_app("delivery")` inside Celery tasks) as its
first argument and no-ops with a logged warning when it's `None`, matching how
`app.state.email_service` degrades gracefully when unconfigured.

The Admin SDK's `auth`/`db` calls are synchronous (blocking network I/O), so
every call here is wrapped in `run_in_threadpool` to avoid blocking the event loop.
"""

import logging
from typing import Iterable, Optional

from starlette.concurrency import run_in_threadpool
from firebase_admin import auth as firebase_auth
from firebase_admin import db as firebase_db

logger = logging.getLogger(__name__)


def _ref(app, path: str):
    return firebase_db.reference(path, app=app)


async def mint_custom_token(app, uid: str, claims: Optional[dict] = None) -> Optional[str]:
    if app is None:
        logger.warning("Firebase not configured - cannot mint custom token")
        return None
    token = await run_in_threadpool(firebase_auth.create_custom_token, uid, claims, app=app)
    return token.decode() if isinstance(token, bytes) else token


async def write_offer(app, partner_id: str, restaurant_order_id: str, payload: dict) -> None:
    if app is None:
        logger.warning("Firebase not configured - skipping offer write")
        return
    await run_in_threadpool(lambda: _ref(app, f"/delivery_offers/{partner_id}/{restaurant_order_id}").set(payload))


async def clear_offer(app, partner_id: str, restaurant_order_id: str) -> None:
    if app is None:
        return
    await run_in_threadpool(lambda: _ref(app, f"/delivery_offers/{partner_id}/{restaurant_order_id}").delete())


async def clear_offers_for_order(app, partner_ids: Iterable[str], restaurant_order_id: str) -> None:
    if app is None:
        return
    for partner_id in partner_ids:
        try:
            await clear_offer(app, partner_id, restaurant_order_id)
        except Exception as e:
            logger.warning(f"Failed to clear offer for partner {partner_id} / order {restaurant_order_id}: {e}")


async def init_tracking_node(app, restaurant_order_id: str, payload: dict) -> None:
    if app is None:
        logger.warning("Firebase not configured - skipping tracking node init")
        return
    await run_in_threadpool(lambda: _ref(app, f"/tracking/{restaurant_order_id}").set(payload))


async def update_tracking_status(app, restaurant_order_id: str, status: str) -> None:
    if app is None:
        return
    await run_in_threadpool(lambda: _ref(app, f"/tracking/{restaurant_order_id}/status").set(status))


async def cleanup_tracking_node(app, restaurant_order_id: str) -> None:
    if app is None:
        return
    await run_in_threadpool(lambda: _ref(app, f"/tracking/{restaurant_order_id}").delete())
