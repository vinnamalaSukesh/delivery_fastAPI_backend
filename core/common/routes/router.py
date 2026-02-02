from fastapi import APIRouter
router = APIRouter()

from .auth.create_update_routes import router as auth_update_router
from .auth.get_routes import router as auth_get_router
auth_router = APIRouter(prefix='/auth', tags=['Authentication'])
auth_router.include_router(auth_update_router)
auth_router.include_router(auth_get_router)

from .admin.create_update_routes import router as admin_update_router
from .admin.get_routes import router as admin_get_router
admin_router = APIRouter(prefix='/admin', tags=['Admin Operations'])
admin_router.include_router(admin_update_router)
admin_router.include_router(admin_get_router)

from .config.get_routes import router as config_get_router
from .config.update import router as config_update_router
router.include_router(config_get_router)
router.include_router(config_update_router)

router.include_router(auth_router)
router.include_router(admin_router)