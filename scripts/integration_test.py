#!/usr/bin/env python3
"""Integration test script for pywinupdate.

This script demonstrates how to use pywinupdate to fetch Windows Update metadata.
It can run with or without Redis caching.

Usage:
    # Without Redis (in-memory caching)
    python scripts/integration_test.py

    # With Redis (requires docker-compose up -d)
    python scripts/integration_test.py --redis

    # With specific update ID
    python scripts/integration_test.py --update-id "12345678-1234-1234-1234-123456789012"

Prerequisites:
    1. Install the package: pip install -e ".[all]"
    2. For Redis caching: docker-compose up -d
"""

import argparse
import json
import logging
from typing import Optional

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def create_redis_client(
    host: str = "localhost",
    port: int = 6379,
    db: int = 0,
    password: Optional[str] = None,
):
    """Create Redis client with the given configuration.

    Args:
        host: Redis host address.
        port: Redis port.
        db: Redis database number.
        password: Optional Redis password.

    Returns:
        Redis client instance or None if redis is not available.
    """
    try:
        import redis

        client = redis.Redis(
            host=host,
            port=port,
            db=db,
            password=password,
            decode_responses=False,  # We handle encoding ourselves
        )
        # Test connection
        client.ping()
        logger.info(f"Connected to Redis at {host}:{port}")
        return client
    except ImportError:
        logger.warning("redis package not installed. Install with: pip install redis")
        return None
    except Exception as e:
        logger.warning(f"Failed to connect to Redis: {e}")
        return None


def run_integration_test(
    update_id: str,
    revision_number: int,
    use_redis: bool = False,
    redis_host: str = "localhost",
    redis_port: int = 6379,
    verify_ssl: bool = True,
) -> None:
    """Run integration test to fetch update metadata.

    Args:
        update_id: Update ID (GUID) to fetch.
        revision_number: Revision number of the update.
        use_redis: Whether to use Redis for caching.
        redis_host: Redis host address.
        redis_port: Redis port.
        verify_ssl: Whether to verify SSL certificates.
    """
    from pywinupdate import WindowsUpdateClient
    from pywinupdate.exceptions import (
        FetchError,
        InvalidUpdateIdError,
        UpdateNotFoundError,
    )

    # Create Redis client if requested
    redis_client = None
    if use_redis:
        redis_client = create_redis_client(host=redis_host, port=redis_port)
        if redis_client is None:
            logger.warning("Falling back to in-memory caching")

    # Create client
    logger.info("Creating WindowsUpdateClient...")
    if not verify_ssl:
        import warnings

        warnings.filterwarnings("ignore", message="Unverified HTTPS request")
        logger.warning("SSL certificate verification is disabled!")
    client = WindowsUpdateClient(redis_client=redis_client, verify_ssl=verify_ssl)

    # Fetch metadata
    logger.info(f"\n{'=' * 60}")
    logger.info(f"Fetching metadata for: {update_id} (revision {revision_number})")
    logger.info("=" * 60)

    try:
        metadata = client.get_update_metadata(update_id, revision_number)

        # Print metadata (only non-empty fields)
        print(f"\n{'=' * 60}")
        print(f"Update ID: {metadata.update_id}")
        print(f"Revision: {metadata.revision_number}")
        print(f"Title: {metadata.title}")
        if metadata.description:
            if len(metadata.description) > 200:
                desc = metadata.description[:200] + "..."
            else:
                desc = metadata.description
            print(f"Description: {desc}")
        if metadata.update_type:
            print(f"Update Type: {metadata.update_type}")
        if metadata.classification:
            print(f"Classification: {metadata.classification}")
        if metadata.severity:
            print(f"Severity: {metadata.severity}")
        if metadata.kb_article_ids:
            print(f"KB Articles: {metadata.kb_articles_formatted}")
        if metadata.creation_date:
            print(f"Creation Date: {metadata.creation_date}")
        if metadata.publication_state:
            print(f"Publication State: {metadata.publication_state}")
        if metadata.product_names:
            print(f"Products: {metadata.product_names}")
        if metadata.languages:
            print(f"Languages: {len(metadata.languages)} ({', '.join(metadata.languages[:5])}...)")
        if metadata.support_url:
            print(f"Support URL: {metadata.support_url}")
        if metadata.more_info_url:
            print(f"More Info URL: {metadata.more_info_url}")
        if metadata.supersedes:
            print(f"Supersedes: {len(metadata.supersedes)} updates")
        if metadata.superseded_by:
            print(f"Superseded By: {metadata.superseded_by}")
        print(f"{'=' * 60}")

        # Output full JSON for debugging
        print("\n--- Full Metadata (JSON) ---")
        print(json.dumps(metadata.to_dict(), indent=2, default=str, ensure_ascii=False))

    except InvalidUpdateIdError as e:
        logger.error(f"Invalid update ID: {e}")
    except UpdateNotFoundError as e:
        logger.error(f"Update not found: {e}")
    except FetchError as e:
        logger.error(f"Failed to fetch update: {e}")
        if e.cause:
            logger.error(f"Cause: {e.cause}")

    # Show authentication status
    print(f"\nAuthenticated: {client.is_authenticated}")


def main():
    parser = argparse.ArgumentParser(
        description="Integration test for pywinupdate",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Test with a known Windows Update (KB5077744)
  python scripts/integration_test.py -u db210d84-7a00-4272-a681-1cc875cc88c5 -r 100

  # Test with Redis caching
  docker-compose up -d
  python scripts/integration_test.py --redis -u db210d84-7a00-4272-a681-1cc875cc88c5 -r 100

Note: You need valid Windows Update IDs (GUIDs) and revision numbers to test.
Update IDs can be obtained from:
  - Windows Update Catalog (https://www.catalog.update.microsoft.com/)
  - WSUS console
  - MDM device compliance reports
        """,
    )

    parser.add_argument(
        "--update-id",
        "-u",
        required=True,
        help="Update ID (GUID) to fetch.",
    )
    parser.add_argument(
        "--revision",
        "-r",
        type=int,
        required=True,
        help="Revision number of the update.",
    )
    parser.add_argument(
        "--redis",
        action="store_true",
        help="Use Redis for cookie caching (requires running Redis)",
    )
    parser.add_argument(
        "--redis-host",
        default="localhost",
        help="Redis host (default: localhost)",
    )
    parser.add_argument(
        "--redis-port",
        type=int,
        default=6379,
        help="Redis port (default: 6379)",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Enable verbose logging",
    )
    parser.add_argument(
        "--no-verify-ssl",
        action="store_true",
        help="Disable SSL certificate verification (not recommended for production)",
    )

    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
        logging.getLogger("pywinupdate").setLevel(logging.DEBUG)

    run_integration_test(
        update_id=args.update_id,
        revision_number=args.revision,
        use_redis=args.redis,
        redis_host=args.redis_host,
        redis_port=args.redis_port,
        verify_ssl=not args.no_verify_ssl,
    )


if __name__ == "__main__":
    main()
