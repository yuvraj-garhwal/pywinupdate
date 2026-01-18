"""Tests for pywinupdate models."""

from datetime import datetime, timedelta

import pytest

from pywinupdate.models import (
    AuthorizationCookie,
    Cookie,
    LocalizedProperty,
    UpdateIdentity,
    UpdateMetadata,
)


class TestUpdateIdentity:
    """Tests for UpdateIdentity dataclass."""

    def test_create_with_defaults(self) -> None:
        """Test creating identity with default revision."""
        identity = UpdateIdentity(update_id="test-guid-123")
        assert identity.update_id == "test-guid-123"
        assert identity.revision_number == 1

    def test_create_with_revision(self) -> None:
        """Test creating identity with specific revision."""
        identity = UpdateIdentity(update_id="test-guid-456", revision_number=100)
        assert identity.update_id == "test-guid-456"
        assert identity.revision_number == 100

    def test_to_dict(self) -> None:
        """Test converting to dictionary."""
        identity = UpdateIdentity(update_id="test-guid", revision_number=5)
        result = identity.to_dict()
        assert result == {"update_id": "test-guid", "revision_number": 5}


class TestLocalizedProperty:
    """Tests for LocalizedProperty dataclass."""

    def test_create_minimal(self) -> None:
        """Test creating with minimal fields."""
        prop = LocalizedProperty(language="en", title="Test Title")
        assert prop.language == "en"
        assert prop.title == "Test Title"
        assert prop.description == ""

    def test_create_full(self) -> None:
        """Test creating with all fields."""
        prop = LocalizedProperty(
            language="en-US",
            title="Security Update",
            description="This update fixes vulnerabilities.",
        )
        assert prop.language == "en-US"
        assert prop.title == "Security Update"
        assert prop.description == "This update fixes vulnerabilities."

    def test_to_dict(self) -> None:
        """Test converting to dictionary."""
        prop = LocalizedProperty(language="en", title="Test", description="Desc")
        result = prop.to_dict()
        assert result == {"language": "en", "title": "Test", "description": "Desc"}


class TestCookie:
    """Tests for Cookie dataclass."""

    def test_create(self) -> None:
        """Test creating a cookie."""
        expiration = datetime(2024, 12, 31, 23, 59, 59)
        cookie = Cookie(expiration=expiration, encrypted_data="encrypted123")
        assert cookie.expiration == expiration
        assert cookie.encrypted_data == "encrypted123"

    def test_is_expired_false(self) -> None:
        """Test is_expired returns False for future expiration."""
        future = datetime.utcnow() + timedelta(hours=1)
        cookie = Cookie(expiration=future, encrypted_data="data")
        assert cookie.is_expired() is False

    def test_is_expired_true(self) -> None:
        """Test is_expired returns True for past expiration."""
        past = datetime.utcnow() - timedelta(hours=1)
        cookie = Cookie(expiration=past, encrypted_data="data")
        assert cookie.is_expired() is True

    def test_to_dict(self) -> None:
        """Test converting to dictionary."""
        expiration = datetime(2024, 6, 15, 10, 30, 0)
        cookie = Cookie(expiration=expiration, encrypted_data="abc123")
        result = cookie.to_dict()
        assert result["expiration"] == "2024-06-15T10:30:00"
        assert result["encrypted_data"] == "abc123"

    def test_from_dict(self) -> None:
        """Test creating from dictionary."""
        data = {
            "expiration": "2024-06-15T10:30:00",
            "encrypted_data": "xyz789",
        }
        cookie = Cookie.from_dict(data)
        assert cookie.expiration == datetime(2024, 6, 15, 10, 30, 0)
        assert cookie.encrypted_data == "xyz789"


class TestAuthorizationCookie:
    """Tests for AuthorizationCookie dataclass."""

    def test_create(self) -> None:
        """Test creating authorization cookie."""
        auth_cookie = AuthorizationCookie(
            plugin_id="DssTargeting",
            cookie_data="base64data",
        )
        assert auth_cookie.plugin_id == "DssTargeting"
        assert auth_cookie.cookie_data == "base64data"

    def test_to_dict(self) -> None:
        """Test converting to dictionary."""
        auth_cookie = AuthorizationCookie(plugin_id="test", cookie_data="data")
        result = auth_cookie.to_dict()
        assert result == {"plugin_id": "test", "cookie_data": "data"}


class TestUpdateMetadata:
    """Tests for UpdateMetadata dataclass."""

    def test_create_minimal(self) -> None:
        """Test creating metadata with only required field."""
        metadata = UpdateMetadata(update_id="test-id-123")
        assert metadata.update_id == "test-id-123"
        assert metadata.title == ""
        assert metadata.kb_article_ids == []
        assert metadata.revision_number == 1

    def test_create_full(self) -> None:
        """Test creating metadata with all fields."""
        creation_date = datetime(2024, 1, 15, 10, 30)
        metadata = UpdateMetadata(
            update_id="test-id-456",
            revision_number=100,
            title="Security Update for Windows",
            description="This update addresses critical vulnerabilities.",
            kb_article_ids=["5001234", "5001235"],
            classification="Security Updates",
            update_type="Software",
            severity="Critical",
            creation_date=creation_date,
            publication_state="Published",
            is_public=True,
            explicitly_deployable=True,
            product_names=["Windows 11", "Windows 10"],
            support_url="https://support.microsoft.com/kb/5001234",
            more_info_url="https://docs.microsoft.com/updates",
            languages=["en", "es"],
        )
        assert metadata.update_id == "test-id-456"
        assert metadata.title == "Security Update for Windows"
        assert metadata.severity == "Critical"
        assert len(metadata.kb_article_ids) == 2
        assert metadata.creation_date == creation_date

    def test_kb_articles_formatted_without_prefix(self) -> None:
        """Test KB articles are formatted with KB prefix."""
        metadata = UpdateMetadata(
            update_id="test-id",
            kb_article_ids=["5001234", "5001235"],
        )
        formatted = metadata.kb_articles_formatted
        assert formatted == ["KB5001234", "KB5001235"]

    def test_kb_articles_formatted_with_prefix(self) -> None:
        """Test KB articles already with prefix are not double-prefixed."""
        metadata = UpdateMetadata(
            update_id="test-id",
            kb_article_ids=["KB5001234", "kb5001235"],
        )
        formatted = metadata.kb_articles_formatted
        assert formatted == ["KB5001234", "kb5001235"]

    def test_identity_property(self) -> None:
        """Test identity property returns UpdateIdentity."""
        metadata = UpdateMetadata(update_id="guid-123", revision_number=5)
        identity = metadata.identity
        assert isinstance(identity, UpdateIdentity)
        assert identity.update_id == "guid-123"
        assert identity.revision_number == 5

    def test_to_dict(self) -> None:
        """Test converting metadata to dictionary."""
        creation_date = datetime(2024, 1, 15, 10, 30)
        metadata = UpdateMetadata(
            update_id="test-id",
            title="Test Update",
            creation_date=creation_date,
            localized_properties=[
                LocalizedProperty(language="en", title="English Title"),
            ],
        )
        result = metadata.to_dict()

        assert result["update_id"] == "test-id"
        assert result["title"] == "Test Update"
        assert result["creation_date"] == "2024-01-15T10:30:00"
        assert len(result["localized_properties"]) == 1
        assert result["localized_properties"][0]["language"] == "en"

    def test_to_dict_without_creation_date(self) -> None:
        """Test to_dict handles None creation_date."""
        metadata = UpdateMetadata(update_id="test-id")
        result = metadata.to_dict()
        assert result["creation_date"] is None
