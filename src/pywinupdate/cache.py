"""Cookie caching with optional Redis support.

Provides caching for authorization cookies to avoid re-authentication
on every request.
"""

import json
import logging
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from typing import Optional, Protocol, runtime_checkable

from pywinupdate.models import Cookie

logger = logging.getLogger(__name__)

# Default cache key for the cookie
DEFAULT_COOKIE_CACHE_KEY = "pywinupdate:cookie"

# Buffer time before expiration to refresh cookie (5 minutes)
COOKIE_REFRESH_BUFFER_SECONDS = 300


@runtime_checkable
class RedisClientProtocol(Protocol):
    """Protocol defining the Redis client interface we need."""

    def get(self, key: str) -> Optional[bytes]: ...
    def set(self, key: str, value: str, ex: Optional[int] = None) -> bool: ...
    def delete(self, key: str) -> int: ...


class CookieCache(ABC):
    """Abstract base class for cookie caching."""

    @abstractmethod
    def get_cookie(self) -> Optional[Cookie]:
        """Retrieve cached cookie if valid."""
        pass

    @abstractmethod
    def set_cookie(self, cookie: Cookie) -> None:
        """Cache the cookie."""
        pass

    @abstractmethod
    def clear_cookie(self) -> None:
        """Clear the cached cookie."""
        pass

    def is_cookie_valid(self, cookie: Cookie) -> bool:
        """Check if cookie is valid with buffer time."""
        buffer = timedelta(seconds=COOKIE_REFRESH_BUFFER_SECONDS)
        return datetime.utcnow() + buffer < cookie.expiration


class MemoryCache(CookieCache):
    """In-memory cookie cache (single-process only)."""

    def __init__(self) -> None:
        self._cookie: Optional[Cookie] = None

    def get_cookie(self) -> Optional[Cookie]:
        """Retrieve cached cookie if valid."""
        if self._cookie and self.is_cookie_valid(self._cookie):
            logger.debug("Using cached cookie from memory")
            return self._cookie
        return None

    def set_cookie(self, cookie: Cookie) -> None:
        """Cache the cookie in memory."""
        self._cookie = cookie
        logger.debug(f"Cookie cached in memory, expires: {cookie.expiration}")

    def clear_cookie(self) -> None:
        """Clear the cached cookie."""
        self._cookie = None
        logger.debug("Memory cache cleared")


class RedisCache(CookieCache):
    """Redis-based cookie cache for distributed/persistent caching."""

    def __init__(
        self,
        redis_client: RedisClientProtocol,
        cache_key: str = DEFAULT_COOKIE_CACHE_KEY,
    ) -> None:
        """Initialize Redis cache.

        Args:
            redis_client: Redis client instance (e.g., redis.Redis).
            cache_key: Key to use for storing the cookie.
        """
        self._redis = redis_client
        self._cache_key = cache_key

    def get_cookie(self) -> Optional[Cookie]:
        """Retrieve cached cookie from Redis if valid."""
        try:
            data = self._redis.get(self._cache_key)
            if not data:
                logger.debug("No cookie found in Redis cache")
                return None

            cookie_dict = json.loads(data.decode("utf-8"))
            cookie = Cookie.from_dict(cookie_dict)

            if self.is_cookie_valid(cookie):
                logger.debug("Using cached cookie from Redis")
                return cookie

            logger.debug("Cached cookie is expired or near expiration")
            return None
        except Exception as e:
            logger.warning(f"Failed to retrieve cookie from Redis: {e}")
            return None

    def set_cookie(self, cookie: Cookie) -> None:
        """Cache the cookie in Redis with TTL."""
        try:
            cookie_json = json.dumps(cookie.to_dict())

            # Set TTL to expire slightly before the cookie expires
            ttl_seconds = int((cookie.expiration - datetime.utcnow()).total_seconds())
            ttl_seconds = max(ttl_seconds - COOKIE_REFRESH_BUFFER_SECONDS, 60)

            self._redis.set(self._cache_key, cookie_json, ex=ttl_seconds)
            logger.debug(f"Cookie cached in Redis with TTL: {ttl_seconds}s")
        except Exception as e:
            logger.warning(f"Failed to cache cookie in Redis: {e}")

    def clear_cookie(self) -> None:
        """Clear the cached cookie from Redis."""
        try:
            self._redis.delete(self._cache_key)
            logger.debug("Redis cache cleared")
        except Exception as e:
            logger.warning(f"Failed to clear Redis cache: {e}")


class NoCache(CookieCache):
    """No-op cache that always returns None (fetch fresh cookie every time)."""

    def get_cookie(self) -> Optional[Cookie]:
        """Always returns None."""
        return None

    def set_cookie(self, cookie: Cookie) -> None:
        """No-op."""
        pass

    def clear_cookie(self) -> None:
        """No-op."""
        pass


def create_cache(redis_client: Optional[RedisClientProtocol] = None) -> CookieCache:
    """Create appropriate cache based on available Redis client.

    Args:
        redis_client: Optional Redis client. If provided, uses Redis caching.
                     If None, uses in-memory caching.

    Returns:
        CookieCache instance.
    """
    if redis_client is not None:
        logger.info("Using Redis cache for cookies")
        return RedisCache(redis_client)

    logger.info("Using in-memory cache for cookies")
    return MemoryCache()
