from abc import ABC, abstractmethod
from redis.asyncio import Redis
from ..common.models.globals import Config, ServerLocation
from ..config import settings


class RedisService(ABC):
    """Abstract base class for Redis service providers."""

    @abstractmethod
    def get_url(self) -> str:
        pass

    @abstractmethod
    def create_client(self) -> Redis:
        pass


class DockerRedisService(RedisService):
    """Redis running in Docker — reads connection info from environment settings."""

    def get_url(self) -> str:
        protocol = "rediss" if settings.redis_ssl else "redis"
        if settings.redis_password:
            auth = f":{settings.redis_password}"
            return f"{protocol}://{auth}@{settings.redis_host}:{settings.redis_port}/0"
        return f"{protocol}://{settings.redis_host}:{settings.redis_port}/0"

    def create_client(self) -> Redis:
        return Redis(
            host=settings.redis_host,
            port=settings.redis_port,
            password=settings.redis_password or None,
            ssl=settings.redis_ssl,
            decode_responses=True,
        )


class ExternalRedisService(RedisService):
    """Cloud Redis (AWS ElastiCache, Azure Cache, Redis Cloud, Upstash, etc.)
    — reads connection info from the admin-configured DB Config.
    """

    def __init__(self, config: Config):
        self.config = config

    def get_url(self) -> str:
        protocol = "rediss" if self.config.redis_ssl else "redis"
        if self.config.redis_password:
            user = self.config.redis_username or ""
            auth = f"{user}:{self.config.redis_password}" if user else f":{self.config.redis_password}"
            return f"{protocol}://{auth}@{self.config.redis_host}:{self.config.redis_port}/0"
        return f"{protocol}://{self.config.redis_host}:{self.config.redis_port}/0"

    def create_client(self) -> Redis:
        return Redis(
            host=self.config.redis_host,
            port=self.config.redis_port,
            password=self.config.redis_password,
            username=self.config.redis_username,
            ssl=self.config.redis_ssl,
            decode_responses=True,
        )


def get_redis_service(config: Config) -> RedisService:
    """Factory — returns the correct RedisService based on admin config."""
    if config.redis_location == ServerLocation.DOCKER:
        return DockerRedisService()
    elif config.redis_location == ServerLocation.EXTERNAL:
        return ExternalRedisService(config)
    raise ValueError(f"Unsupported Redis location: {config.redis_location}")