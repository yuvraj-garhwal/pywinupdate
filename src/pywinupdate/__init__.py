"""
pywinupdate - A utility package for fetching Windows Update metadata.

This package provides tools to fetch metadata details for Windows updates
using the MS-WSUSSS (Windows Update Services Server-Server Protocol).

Example:
    >>> from pywinupdate import WindowsUpdateClient
    >>> client = WindowsUpdateClient()
    >>> metadata = client.get_update_metadata(
    ...     "db210d84-7a00-4272-a681-1cc875cc88c5",  # Update ID
    ...     100  # Revision number
    ... )
    >>> print(metadata.title)
    >>> print(metadata.kb_articles_formatted)
"""

__version__ = "0.1.0"
__author__ = "Yuvraj"

from pywinupdate.cache import CookieCache, MemoryCache, NoCache, RedisCache, create_cache
from pywinupdate.client import WindowsUpdateClient
from pywinupdate.exceptions import (
    FetchError,
    InvalidUpdateIdError,
    PyWinUpdateError,
    UpdateNotFoundError,
)
from pywinupdate.models import (
    AuthorizationCookie,
    Cookie,
    LocalizedProperty,
    UpdateIdentity,
    UpdateMetadata,
)
from pywinupdate.soap_client import WsussSoapClient, validate_update_id

__all__ = [
    "__version__",
    # Client
    "WindowsUpdateClient",
    # SOAP Client
    "WsussSoapClient",
    "validate_update_id",
    # Models
    "UpdateMetadata",
    "UpdateIdentity",
    "LocalizedProperty",
    "Cookie",
    "AuthorizationCookie",
    # Cache
    "CookieCache",
    "MemoryCache",
    "RedisCache",
    "NoCache",
    "create_cache",
    # Exceptions
    "PyWinUpdateError",
    "UpdateNotFoundError",
    "FetchError",
    "InvalidUpdateIdError",
]
