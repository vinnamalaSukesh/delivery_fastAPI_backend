from abc import ABC, abstractmethod
from qdrant_client import AsyncQdrantClient
from ..common.models.globals import Config, ServerLocation
from ..config import settings


class VectorDbService(ABC):
    """Abstract base class for vector DB (Qdrant) service providers."""

    @abstractmethod
    def get_url(self) -> str:
        pass

    @abstractmethod
    def create_client(self) -> AsyncQdrantClient:
        pass


class DockerVectorDbService(VectorDbService):
    """Qdrant running in Docker — reads connection info from environment settings."""

    def get_url(self) -> str:
        protocol = "https" if settings.vector_db_https else "http"
        return f"{protocol}://{settings.vector_db_host}:{settings.vector_db_port}"

    def create_client(self) -> AsyncQdrantClient:
        return AsyncQdrantClient(
            host=settings.vector_db_host,
            port=settings.vector_db_port,
            grpc_port=settings.vector_db_grpc_port,
            api_key=settings.vector_db_api_key or None,
            https=settings.vector_db_https,
        )


class ExternalVectorDbService(VectorDbService):
    """Cloud Qdrant (Qdrant Cloud, self-hosted-elsewhere, etc.)
    — reads connection info from the admin-configured DB Config.
    """

    def __init__(self, config: Config):
        self.config = config

    def get_url(self) -> str:
        return self.config.vector_db_url

    def create_client(self) -> AsyncQdrantClient:
        return AsyncQdrantClient(
            url=self.config.vector_db_url,
            api_key=self.config.vector_db_api_key,
        )


def get_vector_db_service(config: Config) -> VectorDbService:
    """Factory — returns the correct VectorDbService based on admin config."""
    if config.vector_db_location == ServerLocation.DOCKER:
        return DockerVectorDbService()
    elif config.vector_db_location == ServerLocation.EXTERNAL:
        if not config.vector_db_url:
            raise ValueError("vector_db_url must be set when vector_db_location is EXTERNAL")
        return ExternalVectorDbService(config)
    raise ValueError(f"Unsupported vector DB location: {config.vector_db_location}")