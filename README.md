# pywinupdate

A Python utility package for fetching Windows Update metadata using the MS-WSUSSS (Windows Update Services Server-Server Protocol).

## Overview

`pywinupdate` provides a simple interface to retrieve metadata for Windows updates by their Update ID (GUID) and revision number. This includes information such as:

- Title and description (with English preference)
- KB Article IDs
- Update type and severity rating
- Creation/publication dates
- Support and More Info URLs
- Localized properties (37+ languages)

The package implements the [MS-WSUSSS protocol](https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-wsusss/) to communicate with Microsoft Update servers.

## Installation

### From GitHub (recommended for now)

```bash
# Install from GitHub
pip install git+https://github.com/yuvraj-garhwal/pywinupdate.git

# With Redis caching support
pip install "pywinupdate[redis] @ git+https://github.com/yuvraj-garhwal/pywinupdate.git"

# For development
git clone https://github.com/yuvraj-garhwal/pywinupdate.git
cd pywinupdate
pip install -e ".[dev]"
```


## Quick Start

```python
from pywinupdate import WindowsUpdateClient

# Create a client (uses in-memory caching by default)
client = WindowsUpdateClient()

# Fetch metadata for a specific update by its GUID and revision number
# Example: KB5073455 - Windows 11 23H2 Cumulative Update
update_id = "7dfdd366-8a81-486b-9775-b2a119f40cd9"
revision_number = 100

metadata = client.get_update_metadata(update_id, revision_number)

print(f"Title: {metadata.title}")
print(f"KB Articles: {metadata.kb_articles_formatted}")
print(f"Description: {metadata.description}")
print(f"Severity: {metadata.severity}")
print(f"Update Type: {metadata.update_type}")
```

### With Redis Caching

For production use or when making multiple requests, Redis caching is recommended to avoid re-authentication on every request:

```python
import redis
from pywinupdate import WindowsUpdateClient

# Create Redis client
redis_client = redis.Redis(host='localhost', port=6379, db=0)

# Create update client with Redis caching
client = WindowsUpdateClient(redis_client=redis_client)

# Cookies are now cached in Redis and reused across requests
metadata = client.get_update_metadata(
    "7dfdd366-8a81-486b-9775-b2a119f40cd9",
    revision_number=100
)
```

### Batch Fetching

```python
from pywinupdate import WindowsUpdateClient, UpdateIdentity

client = WindowsUpdateClient()

# Fetch multiple updates at once
update_ids = [
    UpdateIdentity("7dfdd366-8a81-486b-9775-b2a119f40cd9", revision_number=100),
    UpdateIdentity("db210d84-7a00-4272-a681-1cc875cc88c5", revision_number=100),
]

results = client.get_multiple_updates(update_ids)
for update_id, metadata in results.items():
    if metadata:
        print(f"{update_id}: {metadata.title}")
    else:
        print(f"{update_id}: Not found")
```

### SSL Certificate Issues (macOS)

If you encounter SSL certificate verification errors on macOS, disable SSL verification:

```python
client = WindowsUpdateClient(verify_ssl=False)
```

Or via command line:

```bash
python scripts/integration_test.py -u <update-id> -r <revision> --no-verify-ssl
```

> **Note:** This is safe for connecting to Microsoft Update servers. The issue occurs because the server doesn't send the complete certificate chain.

## How It Works

The package implements the MS-WSUSSS protocol flow:

1. **Authorization** (GetAuthConfig → GetAuthorizationCookie → GetCookie)
   - Obtains a session cookie from Microsoft Update servers
   - Cookie is cached (in memory or Redis) and reused until expiration

2. **Metadata Retrieval** (GetUpdateData)
   - Fetches update metadata XML blob by Update ID
   - Parses the XML to extract structured metadata

## Finding Update IDs and Revision Numbers

Update IDs are GUIDs that uniquely identify Windows updates. Combined with a revision number, they specify an exact update version.

**Where to find them:**

1. **Microsoft Update Catalog**: https://www.catalog.update.microsoft.com/
   - Update ID is in the URL: `updateid=7dfdd366-8a81-486b-9775-b2a119f40cd9`
   - Revision numbers typically start at 1 and increment (common values: 1, 100, 200, etc.)
2. **WSUS Console**: In the update properties
3. **MDM Compliance Reports**: From device management solutions
4. **Windows Update API**: Via `IUpdateSearcher` on Windows devices

**Example working updates:**
- KB5073455 (Windows 11 23H2): `7dfdd366-8a81-486b-9775-b2a119f40cd9` revision `100`
- KB5077744 (Windows 11 24H2): `db210d84-7a00-4272-a681-1cc875cc88c5` revision `100`

## API Reference

### WindowsUpdateClient

```python
WindowsUpdateClient(
    redis_client=None,      # Optional Redis client for caching
    timeout=60,             # Request timeout in seconds
    account_name=None,      # Custom account name for auth
    account_guid=None,      # Custom account GUID for auth
    verify_ssl=True,        # SSL verification (True, False, or path to CA bundle)
)
```

**Methods:**

- `get_update_metadata(update_id, revision_number)` - Fetch single update (both args required)
- `get_multiple_updates(update_ids)` - Batch fetch updates
- `clear_cache()` - Clear the cookie cache
- `is_authenticated` - Property indicating if we have a valid cookie

### UpdateMetadata

Key fields returned:

| Field | Type | Description |
|-------|------|-------------|
| `update_id` | str | GUID identifier |
| `revision_number` | int | Revision number |
| `title` | str | Update title (English preferred) |
| `description` | str | Full description (English preferred) |
| `kb_article_ids` | list[str] | KB article numbers |
| `kb_articles_formatted` | list[str] | KB articles with "KB" prefix |
| `update_type` | str | Software, Driver, Detectoid, Category |
| `severity` | str | Critical, Important, Moderate, Low |
| `creation_date` | datetime | When created |
| `publication_state` | str | Published, etc. |
| `languages` | list[str] | Supported languages (37+) |
| `localized_properties` | list | Title/description in all languages |
| `support_url` | str | Microsoft support URL |
| `more_info_url` | str | Additional information URL |

## Development

### Setup

```bash
# Clone the repository
git clone https://github.com/yuvraj/pywinupdate.git
cd pywinupdate

# Install in development mode
pip install -e ".[dev]"
```

### Running Tests

```bash
pytest
```

### Integration Testing

```bash
# Start Redis (optional)
docker-compose up -d

# Run integration test with a real update ID and revision number
python scripts/integration_test.py -u 7dfdd366-8a81-486b-9775-b2a119f40cd9 -r 100

# With Redis caching
python scripts/integration_test.py -u 7dfdd366-8a81-486b-9775-b2a119f40cd9 -r 100 --redis

# Disable SSL verification (macOS workaround)
python scripts/integration_test.py -u 7dfdd366-8a81-486b-9775-b2a119f40cd9 -r 100 --no-verify-ssl
```


## Docker Compose

A `docker-compose.yml` is provided for local Redis:

```bash
# Start Redis
docker-compose up -d

# Stop Redis
docker-compose down
```

## References

- [MS-WSUSSS Protocol Specification](https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-wsusss/)
- [Device Update Management](https://learn.microsoft.com/en-us/windows/client-management/device-update-management)
- [Microsoft Update Catalog](https://www.catalog.update.microsoft.com/)

## License

MIT License - see [LICENSE](LICENSE) for details.
