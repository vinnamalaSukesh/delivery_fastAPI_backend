from abc import ABC, abstractmethod
from redis.asyncio import Redis
from ..common.models.globals import Config, ServerLocation


class RedisService(ABC):
    """Abstract base class for Redis service providers."""

    @abstractmethod
    def get_url(self) -> str:
        pass

    @abstractmethod
    def create_client(self) -> Redis:
        pass


class DockerRedisService(RedisService):
    """Redis running in Docker or on this machine — reads connection info from the DB Config,
    so the host can be "redis" (compose network) or "localhost" (local dev) without touching .env."""

    def __init__(self, config: Config):
        self.config = config

    def get_url(self) -> str:
        protocol = "rediss" if self.config.redis_ssl else "redis"
        if self.config.redis_password:
            return f"{protocol}://:{self.config.redis_password}@{self.config.redis_host}:{self.config.redis_port}/0"
        return f"{protocol}://{self.config.redis_host}:{self.config.redis_port}/0"

    def create_client(self) -> Redis:
        return Redis(
            host=self.config.redis_host,
            port=self.config.redis_port,
            password=self.config.redis_password or None,
            ssl=self.config.redis_ssl,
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
        return DockerRedisService(config)
    elif config.redis_location == ServerLocation.EXTERNAL:
        return ExternalRedisService(config)
    raise ValueError(f"Unsupported Redis location: {config.redis_location}")