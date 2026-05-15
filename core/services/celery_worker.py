import os
from celery import Celery
from datetime import datetime, timedelta, timezone
import asyncio
from fastapi_mail import FastMail, MessageSchema, ConnectionConfig, MessageType
from ..config import settings

def get_redis_url():
    """
    Get Redis URL with priority:
    1. CELERY_BROKER_URL environment variable (for Docker/custom setups)
    2. Individual Redis config from environment (for localhost setup)
    3. Default localhost
    """
    # Check if explicit broker URL is set (Docker or external)
    if settings.celery_broker_url:
        return settings.celery_broker_url
    
    # Build from individual components (localhost setup)
    protocol = "rediss" if settings.redis_ssl else "redis"

    if settings.redis_password:
        auth = f"{settings.redis_username}:{settings.redis_password}" if settings.redis_username else f":{settings.redis_password}"
        return f"{protocol}://{auth}@{settings.redis_host}:{settings.redis_port}/0"
    else:
        return f"{protocol}://{settings.redis_host}:{settings.redis_port}/0"

REDIS_URL = get_redis_url()
celery_app = Celery("worker", broker=REDIS_URL, backend=REDIS_URL)

# FastMail configuration for Gmail with optimizations
mail_conf = ConnectionConfig(
    MAIL_USERNAME = "sukeshreddy319@gmail.com",
    MAIL_PASSWORD = "hywz olwo orcj mgpl",
    MAIL_FROM = "sukeshreddy319@gmail.com",
    MAIL_PORT = 587,
    MAIL_SERVER = "smtp.gmail.com",
    MAIL_STARTTLS = True,
    MAIL_SSL_TLS = False,
    USE_CREDENTIALS = True,
    VALIDATE_CERTS = True,
    TIMEOUT = 60  # Add timeout to prevent hanging
)

# Create a global FastMail instance to reuse connections
fm = FastMail(mail_conf)

@celery_app.task(name="core.services.celery_worker.send_welcome_email_task")
def send_welcome_email_task(to_email: str, name: str):
    subject = "Welcome to the Platform"
    body_content = f"Hello {name},<br><br>Welcome to our platform! Your seller account is ready."
    
    message = MessageSchema(
        subject=subject,
        recipients=[to_email],
        body=body_content,
        subtype=MessageType.html
    )
    
    async def send_async():
        await fm.send_message(message)
        
    asyncio.run(send_async())
    return f"SUCCESS: Email sent to {to_email}"

@celery_app.task(name="core.services.celery_worker.send_gmail_task")
def send_gmail_task(email_to: str, subject: str, body_content: str):
    import time
    start_time = time.time()
    
    message = MessageSchema(
        subject=subject,
        recipients=[email_to],
        body=body_content,
        subtype=MessageType.html
    )
    
    async def send_async():
        await fm.send_message(message)
    
    # Use asyncio.run for better performance
    asyncio.run(send_async())
    
    end_time = time.time()
    execution_time = end_time - start_time
    return f"Gmail sent successfully to {email_to} in {execution_time:.2f} seconds"

celery_app.conf.beat_schedule = {
    "sync-user-segments-every-2-min": {
        "task": "core.services.celery_worker.update_user_coupon_assignments", # Update the path!
        "schedule": 120.0, # 120 seconds = 2 minutes
    },
}
celery_app.conf.timezone = 'UTC'

@celery_app.task(name="core.services.celery_worker.update_user_coupon_assignments")
def update_user_coupon_assignments():
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    
    return loop.run_until_complete(run_update_logic())

async def run_update_logic():
    # Import database models only when needed (not at module level)
    from ..database import init_db
    from ..common.models.auth import User
    from ..common.models.order import Order
    from ..common.models.coupons import UserSegments
    
    await init_db()  # Ensure DB is initialized
    now = datetime.now(timezone.utc)
    
    HIGH_SPENDER_LIMIT = 5000.0
    FREQUENT_BUYER_LIMIT = 10
    BUDGET_SHOPPER_LIMIT = 300.0
    NEW_USER_DAYS = 7

    pipeline = [
        {
            "$group": {
                "_id": "$user.$id", 
                "total_spent": {"$sum": "$final_price"},
                "order_count": {"$sum": 1},
                "last_order_date": {"$max": "$created_at"},
                "avg_order_value": {"$avg": "$final_price"},
                "cancelled_victim_count": {
                    "$sum": {
                        "$cond": [
                            {
                                "$and": [
                                    {"$eq": ["$status", "CANCELLED"]},
                                    {"$ne": ["$refund_reason", "User Cancelled"]}
                                ]
                            }, 1, 0
                        ]
                    }
                }
            }
        }
    ]
    
    # FIX: Use get_pymongo_collection()
    # In Beanie/Motor, .aggregate() is NOT awaited, but .to_list() IS.
    collection = Order.get_pymongo_collection()
    cursor = collection.aggregate(pipeline)
    order_stats = await cursor.to_list(length=None)
    
    stats_map = {str(stat["_id"]): stat for stat in order_stats}
    users = await User.find_all().to_list()

    for user in users:
        new_segments = set()
        user_id_str = str(user.id)
        stats = stats_map.get(user_id_str)

        if user.created_at:
            created_at = user.created_at.replace(tzinfo=timezone.utc) if user.created_at.tzinfo is None else user.created_at
            if created_at > (now - timedelta(days=NEW_USER_DAYS)):
                new_segments.add(UserSegments.NEW_USERS)

        if stats:
            last_order = stats["last_order_date"]
            if last_order.tzinfo is None:
                last_order = last_order.replace(tzinfo=timezone.utc)
            
            days_since_last_order = (now - last_order).days

            if stats["total_spent"] >= HIGH_SPENDER_LIMIT:
                new_segments.add(UserSegments.HIGH_SPENDERS)
            if stats["order_count"] >= FREQUENT_BUYER_LIMIT:
                new_segments.add(UserSegments.FREQUENT_BUYERS)
            if days_since_last_order <= 7:
                new_segments.add(UserSegments.ACTIVE_USERS)
            if 15 <= days_since_last_order < 30:
                new_segments.add(UserSegments.DORMANT_15DAYS)
            if days_since_last_order >= 30:
                new_segments.add(UserSegments.CHURN_RISK_30_DAYS)
            if stats["avg_order_value"] <= BUDGET_SHOPPER_LIMIT:
                new_segments.add(UserSegments.BUDGET_SHOPPERS)
            if stats["cancelled_victim_count"] > 0:
                new_segments.add(UserSegments.ORDER_CANCELLED_VICTIMS)

        target_segments = list(new_segments)
        current_segments = user.user_segments or []
        
        if set(current_segments) != set(target_segments):
            user.user_segments = target_segments
            # FIX: You MUST await the save operation
            await user.save() 

    return f"Updated segments for {len(users)} users."