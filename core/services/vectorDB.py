from qdrant_client import AsyncQdrantClient
from ..common.models.globals import Config
from logging import getLogger

logger = getLogger(__name__)

client: AsyncQdrantClient | None = None

def build_vector_client(config: Config, **kwargs) -> AsyncQdrantClient:
    return AsyncQdrantClient(
        host=config.vector_db_host,
        port=config.vector_db_port,
        grpc_port=config.vector_db_grpc_port,
        api_key=config.vector_db_api_key or None,
        https=config.vector_db_https,
        prefer_grpc=config.vector_db_prefer_grpc,
        **kwargs,
    )

async def init_vector_db(config: Config):
    global client
    try:
        client = build_vector_client(config, timeout=5)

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
    if client is None:
        raise RuntimeError("Vector DB is not initialised (chatbot disabled or Qdrant unreachable at startup)")
    return client