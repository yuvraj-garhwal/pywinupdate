"""Client for fetching Windows Update metadata."""

import logging
from typing import Optional, Union

from pywinupdate.cache import CookieCache, RedisClientProtocol, create_cache
from pywinupdate.exceptions import FetchError, InvalidUpdateIdError, UpdateNotFoundError
from pywinupdate.models import Cookie, UpdateIdentity, UpdateMetadata
from pywinupdate.soap_client import WsussSoapClient, validate_update_id

logger = logging.getLogger(__name__)


class WindowsUpdateClient:
    """Client for fetching Windows Update metadata.

    This client uses the MS-WSUSSS protocol to retrieve metadata for Windows updates
    by their update ID. It handles authorization, caching, and metadata retrieval.

    Example:
        >>> # Basic usage (no caching)
        >>> client = WindowsUpdateClient()
        >>> metadata = client.get_update_metadata("12345678-1234-1234-1234-123456789012")
        >>> print(metadata.title)

        >>> # With Redis caching
        >>> import redis
        >>> redis_client = redis.Redis(host='localhost', port=6379)
        >>> client = WindowsUpdateClient(redis_client=redis_client)
        >>> metadata = client.get_update_metadata("12345678-1234-1234-1234-123456789012")
    """

    def __init__(
        self,
        redis_client: Optional[RedisClientProtocol] = None,
        timeout: int = 60,
        account_name: Optional[str] = None,
        account_guid: Optional[str] = None,
        verify_ssl: Union[bool, str] = True,
    ) -> None:
        """Initialize the Windows Update client.

        Args:
            redis_client: Optional Redis client for cookie caching.
                         If provided, cookies are cached in Redis.
                         If None, cookies are cached in memory per-instance.
            timeout: Request timeout in seconds.
            account_name: Optional account name for WSUS authentication.
            account_guid: Optional account GUID for WSUS authentication.
            verify_ssl: SSL certificate verification. True (default) uses system/certifi certs,
                       False disables verification (not recommended), or path to CA bundle.
        """
        self.timeout = timeout
        self._soap_client = WsussSoapClient(
            timeout=timeout,
            account_name=account_name,
            account_guid=account_guid,
            verify_ssl=verify_ssl,
        )
        self._cache: CookieCache = create_cache(redis_client)
        self._cookie: Optional[Cookie] = None

    def _ensure_cookie(self) -> Cookie:
        """Ensure we have a valid cookie, fetching a new one if needed.

        Returns:
            Valid Cookie for API calls.
        """
        # Check cache first
        cached_cookie = self._cache.get_cookie()
        if cached_cookie:
            self._cookie = cached_cookie
            return cached_cookie

        # Need to fetch new cookie
        logger.info("Fetching new authorization cookie")
        cookie = self._soap_client.authorize()
        self._cache.set_cookie(cookie)
        self._cookie = cookie
        return cookie

    def get_update_metadata(
        self,
        update_id: str,
        revision_number: int,
    ) -> UpdateMetadata:
        """Fetch metadata for a specific Windows Update.

        Args:
            update_id: The unique identifier (GUID) for the Windows Update.
            revision_number: The revision number of the update.

        Returns:
            UpdateMetadata object containing the update details.

        Raises:
            InvalidUpdateIdError: If update_id is empty or invalid format.
            UpdateNotFoundError: If the update cannot be found.
            FetchError: If there's an error fetching update data.
        """
        if not update_id or not update_id.strip():
            raise InvalidUpdateIdError(update_id, "update_id cannot be empty")

        update_id = update_id.strip()
        if not validate_update_id(update_id):
            raise InvalidUpdateIdError(
                update_id,
                "update_id must be a valid GUID format (xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx)",
            )

        identity = UpdateIdentity(update_id=update_id, revision_number=revision_number)
        results = self.get_multiple_updates([identity])

        if update_id not in results or results[update_id] is None:
            raise UpdateNotFoundError(update_id)

        return results[update_id]  # type: ignore

    def get_multiple_updates(
        self,
        update_ids: list[UpdateIdentity],
    ) -> dict[str, Optional[UpdateMetadata]]:
        """Fetch metadata for multiple Windows Updates.

        Args:
            update_ids: List of UpdateIdentity objects to fetch.

        Returns:
            Dictionary mapping update IDs to their metadata (or None if not found).
        """
        if not update_ids:
            return {}

        # Validate all update IDs
        for identity in update_ids:
            if not validate_update_id(identity.update_id):
                raise InvalidUpdateIdError(
                    identity.update_id,
                    "update_id must be a valid GUID format",
                )

        # Ensure we have a valid cookie
        cookie = self._ensure_cookie()

        # Fetch update data
        try:
            updates = self._soap_client.get_update_data(cookie, update_ids)
        except FetchError as e:
            # If cookie expired during request, try once more with fresh cookie
            if "expired" in str(e).lower() or "InvalidCookie" in str(e):
                logger.warning("Cookie expired, re-authenticating")
                self._cache.clear_cookie()
                cookie = self._ensure_cookie()
                updates = self._soap_client.get_update_data(cookie, update_ids)
            else:
                raise

        # Map results by update ID
        results: dict[str, Optional[UpdateMetadata]] = {}
        for identity in update_ids:
            results[identity.update_id] = None

        for update in updates:
            results[update.update_id] = update

        return results

    def get_update_by_kb(self, kb_article_id: str) -> list[UpdateMetadata]:
        """Search for updates by KB article ID.

        Note: This is not directly supported by the MS-WSUSSS protocol.
        You need to know the Update ID to fetch metadata. This method
        is provided for convenience but requires the caller to maintain
        a mapping of KB IDs to Update IDs.

        Args:
            kb_article_id: KB article ID (e.g., "5001234" or "KB5001234").

        Returns:
            List of matching UpdateMetadata (empty if not implemented).

        Raises:
            NotImplementedError: KB lookup requires an external mapping.
        """
        raise NotImplementedError(
            "KB article lookup requires an external mapping of KB IDs to Update IDs. "
            "The MS-WSUSSS protocol requires Update IDs (GUIDs) to fetch metadata."
        )

    def clear_cache(self) -> None:
        """Clear the cookie cache."""
        self._cache.clear_cookie()
        self._cookie = None
        logger.info("Cookie cache cleared")

    @property
    def is_authenticated(self) -> bool:
        """Check if we have a valid cached cookie."""
        cookie = self._cache.get_cookie()
        return cookie is not None and not cookie.is_expired()
