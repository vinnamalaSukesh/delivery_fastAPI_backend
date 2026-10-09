from beanie import init_beanie
from pymongo import AsyncMongoClient
from .config import settings
from .common.models.auth import *
from .common.models.globals import *
from .common.models.store import *
from .common.models.staff import *
from .food.models.restaurant import *
from .food.models.menu import *
from .common.models.bank import *
from .common.models.cart import *
from .common.models.order import *
from .common.models.address import *
from .common.models.review import *
from .common.models.coupons import *
from .common.models.audit_log import *
from .common.models.delivery_offer import *
from logging import getLogger

logger = getLogger(__name__)

client = None
MODELS = [User, Config, Region, BankDetails, Address,
         Restaurant, StaffRoles, DeliveryPartner,
         GlobalMenu, MenuCategories, MenuItem, GlobalCatalog,
         Cart, Order, TableReservation, PaymentTransaction, Review, ItemRating,
         Coupon, GiftCard, Transaction, Wallet, AuditLog, DeliveryOffer
        ]

async def init_db():
    global client
    try:
        client = AsyncMongoClient(
            settings.database_url,
            serverSelectionTimeoutMS=30000,  # Increased to 30s to allow cluster to wake up
            connectTimeoutMS=20000,  # Increased connection timeout
            socketTimeoutMS=20000,  # Add socket timeout
            maxPoolSize=settings.max_connections_count,
            minPoolSize=settings.min_connections_count,
            retryWrites=True,
            retryReads=True,
            # Use primaryPreferred to allow reading from secondary if primary is down
            readPreference='primaryPreferred',
            appName=settings.app_name 
        )

        # Test connection with a more lenient ping
        logger.info("🔄 Attempting to connect to MongoDB...")
        await client.admin.command('ping')
        logger.info("✅ MongoDB connection established")
        
        await init_beanie(
            database=client[settings.database_name],
            document_models=MODELS
        )
        logger.info("✅ Database initialized successfully")
    except Exception as e:
        logger.error(f"❌ Database initialization failed: {e}")
        raise e

async def close_db():
    global client
    if client is not None:
        await client.close()
        client = None

def get_client():
    global client
    if client is None:
        client = AsyncMongoClient(settings.database_url)
    return client

def get_db():
    client = get_client()
    return client[settings.database_name]
