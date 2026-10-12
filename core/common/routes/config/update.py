from fastapi import APIRouter, Depends
from ...models.globals import Config
from ...models.auth import Role
from ....services.audit import log_admin_action
from ....services.auth_dependencies import require_role

router = APIRouter()

@router.put("/config")
async def update_config(updated_config: Config, user=Depends(require_role(Role.SUPER_ADMIN, message="Only super admins can update config."))):
    config = await Config.get_fresh()

    # Only apply fields the client actually sent. `Config` gives every field a default,
    # so a partial payload (stale frontend cache, a race with the initial GET, a future
    # form that only covers some sections) would otherwise silently reset every omitted
    # field - including stored secrets - back to its default on save.
    for field, value in updated_config.model_dump(exclude_unset=True, exclude={"id"}).items():
        setattr(config, field, value)

    await config.save()
    await Config.cache_write(config)
    await log_admin_action(
        user, action="config.update", entity_type="config", entity_id=config.id,
        description="Updated global platform configuration"
    )
    return config