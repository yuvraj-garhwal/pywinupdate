"""Data models for Windows Update metadata."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class UpdateIdentity:
    """Represents the identity of a Windows Update.

    Per MS-WSUSSS spec, an update is uniquely identified by UpdateID (GUID)
    and RevisionNumber (int).
    """

    update_id: str
    revision_number: int = 1

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "update_id": self.update_id,
            "revision_number": self.revision_number,
        }


@dataclass
class LocalizedProperty:
    """Localized properties for an update (title, description in specific language)."""

    language: str
    title: str
    description: str = ""

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "language": self.language,
            "title": self.title,
            "description": self.description,
        }


@dataclass
class UpdateMetadata:
    """Represents metadata for a Windows Update.

    Based on MS-WSUSSS XmlUpdateBlob schema containing update metadata returned
    by GetUpdateData.

    Attributes:
        update_id: The unique identifier (GUID) for the update.
        revision_number: The revision number of the update.
        title: The title/name of the update (from default language).
        description: Detailed description of the update.
        kb_article_ids: List of associated KB article IDs.
        classification: The classification the update belongs to.
        update_type: Type of update (Software, Driver, Detectoid, Category).
        severity: MSRC severity rating (Critical, Important, Moderate, Low).
        creation_date: When the update was created.
        publication_state: State of the update (Published, etc.).
        is_public: Whether the update is publicly available.
        explicitly_deployable: Whether the update can be explicitly deployed.
        product_names: List of products this update applies to.
        localized_properties: List of localized properties (title/desc per language).
        support_url: URL for support information.
        more_info_url: URL for additional information.
        handler_id: The handler ID for the update.
        max_download_size: Maximum download size in bytes.
        min_download_size: Minimum download size in bytes.
        superseded_by: List of update IDs that supersede this update.
        supersedes: List of update IDs that this update supersedes.
        languages: List of supported languages.
        raw_xml: The raw XML blob from the server (for debugging/advanced use).
    """

    update_id: str
    revision_number: int = 1
    title: str = ""
    description: str = ""
    kb_article_ids: list[str] = field(default_factory=list)
    classification: str = ""
    update_type: str = ""
    severity: Optional[str] = None
    creation_date: Optional[datetime] = None
    publication_state: str = ""
    is_public: bool = True
    explicitly_deployable: bool = True
    product_names: list[str] = field(default_factory=list)
    localized_properties: list[LocalizedProperty] = field(default_factory=list)
    support_url: str = ""
    more_info_url: str = ""
    handler_id: str = ""
    max_download_size: int = 0
    min_download_size: int = 0
    superseded_by: list[str] = field(default_factory=list)
    supersedes: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)
    raw_xml: str = ""

    @property
    def kb_articles_formatted(self) -> list[str]:
        """Returns KB article IDs formatted with 'KB' prefix."""
        return [f"KB{kb}" if not kb.upper().startswith("KB") else kb for kb in self.kb_article_ids]

    @property
    def identity(self) -> UpdateIdentity:
        """Returns the UpdateIdentity for this update."""
        return UpdateIdentity(
            update_id=self.update_id,
            revision_number=self.revision_number,
        )

    def to_dict(self) -> dict:
        """Convert the metadata to a dictionary."""
        return {
            "update_id": self.update_id,
            "revision_number": self.revision_number,
            "title": self.title,
            "description": self.description,
            "kb_article_ids": self.kb_article_ids,
            "classification": self.classification,
            "update_type": self.update_type,
            "severity": self.severity,
            "creation_date": self.creation_date.isoformat() if self.creation_date else None,
            "publication_state": self.publication_state,
            "is_public": self.is_public,
            "explicitly_deployable": self.explicitly_deployable,
            "product_names": self.product_names,
            "localized_properties": [lp.to_dict() for lp in self.localized_properties],
            "support_url": self.support_url,
            "more_info_url": self.more_info_url,
            "handler_id": self.handler_id,
            "max_download_size": self.max_download_size,
            "min_download_size": self.min_download_size,
            "superseded_by": self.superseded_by,
            "supersedes": self.supersedes,
            "languages": self.languages,
        }


@dataclass
class Cookie:
    """Represents an authorization cookie from the WSUS server.

    The cookie is obtained via the authorization flow and used for
    subsequent API calls.
    """

    expiration: datetime
    encrypted_data: str

    def is_expired(self) -> bool:
        """Check if the cookie has expired."""
        return datetime.utcnow() >= self.expiration

    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return {
            "expiration": self.expiration.isoformat(),
            "encrypted_data": self.encrypted_data,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Cookie":
        """Create Cookie from dictionary."""
        return cls(
            expiration=datetime.fromisoformat(data["expiration"]),
            encrypted_data=data["encrypted_data"],
        )


@dataclass
class AuthorizationCookie:
    """Intermediate authorization cookie from GetAuthorizationCookie."""

    plugin_id: str
    cookie_data: str

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "plugin_id": self.plugin_id,
            "cookie_data": self.cookie_data,
        }
