from ..common.models.auth import User, Role
from ..config import settings
from datetime import datetime
import bcrypt

async def seed_super_admin():
    if not(settings.super_admin_email and settings.super_admin_password and settings.super_admin_phone):
        print("Super admin credentials are not fully set in the configuration.")
        return
    existing_admin = await User.find_one(User.email == settings.super_admin_email)
    
    if existing_admin:
        print("Super admin already exists.")
        return
    super_admin = User(
        name = settings.super_admin_name,
        email=settings.super_admin_email,
        hashed_password= bcrypt.hashpw(settings.super_admin_password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8'),
        phone=settings.super_admin_phone,
        roles=[Role.SUPER_ADMIN, Role.CUSTOMER],
        is_active=True,
        created_at=datetime.utcnow()
    )
    await super_admin.save()
    print("Super admin created successfully.")