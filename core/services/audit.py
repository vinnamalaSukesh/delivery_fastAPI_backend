from datetime import datetime, timezone
from typing import Optional
from beanie import PydanticObjectId
from ..common.models.audit_log import AuditLog


async def log_admin_action(
    actor: dict,
    action: str,
    entity_type: str,
    entity_id: Optional[PydanticObjectId | str] = None,
    description: str = "",
    actor_role: Optional[str] = None,
):
    """Record an admin-panel action to the audit trail.

    `actor` is the dict returned by getCurrentUserId. `actor_role` lets the
    caller record which role justified the action (an actor can hold several
    roles); defaults to the highest-privilege role present.
    """
    roles = actor.get("roles") or []
    role = actor_role or ("super_admin" if "super_admin" in roles else "admin" if "admin" in roles else (roles[0] if roles else "unknown"))

    await AuditLog(
        actor_id=PydanticObjectId(actor["id"]),
        actor_name=actor.get("name"),
        actor_role=role,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id else None,
        description=description,
        created_at=datetime.now(timezone.utc),
    ).insert()
