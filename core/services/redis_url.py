def build_redis_url(
    host: str,
    port: int,
    password: str | None = None,
    username: str | None = None,
    ssl: bool = False,
) -> str:
    protocol = "rediss" if ssl else "redis"
    if password:
        auth = f"{username}:{password}" if username else f":{password}"
        return f"{protocol}://{auth}@{host}:{port}/0"
    return f"{protocol}://{host}:{port}/0"
