from fastapi import Depends, HTTPException
from .jwt import getCurrentUserId


def require_role(*allowed_roles: str, message: str = "errors.unauthorized_access"):
    """Route dependency that gates access to the given roles.

    Usage: `user = Depends(require_role(Role.ADMIN))`. Raises 401 the same
    way the hand-written `if not user or Role.X not in user['roles']: return
    UnauthorizedError(...)` checks did, so it's a drop-in replacement — the
    matched `user` dict (id/roles/email/phone/name) is still returned for the
    route body to use.
    """
    async def checker(user: dict = Depends(getCurrentUserId)):
        if not user or not any(role in (user.get('roles') or []) for role in allowed_roles):
            raise HTTPException(status_code=401, detail=message, headers={"WWW-Authenticate": "Bearer"})
        return user
    return checker
