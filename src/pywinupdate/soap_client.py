"""SOAP client for Windows Update Services Server-Server Protocol (MS-WSUSSS).

This module implements the SOAP-based protocol for fetching Windows Update metadata
from Microsoft Update servers.

Reference: https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-wsusss/
"""

import gzip
import logging
import re
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Optional, Union
from xml.etree.ElementTree import Element

import requests

# Try to import certifi for SSL certificates
try:
    import certifi

    CERTIFI_AVAILABLE = True
except ImportError:
    CERTIFI_AVAILABLE = False

from pywinupdate.exceptions import FetchError, UpdateNotFoundError
from pywinupdate.models import (
    AuthorizationCookie,
    Cookie,
    LocalizedProperty,
    UpdateIdentity,
    UpdateMetadata,
)

logger = logging.getLogger(__name__)

# Microsoft Update Server-Server Sync endpoint
# IMPORTANT: Use sws.update.microsoft.com (not fe2.update.microsoft.com which returns 404)
# Reference: https://github.com/microsoft/update-server-server-sync
WSUS_SERVER_SYNC_URL = (
    "https://sws.update.microsoft.com/ServerSyncWebService/ServerSyncWebService.asmx"
)

# DSS Auth Web Service endpoint
DSS_AUTH_URL = "https://sws.update.microsoft.com/DssAuthWebService/DssAuthWebService.asmx"

# SOAP namespaces
SOAP_NS = "http://schemas.xmlsoap.org/soap/envelope/"
WSUS_NS = "http://www.microsoft.com/SoftwareDistribution"
DSS_AUTH_NS = "http://www.microsoft.com/SoftwareDistribution/Server/DssAuthWebService"
UPDATE_NS = "http://schemas.microsoft.com/msus/2002/12/Update"

# Protocol version - server reports 1.21 as max supported
# Using 1.20 for compatibility (1.81 from docs is too high)
PROTOCOL_VERSION = "1.20"

# Namespace map for XML parsing
NAMESPACES = {
    "soap": SOAP_NS,
    "wsus": WSUS_NS,
    "dss": DSS_AUTH_NS,
    "upd": UPDATE_NS,
}


def _make_soap_envelope(body_content: str) -> str:
    """Wrap content in SOAP envelope."""
    return f"""<?xml version="1.0" encoding="utf-8"?>
<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"
               xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
               xmlns:xsd="http://www.w3.org/2001/XMLSchema">
  <soap:Body>
    {body_content}
  </soap:Body>
</soap:Envelope>"""


def _parse_soap_response(response_text: str) -> Element:
    """Parse SOAP response and extract body content."""
    root = ET.fromstring(response_text)
    body = root.find("soap:Body", NAMESPACES)
    if body is None:
        raise FetchError("Invalid SOAP response: no Body element found")

    # Check for SOAP fault
    fault = body.find("soap:Fault", NAMESPACES)
    if fault is not None:
        fault_string = fault.findtext("faultstring", "Unknown error")
        detail = fault.find("detail")
        error_code = detail.findtext("ErrorCode", "") if detail is not None else ""
        raise FetchError(f"SOAP Fault: {error_code} - {fault_string}")

    return body


def _parse_datetime(date_str: Optional[str]) -> Optional[datetime]:
    """Parse datetime string from XML."""
    if not date_str:
        return None
    try:
        # Handle various datetime formats from MS
        date_str = date_str.rstrip("Z")
        if "." in date_str:
            # Truncate microseconds if too long
            parts = date_str.split(".")
            if len(parts[1]) > 6:
                parts[1] = parts[1][:6]
            date_str = ".".join(parts)
            return datetime.strptime(date_str, "%Y-%m-%dT%H:%M:%S.%f")
        return datetime.strptime(date_str, "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        logger.warning(f"Failed to parse datetime: {date_str}")
        return None


def _decompress_blob(compressed_data: str) -> str:
    """Decompress XmlUpdateBlobCompressed (base64 encoded, gzip compressed)."""
    import base64

    try:
        decoded = base64.b64decode(compressed_data)
        # The blob is in MS-CAB or gzip format
        # Try gzip first
        try:
            decompressed = gzip.decompress(decoded)
            return decompressed.decode("utf-8")
        except gzip.BadGzipFile:
            # May be raw XML or different compression
            # Try to decode as-is
            return decoded.decode("utf-8", errors="ignore")
    except Exception as e:
        logger.warning(f"Failed to decompress blob: {e}")
        return ""


class WsussSoapClient:
    """SOAP client for MS-WSUSSS protocol.

    Implements the Windows Update Services Server-Server Protocol to fetch
    update metadata from Microsoft Update servers.
    """

    def __init__(
        self,
        server_url: str = WSUS_SERVER_SYNC_URL,
        auth_url: str = DSS_AUTH_URL,
        timeout: int = 60,
        account_name: Optional[str] = None,
        account_guid: Optional[str] = None,
        verify_ssl: Union[bool, str] = True,
    ) -> None:
        """Initialize the SOAP client.

        Args:
            server_url: URL of the Server Sync Web Service.
            auth_url: URL of the DSS Auth Web Service.
            timeout: Request timeout in seconds.
            account_name: Account name for authorization (generated if not provided).
            account_guid: Account GUID for authorization (generated if not provided).
            verify_ssl: SSL verification. True uses certifi if available, False disables,
                       or provide path to CA bundle.
        """
        self.server_url = server_url
        self.auth_url = auth_url
        self.timeout = timeout
        self.account_name = account_name or f"pywinupdate-{uuid.uuid4().hex[:8]}.local"
        self.account_guid = account_guid or str(uuid.uuid4())

        # Handle SSL verification
        if verify_ssl is True and CERTIFI_AVAILABLE:
            self._verify_ssl: Union[bool, str] = certifi.where()
        else:
            self._verify_ssl = verify_ssl

        self._session = requests.Session()
        self._session.headers.update(
            {
                "Content-Type": "text/xml; charset=utf-8",
                "User-Agent": "pywinupdate/0.1.0",
            }
        )

    def _send_request(self, url: str, soap_action: str, body: str) -> Element:
        """Send SOAP request and return parsed response body."""
        envelope = _make_soap_envelope(body)
        headers = {"SOAPAction": f'"{soap_action}"'}

        try:
            response = self._session.post(
                url,
                data=envelope.encode("utf-8"),
                headers=headers,
                timeout=self.timeout,
                verify=self._verify_ssl,
            )

            # Check for SOAP fault even on non-200 responses
            if response.status_code >= 400:
                # Try to parse SOAP fault for better error message
                try:
                    fault_msg = self._extract_soap_fault(response.text)
                    if fault_msg:
                        # Check for "update not found" type errors
                        is_not_found = (
                            "Missing results" in fault_msg
                            or "could not return all requested" in fault_msg
                        )
                        if is_not_found:
                            raise UpdateNotFoundError(
                                f"Update not found in Microsoft catalog: {fault_msg}"
                            )
                        raise FetchError(f"SOAP Fault: {fault_msg}")
                except (ET.ParseError, AttributeError):
                    pass
                response.raise_for_status()

            return _parse_soap_response(response.text)
        except requests.RequestException as e:
            raise FetchError(f"HTTP request failed: {e}", cause=e) from e

    def _extract_soap_fault(self, response_text: str) -> Optional[str]:
        """Extract fault message from SOAP fault response."""
        try:
            root = ET.fromstring(response_text)

            # First, look for detailed Message element (contains the actual error)
            # The Message element is typically in the detail section
            for elem in root.iter():
                tag_name = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
                if tag_name == "Message" and elem.text and len(elem.text) > 10:
                    return elem.text

            # Fall back to faultstring
            for elem in root.iter():
                tag_name = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
                if tag_name == "faultstring" and elem.text:
                    return elem.text
        except Exception:
            pass
        return None

    def get_auth_config(self) -> dict:
        """Call GetAuthConfig to get authorization service info.

        Returns:
            Dict with auth plugin info including ServiceUrl.
        """
        body = '<GetAuthConfig xmlns="http://www.microsoft.com/SoftwareDistribution" />'

        response_body = self._send_request(
            self.server_url,
            "http://www.microsoft.com/SoftwareDistribution/GetAuthConfig",
            body,
        )

        result = response_body.find(".//wsus:GetAuthConfigResult", NAMESPACES)
        if result is None:
            raise FetchError("GetAuthConfig: No result in response")

        auth_info = result.find(".//wsus:AuthPlugInInfo", NAMESPACES)
        if auth_info is None:
            raise FetchError("GetAuthConfig: No AuthPlugInInfo in response")

        return {
            "plugin_id": auth_info.findtext("wsus:PlugInID", "", NAMESPACES),
            "service_url": auth_info.findtext("wsus:ServiceUrl", "", NAMESPACES),
            "parameter": auth_info.findtext("wsus:Parameter", "", NAMESPACES),
        }

    def get_authorization_cookie(self) -> AuthorizationCookie:
        """Call GetAuthorizationCookie to get authorization cookie.

        Returns:
            AuthorizationCookie containing plugin ID and cookie data.
        """
        body = f"""<GetAuthorizationCookie xmlns="http://www.microsoft.com/SoftwareDistribution/Server/DssAuthWebService">
      <accountName>{self.account_name}</accountName>
      <accountGuid>{self.account_guid}</accountGuid>
    </GetAuthorizationCookie>"""

        response_body = self._send_request(
            self.auth_url,
            "http://www.microsoft.com/SoftwareDistribution/Server/DssAuthWebService/GetAuthorizationCookie",
            body,
        )

        result = response_body.find(".//dss:GetAuthorizationCookieResult", NAMESPACES)
        if result is None:
            raise FetchError("GetAuthorizationCookie: No result in response")

        plugin_id = result.findtext("dss:PlugInId", "", NAMESPACES)
        cookie_data = result.findtext("dss:CookieData", "", NAMESPACES)

        return AuthorizationCookie(plugin_id=plugin_id, cookie_data=cookie_data)

    def get_cookie(
        self, auth_cookie: AuthorizationCookie, old_cookie: Optional[Cookie] = None
    ) -> Cookie:
        """Call GetCookie to exchange authorization cookie for session cookie.

        Args:
            auth_cookie: Authorization cookie from GetAuthorizationCookie.
            old_cookie: Optional existing cookie to refresh.

        Returns:
            Session Cookie for subsequent API calls.
        """
        old_cookie_xml = ""
        if old_cookie:
            old_cookie_xml = f"""<oldCookie>
        <Expiration>{old_cookie.expiration.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]}Z</Expiration>
        <EncryptedData>{old_cookie.encrypted_data}</EncryptedData>
      </oldCookie>"""

        body = f"""<GetCookie xmlns="http://www.microsoft.com/SoftwareDistribution">
      <authCookies>
        <AuthorizationCookie>
          <PlugInId>{auth_cookie.plugin_id}</PlugInId>
          <CookieData>{auth_cookie.cookie_data}</CookieData>
        </AuthorizationCookie>
      </authCookies>
      {old_cookie_xml}
      <protocolVersion>{PROTOCOL_VERSION}</protocolVersion>
    </GetCookie>"""

        response_body = self._send_request(
            self.server_url,
            "http://www.microsoft.com/SoftwareDistribution/GetCookie",
            body,
        )

        result = response_body.find(".//wsus:GetCookieResult", NAMESPACES)
        if result is None:
            raise FetchError("GetCookie: No result in response")

        expiration_str = result.findtext("wsus:Expiration", "", NAMESPACES)
        encrypted_data = result.findtext("wsus:EncryptedData", "", NAMESPACES)

        expiration = _parse_datetime(expiration_str)
        if expiration is None:
            raise FetchError(f"GetCookie: Invalid expiration date: {expiration_str}")

        return Cookie(expiration=expiration, encrypted_data=encrypted_data)

    def authorize(self) -> Cookie:
        """Perform full authorization flow.

        Executes: GetAuthConfig → GetAuthorizationCookie → GetCookie

        Returns:
            Session Cookie for API calls.
        """
        logger.info("Starting authorization flow")

        # Step 1: Get auth config
        logger.debug("Calling GetAuthConfig")
        self.get_auth_config()

        # Step 2: Get authorization cookie
        logger.debug("Calling GetAuthorizationCookie")
        auth_cookie = self.get_authorization_cookie()

        # Step 3: Exchange for session cookie
        logger.debug("Calling GetCookie")
        cookie = self.get_cookie(auth_cookie)

        logger.info(f"Authorization successful, cookie expires: {cookie.expiration}")
        return cookie

    def get_update_data(
        self,
        cookie: Cookie,
        update_ids: list[UpdateIdentity],
    ) -> list[UpdateMetadata]:
        """Call GetUpdateData to fetch metadata for updates.

        Args:
            cookie: Valid session cookie from authorization.
            update_ids: List of UpdateIdentity objects to fetch.

        Returns:
            List of UpdateMetadata objects.

        Raises:
            FetchError: If the request fails.
            UpdateNotFoundError: If an update is not found.
        """
        if not update_ids:
            return []

        if cookie.is_expired():
            raise FetchError("Cookie has expired, re-authorization required")

        # Build updateIds XML
        update_ids_xml = "\n".join(
            f"""        <UpdateIdentity>
          <UpdateID>{uid.update_id}</UpdateID>
          <RevisionNumber>{uid.revision_number}</RevisionNumber>
        </UpdateIdentity>"""
            for uid in update_ids
        )

        body = f"""<GetUpdateData xmlns="http://www.microsoft.com/SoftwareDistribution">
      <cookie>
        <Expiration>{cookie.expiration.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]}Z</Expiration>
        <EncryptedData>{cookie.encrypted_data}</EncryptedData>
      </cookie>
      <updateIds>
{update_ids_xml}
      </updateIds>
    </GetUpdateData>"""

        response_body = self._send_request(
            self.server_url,
            "http://www.microsoft.com/SoftwareDistribution/GetUpdateData",
            body,
        )

        result = response_body.find(".//wsus:GetUpdateDataResult", NAMESPACES)
        if result is None:
            raise FetchError("GetUpdateData: No result in response")

        updates_elem = result.find("wsus:updates", NAMESPACES)
        if updates_elem is None:
            return []

        updates = []
        for update_data in updates_elem.findall("wsus:ServerSyncUpdateData", NAMESPACES):
            metadata = self._parse_update_data(update_data)
            if metadata:
                updates.append(metadata)

        return updates

    def _parse_update_data(self, update_data: Element) -> Optional[UpdateMetadata]:
        """Parse ServerSyncUpdateData element into UpdateMetadata."""
        # Get update identity
        id_elem = update_data.find("wsus:Id", NAMESPACES)
        if id_elem is None:
            return None

        update_id = id_elem.findtext("wsus:UpdateID", "", NAMESPACES)
        revision_number = int(id_elem.findtext("wsus:RevisionNumber", "1", NAMESPACES))

        # Get XML blob (may be compressed or uncompressed)
        xml_blob = update_data.findtext("wsus:XmlUpdateBlob", "", NAMESPACES)
        xml_blob_compressed = update_data.findtext("wsus:XmlUpdateBlobCompressed", "", NAMESPACES)

        if xml_blob_compressed:
            xml_blob = _decompress_blob(xml_blob_compressed)

        if not xml_blob:
            # Return minimal metadata if no blob
            return UpdateMetadata(
                update_id=update_id,
                revision_number=revision_number,
            )

        # Parse the update XML blob
        return self._parse_update_xml(update_id, revision_number, xml_blob)

    def _parse_update_xml(
        self,
        update_id: str,
        revision_number: int,
        xml_blob: str,
    ) -> UpdateMetadata:
        """Parse the XmlUpdateBlob content into UpdateMetadata."""
        metadata = UpdateMetadata(
            update_id=update_id,
            revision_number=revision_number,
            raw_xml=xml_blob,
        )

        try:
            # The blob may contain the upd:Update element or be wrapped
            if not xml_blob.strip().startswith("<"):
                return metadata

            # Parse XML
            root = ET.fromstring(xml_blob)

            # Handle different root elements
            update_elem = root
            if root.tag != f"{{{UPDATE_NS}}}Update":
                update_elem = root.find(f".//{{{UPDATE_NS}}}Update")
                if update_elem is None:
                    update_elem = root

            # Parse Properties
            props = update_elem.find(f".//{{{UPDATE_NS}}}Properties")
            if props is not None:
                metadata.update_type = props.get("UpdateType", "")
                explicitly = props.get("ExplicitlyDeployable", "true")
                metadata.explicitly_deployable = explicitly.lower() == "true"
                metadata.is_public = props.get("IsPublic", "true").lower() == "true"
                metadata.publication_state = props.get("PublicationState", "")
                metadata.handler_id = props.get("HandlerId", "")

                creation_date = props.get("CreationDate")
                if creation_date:
                    metadata.creation_date = _parse_datetime(creation_date)

                # MSRC Severity
                msrc_severity = props.get("MsrcSeverity")
                if msrc_severity:
                    metadata.severity = msrc_severity

            # Parse LocalizedProperties - collect all first, then prefer English
            english_title = ""
            english_desc = ""
            first_title = ""
            first_desc = ""

            for loc_props in update_elem.findall(f".//{{{UPDATE_NS}}}LocalizedProperties"):
                lang = loc_props.findtext(f"{{{UPDATE_NS}}}Language", "en")
                title = loc_props.findtext(f"{{{UPDATE_NS}}}Title", "")
                desc = loc_props.findtext(f"{{{UPDATE_NS}}}Description", "")

                metadata.localized_properties.append(
                    LocalizedProperty(language=lang, title=title, description=desc)
                )

                # Track first and English values
                if not first_title and title:
                    first_title = title
                if not first_desc and desc:
                    first_desc = desc

                # Prefer English (en) for default
                if lang.lower() == "en":
                    english_title = title
                    english_desc = desc

                if lang not in metadata.languages:
                    metadata.languages.append(lang)

            # Set title/description: prefer English, fallback to first available
            metadata.title = english_title or first_title
            metadata.description = english_desc or first_desc

            # Parse KB Article IDs
            for kb_elem in update_elem.findall(f".//{{{UPDATE_NS}}}KBArticleID"):
                if kb_elem.text:
                    metadata.kb_article_ids.append(kb_elem.text)

            # Parse More Info URL
            more_info = update_elem.find(f".//{{{UPDATE_NS}}}MoreInfoUrl")
            if more_info is not None and more_info.text:
                metadata.more_info_url = more_info.text

            # Parse Support URL
            support_url = update_elem.find(f".//{{{UPDATE_NS}}}SupportUrl")
            if support_url is not None and support_url.text:
                metadata.support_url = support_url.text

            # Parse file sizes
            for file_elem in update_elem.findall(f".//{{{UPDATE_NS}}}File"):
                size = file_elem.get("Size")
                if size:
                    size_int = int(size)
                    metadata.max_download_size = max(metadata.max_download_size, size_int)
                    if metadata.min_download_size == 0:
                        metadata.min_download_size = size_int
                    else:
                        metadata.min_download_size = min(metadata.min_download_size, size_int)

            # Parse supersedence relationships
            for supersedes in update_elem.findall(f".//{{{UPDATE_NS}}}Supersedes"):
                superseded_id = supersedes.find(f".//{{{UPDATE_NS}}}UpdateIdentity")
                if superseded_id is not None:
                    sid = superseded_id.get("UpdateID")
                    if sid:
                        metadata.supersedes.append(sid)

            for superseded_by in update_elem.findall(f".//{{{UPDATE_NS}}}SupersededBy"):
                superseder_id = superseded_by.find(f".//{{{UPDATE_NS}}}UpdateIdentity")
                if superseder_id is not None:
                    sid = superseder_id.get("UpdateID")
                    if sid:
                        metadata.superseded_by.append(sid)

        except ET.ParseError as e:
            logger.warning(f"Failed to parse update XML for {update_id}: {e}")

        return metadata


def validate_update_id(update_id: str) -> bool:
    """Validate that update_id is a valid GUID format."""
    guid_pattern = re.compile(
        r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
    )
    return bool(guid_pattern.match(update_id))
