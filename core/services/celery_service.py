from abc import ABC, abstractmethod
from ..common.models.globals import Config, ServerLocation
from .redis_url import build_redis_url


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
    """Celery using the Docker/local Redis as broker — reads the Redis connection from the DB Config."""

    def __init__(self, config: Config):
        self.config = config

    def get_broker_url(self) -> str:
        c = self.config
        return build_redis_url(c.redis_host, c.redis_port, c.redis_password, c.redis_username, c.redis_ssl)

    def get_backend_url(self) -> str:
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
        return DockerCeleryService(config)
    elif config.celery_location == ServerLocation.EXTERNAL:
        if not config.celery_broker_url:
            raise ValueError("celery_broker_url must be set when celery_location is EXTERNAL")
        return ExternalCeleryService(config)
    raise ValueError(f"Unsupported Celery location: {config.celery_location}")