"""Tests for pywinupdate SOAP client."""

import pytest

from pywinupdate.soap_client import (
    PROTOCOL_VERSION,
    WSUS_SERVER_SYNC_URL,
    WsussSoapClient,
    _make_soap_envelope,
    _parse_datetime,
    validate_update_id,
)


class TestSoapHelpers:
    """Tests for SOAP helper functions."""

    def test_make_soap_envelope(self) -> None:
        """Test SOAP envelope creation."""
        body = '<TestElement xmlns="http://test.com">content</TestElement>'
        envelope = _make_soap_envelope(body)

        assert "soap:Envelope" in envelope
        assert "soap:Body" in envelope
        assert body in envelope
        assert '<?xml version="1.0"' in envelope

    def test_parse_datetime_valid(self) -> None:
        """Test parsing valid datetime strings."""
        result = _parse_datetime("2024-01-15T10:30:00Z")
        assert result is not None
        assert result.year == 2024
        assert result.month == 1
        assert result.day == 15
        assert result.hour == 10
        assert result.minute == 30

    def test_parse_datetime_with_microseconds(self) -> None:
        """Test parsing datetime with microseconds."""
        result = _parse_datetime("2024-01-15T10:30:00.123456Z")
        assert result is not None
        assert result.microsecond == 123456

    def test_parse_datetime_with_long_microseconds(self) -> None:
        """Test parsing datetime with too many microsecond digits."""
        result = _parse_datetime("2024-01-15T10:30:00.1234567890Z")
        assert result is not None
        # Should truncate to 6 digits
        assert result.microsecond == 123456

    def test_parse_datetime_none(self) -> None:
        """Test parsing None returns None."""
        assert _parse_datetime(None) is None

    def test_parse_datetime_empty(self) -> None:
        """Test parsing empty string returns None."""
        assert _parse_datetime("") is None

    def test_parse_datetime_invalid(self) -> None:
        """Test parsing invalid datetime returns None."""
        assert _parse_datetime("not-a-date") is None


class TestValidateUpdateId:
    """Tests for update ID validation."""

    def test_valid_lowercase(self) -> None:
        """Test valid lowercase GUID."""
        assert validate_update_id("12345678-1234-1234-1234-123456789012") is True

    def test_valid_uppercase(self) -> None:
        """Test valid uppercase GUID."""
        assert validate_update_id("ABCDEF12-3456-7890-ABCD-EF1234567890") is True

    def test_valid_mixed_case(self) -> None:
        """Test valid mixed case GUID."""
        assert validate_update_id("AbCdEf12-3456-7890-AbCd-Ef1234567890") is True

    def test_invalid_empty(self) -> None:
        """Test empty string is invalid."""
        assert validate_update_id("") is False

    def test_invalid_no_dashes(self) -> None:
        """Test GUID without dashes is invalid."""
        assert validate_update_id("12345678123412341234123456789012") is False

    def test_invalid_wrong_format(self) -> None:
        """Test wrong format is invalid."""
        assert validate_update_id("1234-5678-1234-1234-1234-56789012") is False

    def test_invalid_wrong_characters(self) -> None:
        """Test non-hex characters are invalid."""
        assert validate_update_id("GHIJKLMN-1234-1234-1234-123456789012") is False


class TestWsussSoapClient:
    """Tests for WsussSoapClient."""

    def test_init_defaults(self) -> None:
        """Test client initializes with defaults."""
        client = WsussSoapClient()
        assert client.server_url == WSUS_SERVER_SYNC_URL
        assert client.timeout == 60
        assert client.account_name is not None
        assert client.account_guid is not None

    def test_init_custom_values(self) -> None:
        """Test client initializes with custom values."""
        client = WsussSoapClient(
            server_url="https://custom.server/wsus",
            timeout=120,
            account_name="custom-account.local",
            account_guid="custom-guid-123",
        )
        assert client.server_url == "https://custom.server/wsus"
        assert client.timeout == 120
        assert client.account_name == "custom-account.local"
        assert client.account_guid == "custom-guid-123"

    def test_protocol_version(self) -> None:
        """Test protocol version is set."""
        assert PROTOCOL_VERSION == "1.81"
