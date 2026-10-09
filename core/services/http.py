from functools import partial
from fastapi.responses import JSONResponse
from .i18n import t 

def api_error(status_code, message, **params):
    """Error response with any status code, e.g. `api_error(403, 'errors.forbidden')`.
    `message` is a translation key (or a plain English string with no key yet);
    `params` fill its {{placeholders}}. Translated into the current request's language."""
    return JSONResponse(status_code=status_code, content={"detail": t(message, **params)}, headers={"WWW-Authenticate": "Bearer"})

# Named shortcuts, so existing `return NotFoundError(...)` call sites keep working
APIException = BadRequestError = partial(api_error, 400)
UnauthorizedError = partial(api_error, 401)
NotFoundError = partial(api_error, 404)
ConflictError = partial(api_error, 409)
UnprocessableEntityError = partial(api_error, 422)
InternalServerError = partial(api_error, 500)

def ValidationMismatchError(message, code, data=None, params=None):
    """422 error carrying a machine-readable `code` so the frontend can decide
    what to invalidate (e.g. MENU_MISMATCH / COUPON_MISMATCH / WALLET_MISMATCH)
    and show the `detail` as a toast. `data` holds the server-authoritative values."""
    return JSONResponse(
        status_code=422,
        content={"detail": t(message, **(params or {})), "code": code, "data": data or {}},
        headers={"WWW-Authenticate": "Bearer"},
    )