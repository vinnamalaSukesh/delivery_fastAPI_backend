from fastapi.responses import JSONResponse 

def APIException(message):
    return JSONResponse( status_code=400, content={"detail": message}, headers={"WWW-Authenticate": "Bearer"})

def UnprocessableEntityError(message):
    return JSONResponse( status_code=422, content={"detail": message}, headers={"WWW-Authenticate": "Bearer"})

def NotFoundError(message):
    return JSONResponse( status_code=404, content={"detail": message}, headers={"WWW-Authenticate": "Bearer"})

def UnauthorizedError(message):
    return JSONResponse( status_code=401, content={"detail": message}, headers={"WWW-Authenticate": "Bearer"})

def ConflictError(message):
    return JSONResponse( status_code=409, content={"detail": message}, headers={"WWW-Authenticate": "Bearer"})

def InternalServerError(message):
    return JSONResponse( status_code=500, content={"detail": message}, headers={"WWW-Authenticate": "Bearer"})

def BadRequestError(message):
    return JSONResponse( status_code=400, content={"detail": message}, headers={"WWW-Authenticate": "Bearer"})

def ValidationMismatchError(message, code, data=None):
    """422 error carrying a machine-readable `code` so the frontend can decide
    what to invalidate (e.g. MENU_MISMATCH / COUPON_MISMATCH / WALLET_MISMATCH)
    and show the `detail` as a toast. `data` holds the server-authoritative values."""
    return JSONResponse(
        status_code=422,
        content={"detail": message, "code": code, "data": data or {}},
        headers={"WWW-Authenticate": "Bearer"},
    )