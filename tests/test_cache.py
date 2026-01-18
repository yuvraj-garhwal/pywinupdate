"""Tests for pywinupdate cache module."""

from datetime import datetime, timedelta
from unittest.mock import MagicMock

import pytest

from pywinupdate.cache import (
    COOKIE_REFRESH_BUFFER_SECONDS,
    MemoryCache,
    NoCache,
    RedisCache,
    create_cache,
)
from pywinupdate.models import Cookie


class TestMemoryCache:
    """Tests for MemoryCache."""

    def test_get_cookie_empty(self) -> None:
        """Test get_cookie returns None when empty."""
        cache = MemoryCache()
        assert cache.get_cookie() is None

    def test_set_and_get_cookie(self) -> None:
        """Test setting and getting a valid cookie."""
        cache = MemoryCache()
        future = datetime.utcnow() + timedelta(hours=1)
        cookie = Cookie(expiration=future, encrypted_data="test")

        cache.set_cookie(cookie)
        retrieved = cache.get_cookie()

        assert retrieved is not None
        assert retrieved.encrypted_data == "test"

    def test_get_cookie_expired(self) -> None:
        """Test get_cookie returns None for expired cookie."""
        cache = MemoryCache()
        past = datetime.utcnow() - timedelta(hours=1)
        cookie = Cookie(expiration=past, encrypted_data="expired")

        cache.set_cookie(cookie)
        assert cache.get_cookie() is None

    def test_get_cookie_near_expiration(self) -> None:
        """Test get_cookie returns None for cookie near expiration."""
        cache = MemoryCache()
        # Set expiration just within the buffer
        near_expiry = datetime.utcnow() + timedelta(seconds=COOKIE_REFRESH_BUFFER_SECONDS - 10)
        cookie = Cookie(expiration=near_expiry, encrypted_data="near")

        cache.set_cookie(cookie)
        assert cache.get_cookie() is None

    def test_clear_cookie(self) -> None:
        """Test clearing the cache."""
        cache = MemoryCache()
        future = datetime.utcnow() + timedelta(hours=1)
        cookie = Cookie(expiration=future, encrypted_data="test")

        cache.set_cookie(cookie)
        cache.clear_cookie()
        assert cache.get_cookie() is None


class TestNoCache:
    """Tests for NoCache."""

    def test_get_cookie_always_none(self) -> None:
        """Test get_cookie always returns None."""
        cache = NoCache()
        assert cache.get_cookie() is None

    def test_set_cookie_noop(self) -> None:
        """Test set_cookie is a no-op."""
        cache = NoCache()
        future = datetime.utcnow() + timedelta(hours=1)
        cookie = Cookie(expiration=future, encrypted_data="test")

        cache.set_cookie(cookie)
        assert cache.get_cookie() is None

    def test_clear_cookie_noop(self) -> None:
        """Test clear_cookie is a no-op."""
        cache = NoCache()
        cache.clear_cookie()  # Should not raise


class TestRedisCache:
    """Tests for RedisCache."""

    def test_get_cookie_empty(self) -> None:
        """Test get_cookie returns None when not in Redis."""
        mock_redis = MagicMock()
        mock_redis.get.return_value = None

        cache = RedisCache(mock_redis)
        assert cache.get_cookie() is None
        mock_redis.get.assert_called_once()

    def test_set_and_get_cookie(self) -> None:
        """Test setting and getting cookie from Redis."""
        mock_redis = MagicMock()
        future = datetime.utcnow() + timedelta(hours=1)
        cookie = Cookie(expiration=future, encrypted_data="test")

        # Store the value that will be set
        stored_value = None

        def mock_set(key, value, ex=None):
            nonlocal stored_value
            stored_value = value
            return True

        def mock_get(key):
            return stored_value.encode() if stored_value else None

        mock_redis.set.side_effect = mock_set
        mock_redis.get.side_effect = mock_get

        cache = RedisCache(mock_redis)
        cache.set_cookie(cookie)

        mock_redis.set.assert_called_once()
        assert mock_redis.set.call_args[1]["ex"] is not None

        # Now get should return the cookie
        retrieved = cache.get_cookie()
        assert retrieved is not None
        assert retrieved.encrypted_data == "test"

    def test_clear_cookie(self) -> None:
        """Test clearing cookie from Redis."""
        mock_redis = MagicMock()
        mock_redis.delete.return_value = 1

        cache = RedisCache(mock_redis)
        cache.clear_cookie()

        mock_redis.delete.assert_called_once()

    def test_redis_error_handling(self) -> None:
        """Test graceful handling of Redis errors."""
        mock_redis = MagicMock()
        mock_redis.get.side_effect = Exception("Redis connection failed")

        cache = RedisCache(mock_redis)
        # Should not raise, just return None
        assert cache.get_cookie() is None


class TestCreateCache:
    """Tests for create_cache factory function."""

    def test_create_memory_cache_no_redis(self) -> None:
        """Test creates MemoryCache when no Redis provided."""
        cache = create_cache(None)
        assert isinstance(cache, MemoryCache)

    def test_create_redis_cache_with_client(self) -> None:
        """Test creates RedisCache when Redis client provided."""
        mock_redis = MagicMock()
        cache = create_cache(mock_redis)
        assert isinstance(cache, RedisCache)
