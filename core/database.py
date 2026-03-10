from beanie import init_beanie
from motor.motor_asyncio import AsyncIOMotorClient
from .config import settings
from .common.models.auth import *
from .common.models.globals import *
from .common.models.store import *
from .food.models.restaurant import *
from .food.models.menu import *
from .common.models.bank import *
from .common.models.cart import *
from .common.models.order import *
from .common.models.address import *
from .common.models.review import *

from logging import getLogger

logger = getLogger(__name__)

client = None
MODELS = [User, Config, Region, BankDetails, Address,
         Restaurant, StaffRoles,
         GlobalMenu, MenuCategories, MenuItem, GlobalCatalog,
         Cart, Order, RestaurantOrder, TableReservation, PaymentTransaction, Review, ItemRating
        ]

async def init_db():
    try:
        client = AsyncIOMotorClient(
            settings.database_url,
            serverSelectionTimeoutMS=5000, 
            connectTimeoutMS=10000,
            maxPoolSize=settings.max_connections_count,
            minPoolSize=settings.min_connections_count,
            retryWrites=True,
            retryReads=True,
            
            appName=settings.app_name 
        )

        await client.admin.command('ping')
        await init_beanie(
            database=client[settings.database_name],
            document_models=MODELS
        )
    except Exception as e:
        logger.error(f"❌ Database initialization failed: {e}")
        raise e

def get_client():
    global client
    if client is None:
        client = AsyncIOMotorClient(settings.database_url)
    return client

def get_db():
    client = get_client()
    return client[settings.database_name]