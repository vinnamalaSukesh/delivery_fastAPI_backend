from qdrant_client import AsyncQdrantClient
from ..config import settings
from logging import getLogger

logger = getLogger(__name__)

client: AsyncQdrantClient | None = None

async def init_vector_db():
    global client
    try:
        client = AsyncQdrantClient(
            host=settings.vector_db_host,
            port=settings.vector_db_port,
            grpc_port=settings.vector_db_grpc_port,
            api_key=settings.vector_db_api_key or None,
            https=settings.vector_db_https,
            prefer_grpc=settings.vector_db_prefer_grpc,
            timeout=5,
        )

        logger.info("🔄 Attempting to connect to Qdrant...")
        await client.get_collections()
        logger.info("✅ Qdrant connection established")
    except Exception as e:
        logger.error(f"❌ Qdrant initialization failed: {e}")
        raise e

async def close_vector_db():
    global client
    if client is not None:
        await client.close()
        client = None

def get_vector_client() -> AsyncQdrantClient:
    global client
    if client is None:
        client = AsyncQdrantClient(
            host=settings.vector_db_host,
            port=settings.vector_db_port,
            grpc_port=settings.vector_db_grpc_port,
            api_key=settings.vector_db_api_key or None,
            https=settings.vector_db_https,
            prefer_grpc=settings.vector_db_prefer_grpc,
        )
    return client