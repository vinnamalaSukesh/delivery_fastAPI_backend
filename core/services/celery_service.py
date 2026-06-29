from abc import ABC, abstractmethod
from ..common.models.globals import Config, ServerLocation
from ..config import settings


class CeleryBrokerService(ABC):
    """Abstract base class for Celery broker providers."""

    @abstractmethod
    def get_broker_url(self) -> str:
        pass

    @abstractmethod
    def get_backend_url(self) -> str:
        pass

    def apply_to_app(self, celery_app) -> None:
        """Apply broker/backend URLs to an existing Celery app instance."""
        celery_app.conf.broker_url = self.get_broker_url()
        celery_app.conf.result_backend = self.get_backend_url()


class DockerCeleryService(CeleryBrokerService):
    """Celery using the Docker Redis broker — reads from environment settings."""

    def get_broker_url(self) -> str:
        if settings.celery_broker_url:
            return settings.celery_broker_url
        protocol = "rediss" if settings.redis_ssl else "redis"
        if settings.redis_password:
            auth = f"{settings.redis_username}:{settings.redis_password}" if settings.redis_username else f":{settings.redis_password}"
            return f"{protocol}://{auth}@{settings.redis_host}:{settings.redis_port}/0"
        return f"{protocol}://{settings.redis_host}:{settings.redis_port}/0"

    def get_backend_url(self) -> str:
        if settings.celery_result_backend:
            return settings.celery_result_backend
        return self.get_broker_url()


class ExternalCeleryService(CeleryBrokerService):
    """Celery using an external cloud broker (Redis Cloud, Upstash, AWS SQS, CloudAMQP, etc.)
    — reads the full broker URL from the admin-configured DB Config.
    """

    def __init__(self, config: Config):
        self.config = config

    def get_broker_url(self) -> str:
        return self.config.celery_broker_url

    def get_backend_url(self) -> str:
        # Use the same Redis URL as backend unless a separate one is needed
        return self.config.celery_broker_url


def get_celery_service(config: Config) -> CeleryBrokerService:
    """Factory — returns the correct CeleryBrokerService based on admin config."""
    if config.celery_location == ServerLocation.DOCKER:
        return DockerCeleryService()
    elif config.celery_location == ServerLocation.EXTERNAL:
        if not config.celery_broker_url:
            raise ValueError("celery_broker_url must be set when celery_location is EXTERNAL")
        return ExternalCeleryService(config)
    raise ValueError(f"Unsupported Celery location: {config.celery_location}")