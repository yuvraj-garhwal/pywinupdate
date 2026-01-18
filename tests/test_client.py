"""Tests for pywinupdate client."""

import pytest

from pywinupdate.client import WindowsUpdateClient
from pywinupdate.exceptions import InvalidUpdateIdError
from pywinupdate.soap_client import validate_update_id


class TestValidateUpdateId:
    """Tests for update ID validation."""

    def test_valid_guid(self) -> None:
        """Test valid GUID format."""
        assert validate_update_id("12345678-1234-1234-1234-123456789012") is True
        assert validate_update_id("abcdef12-3456-7890-abcd-ef1234567890") is True
        assert validate_update_id("ABCDEF12-3456-7890-ABCD-EF1234567890") is True

    def test_invalid_guid(self) -> None:
        """Test invalid GUID formats."""
        assert validate_update_id("") is False
        assert validate_update_id("not-a-guid") is False
        assert validate_update_id("12345678-1234-1234-1234") is False
        assert validate_update_id("12345678-1234-1234-1234-12345678901") is False  # Too short
        assert validate_update_id("12345678-1234-1234-1234-1234567890123") is False  # Too long
        assert validate_update_id("GHIJKLMN-1234-1234-1234-123456789012") is False  # Invalid hex


class TestWindowsUpdateClient:
    """Tests for WindowsUpdateClient."""

    def test_init_default(self) -> None:
        """Test client initializes with defaults."""
        client = WindowsUpdateClient()
        assert client.timeout == 60

    def test_init_custom_timeout(self) -> None:
        """Test client initializes with custom timeout."""
        client = WindowsUpdateClient(timeout=120)
        assert client.timeout == 120

    def test_get_update_metadata_empty_id_raises(self) -> None:
        """Test that empty update_id raises InvalidUpdateIdError."""
        client = WindowsUpdateClient()
        with pytest.raises(InvalidUpdateIdError, match="cannot be empty"):
            client.get_update_metadata("")

    def test_get_update_metadata_whitespace_id_raises(self) -> None:
        """Test that whitespace-only update_id raises InvalidUpdateIdError."""
        client = WindowsUpdateClient()
        with pytest.raises(InvalidUpdateIdError, match="cannot be empty"):
            client.get_update_metadata("   ")

    def test_get_update_metadata_invalid_format_raises(self) -> None:
        """Test that invalid GUID format raises InvalidUpdateIdError."""
        client = WindowsUpdateClient()
        with pytest.raises(InvalidUpdateIdError, match="valid GUID format"):
            client.get_update_metadata("not-a-valid-guid")

    def test_get_multiple_updates_empty_list(self) -> None:
        """Test get_multiple_updates with empty list returns empty dict."""
        client = WindowsUpdateClient()
        results = client.get_multiple_updates([])
        assert results == {}

    def test_get_update_by_kb_not_implemented(self) -> None:
        """Test get_update_by_kb raises NotImplementedError."""
        client = WindowsUpdateClient()
        with pytest.raises(NotImplementedError):
            client.get_update_by_kb("KB5001234")

    def test_is_authenticated_false_initially(self) -> None:
        """Test is_authenticated is False before any requests."""
        client = WindowsUpdateClient()
        assert client.is_authenticated is False

    def test_clear_cache(self) -> None:
        """Test clear_cache doesn't raise."""
        client = WindowsUpdateClient()
        client.clear_cache()  # Should not raise
        assert client.is_authenticated is False
