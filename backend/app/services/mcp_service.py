"""MCP Server configuration management service.

Manages MCP server connections via Streamable HTTP protocol.
Handles add/remove/list/enable/disable/retry for per-user MCP server configurations.
Supports API Key and OAuth 2.1 authentication.
"""

import hashlib
import json
import logging
import secrets
import time
import base64
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.models.mcp_server_config import (
    MCPServerConfig,
    MCPServerStatus,
    MCPTargetType,
    MCPAuthType,
)

logger = logging.getLogger(__name__)

OAUTH_STATE_PREFIX = "mcp_oauth_state:"
OAUTH_STATE_TTL = 600  # 10 minutes


async def discover_oauth_metadata(endpoint: str, redirect_uri: str) -> dict:
    """Discover OAuth configuration from an MCP server.

    Follows MCP OAuth discovery:
    1. POST to endpoint -> 401 with WWW-Authenticate header
    2. Fetch Protected Resource Metadata
    3. Fetch OAuth Authorization Server Metadata
    4. Attempt Dynamic Client Registration

    Returns dict with discovered info and whether DCR succeeded.
    """
    from urllib.parse import urlparse, urljoin
    import re as _re

    result = {
        "authorization_endpoint": None,
        "token_endpoint": None,
        "scopes": None,
        "dcr_supported": False,
        "client_id": None,
        "client_secret": None,
        "token_endpoint_auth_method": None,
    }

    parsed = urlparse(endpoint)
    base_url = f"{parsed.scheme}://{parsed.netloc}"

    async with httpx.AsyncClient(follow_redirects=True, timeout=15) as client:
        # Step 1: POST to endpoint to get 401 with WWW-Authenticate
        try:
            resp = await client.post(endpoint, json={"jsonrpc": "2.0", "method": "initialize", "id": 1})
        except Exception as e:
            logger.warning(f"OAuth discovery: failed to probe endpoint {endpoint}: {e}")
            return result

        if resp.status_code != 401:
            logger.info(f"OAuth discovery: endpoint returned {resp.status_code}, not 401")
            return result

        www_auth = resp.headers.get("www-authenticate", "")
        logger.info(f"OAuth discovery: WWW-Authenticate = {www_auth}")

        # Parse resource_metadata URL from header
        resource_metadata_url = None
        rm_match = _re.search(r'resource_metadata="([^"]+)"', www_auth)
        if rm_match:
            resource_metadata_url = rm_match.group(1)

        # Also extract scope from header
        scope_match = _re.search(r'scope="([^"]+)"', www_auth)
        if scope_match:
            result["scopes"] = scope_match.group(1)

        # Step 2: Fetch Protected Resource Metadata
        if not resource_metadata_url:
            # Fallback: try well-known path
            resource_metadata_url = f"{base_url}/.well-known/oauth-protected-resource"

        auth_server_url = None
        try:
            rm_resp = await client.get(resource_metadata_url)
            if rm_resp.status_code == 200:
                rm_data = rm_resp.json()
                # Get authorization server
                auth_servers = rm_data.get("authorization_servers", [])
                if auth_servers:
                    auth_server_url = auth_servers[0]
                # Get scopes if not already set
                if not result["scopes"]:
                    scopes_supported = rm_data.get("scopes_supported", [])
                    if scopes_supported:
                        result["scopes"] = " ".join(scopes_supported)
        except Exception as e:
            logger.warning(f"OAuth discovery: failed to fetch resource metadata: {e}")

        # Step 3: Fetch OAuth Authorization Server Metadata
        if auth_server_url:
            auth_server_parsed = urlparse(auth_server_url)
            as_metadata_url = f"{auth_server_parsed.scheme}://{auth_server_parsed.netloc}/.well-known/oauth-authorization-server"
        else:
            as_metadata_url = f"{base_url}/.well-known/oauth-authorization-server"

        try:
            as_resp = await client.get(as_metadata_url)
            if as_resp.status_code == 200:
                as_data = as_resp.json()
                result["authorization_endpoint"] = as_data.get("authorization_endpoint")
                result["token_endpoint"] = as_data.get("token_endpoint")
                result["token_endpoint_auth_method"] = (
                    as_data.get("token_endpoint_auth_methods_supported", [None])[0]
                )
                registration_endpoint = as_data.get("registration_endpoint")

                # Update scopes from server metadata if not set
                if not result["scopes"]:
                    scopes_supported = as_data.get("scopes_supported", [])
                    if scopes_supported:
                        result["scopes"] = " ".join(scopes_supported)
            else:
                logger.info(f"OAuth discovery: auth server metadata returned {as_resp.status_code}")
                return result
        except Exception as e:
            logger.warning(f"OAuth discovery: failed to fetch auth server metadata: {e}")
            return result

        # Step 4: Attempt Dynamic Client Registration
        if registration_endpoint:
            try:
                dcr_resp = await client.post(
                    registration_endpoint,
                    json={
                        "redirect_uris": [redirect_uri],
                        "grant_types": ["authorization_code", "refresh_token"],
                        "response_types": ["code"],
                        "token_endpoint_auth_method": "client_secret_post",
                        "client_name": "Zmead AI",
                    },
                )
                if dcr_resp.status_code in (200, 201):
                    dcr_data = dcr_resp.json()
                    result["dcr_supported"] = True
                    result["client_id"] = dcr_data.get("client_id")
                    result["client_secret"] = dcr_data.get("client_secret")
                    logger.info("OAuth discovery: DCR succeeded")
                else:
                    logger.info(
                        f"OAuth discovery: DCR returned {dcr_resp.status_code}, "
                        "user must provide client credentials"
                    )
            except Exception as e:
                logger.warning(f"OAuth discovery: DCR failed: {e}")

    return result


class MCPService:
    """MCP Server configuration management service.

    Persists per-user MCP server configs (Streamable HTTP) in MySQL.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    async def _get_config(
        self, server_id: str, user_id: str
    ) -> Optional[MCPServerConfig]:
        result = await self.db.execute(
            select(MCPServerConfig).where(
                MCPServerConfig.id == server_id,
                MCPServerConfig.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def add_server(
        self,
        user_id: str,
        name: str,
        endpoint: str,
        description: str | None = None,
        auth_type_str: str = "none",
        api_key: str | None = None,
        auth_header: str | None = None,
        client_id: str | None = None,
        client_secret: str | None = None,
        authorization_url: str | None = None,
        token_url: str | None = None,
        scopes: str | None = None,
    ) -> dict:
        """Add an MCP server configuration (Streamable HTTP)."""
        server_id = str(uuid4())
        now = datetime.now(timezone.utc)

        # Determine auth type
        if auth_type_str == "oauth":
            auth_type = MCPAuthType.OAUTH
            auth_config = {
                "client_id": client_id or "",
                "client_secret": client_secret or "",
                "authorization_url": authorization_url or "",
                "token_url": token_url or "",
                "scopes": scopes or "",
            }
        elif auth_type_str == "api_key" or api_key:
            auth_type = MCPAuthType.API_KEY
            auth_config = None
            if api_key:
                auth_config = {"api_key": api_key}
                if auth_header:
                    auth_config["auth_header"] = auth_header
        else:
            auth_type = MCPAuthType.NONE
            auth_config = None

        config = MCPServerConfig(
            id=server_id,
            user_id=user_id,
            name=name,
            description=description,
            target_type=MCPTargetType.MCP_SERVER,
            gateway_endpoint=endpoint,
            connection_config={"endpoint": endpoint},
            auth_type=auth_type,
            auth_config=auth_config,
            status=MCPServerStatus.ACTIVE,
            last_connected_at=now,
            created_at=now,
            updated_at=now,
        )

        self.db.add(config)
        await self.db.flush()
        return self._to_dict(config)

    async def remove_server(self, user_id: str, server_id: str) -> bool:
        """Remove an MCP server configuration. Returns True if deleted."""
        config = await self._get_config(server_id, user_id)
        if config is None:
            return False
        await self.db.delete(config)
        await self.db.flush()
        return True

    async def list_servers(self, user_id: str) -> list[dict]:
        """List all MCP server configurations for a user."""
        result = await self.db.execute(
            select(MCPServerConfig)
            .where(MCPServerConfig.user_id == user_id)
            .order_by(MCPServerConfig.created_at.desc())
        )
        configs = result.scalars().all()
        return [self._to_dict(c) for c in configs]

    async def get_active_configs(self, user_id: str) -> list[MCPServerConfig]:
        """Get active MCP server configs for Agent initialization.

        Returns ORM objects so the caller can access gateway_endpoint,
        auth_config, etc. directly. Only returns ACTIVE servers (not
        disabled or error).
        """
        result = await self.db.execute(
            select(MCPServerConfig).where(
                MCPServerConfig.user_id == user_id,
                MCPServerConfig.status == MCPServerStatus.ACTIVE,
            )
        )
        return list(result.scalars().all())

    async def update_status(
        self, server_id: str, user_id: str, status: str
    ) -> Optional[dict]:
        """Update the status of an MCP server config."""
        config = await self._get_config(server_id, user_id)
        if config is None:
            return None

        config.status = MCPServerStatus(status)
        if status == MCPServerStatus.ACTIVE.value:
            config.last_connected_at = datetime.now(timezone.utc)
        await self.db.flush()
        await self.db.refresh(config)
        return self._to_dict(config)

    async def disable_server(
        self, server_id: str, user_id: str
    ) -> Optional[dict]:
        """Disable an MCP server — agent will skip it."""
        return await self.update_status(server_id, user_id, MCPServerStatus.DISABLED.value)

    async def enable_server(
        self, server_id: str, user_id: str
    ) -> Optional[dict]:
        """Re-enable a disabled MCP server — sets status to active."""
        return await self.update_status(server_id, user_id, MCPServerStatus.ACTIVE.value)

    async def retry_server(
        self, server_id: str, user_id: str
    ) -> Optional[dict]:
        """Retry an errored MCP server — sets status back to active."""
        return await self.update_status(server_id, user_id, MCPServerStatus.ACTIVE.value)

    async def update_server(
        self,
        server_id: str,
        user_id: str,
        name: str | None = None,
        endpoint: str | None = None,
        description: str | None = None,
        api_key: str | None = None,
        auth_header: str | None = None,
        clear_api_key: bool = False,
    ) -> Optional[dict]:
        """Update an existing MCP server configuration."""
        config = await self._get_config(server_id, user_id)
        if config is None:
            return None

        if name is not None:
            config.name = name
        if description is not None:
            config.description = description
        if endpoint is not None:
            config.gateway_endpoint = endpoint
            config.connection_config = {"endpoint": endpoint}

        if clear_api_key:
            config.auth_type = MCPAuthType.NONE
            config.auth_config = None
        elif api_key is not None:
            config.auth_type = MCPAuthType.API_KEY
            ac = {"api_key": api_key}
            if auth_header:
                ac["auth_header"] = auth_header
            config.auth_config = ac
        elif auth_header is not None:
            # Update just the header name without changing the key
            existing = config.auth_config or {}
            if existing.get("api_key"):
                existing["auth_header"] = auth_header
                config.auth_config = existing

        await self.db.flush()
        await self.db.refresh(config)
        return self._to_dict(config)

    # ------------------------------------------------------------------
    # OAuth 2.1 Operations
    # ------------------------------------------------------------------

    async def discover_and_store_oauth(
        self, server_id: str, user_id: str, redirect_uri: str
    ) -> dict:
        """Run OAuth metadata discovery and store results in auth_config.

        Returns dict with discovery results including whether DCR succeeded.
        """
        config = await self._get_config(server_id, user_id)
        if config is None:
            raise ValueError("MCP server not found")

        endpoint = config.gateway_endpoint
        if not endpoint:
            raise ValueError("Server has no endpoint configured")

        discovery = await discover_oauth_metadata(endpoint, redirect_uri)

        # Merge discovery results into existing auth_config
        auth_config = config.auth_config or {}
        if discovery["authorization_endpoint"]:
            auth_config["authorization_endpoint"] = discovery["authorization_endpoint"]
            # Keep legacy key for backwards compat with initiate_oauth
            auth_config["authorization_url"] = discovery["authorization_endpoint"]
        if discovery["token_endpoint"]:
            auth_config["token_endpoint"] = discovery["token_endpoint"]
            auth_config["token_url"] = discovery["token_endpoint"]
        if discovery["scopes"]:
            auth_config["scopes"] = discovery["scopes"]
        if discovery["token_endpoint_auth_method"]:
            auth_config["token_endpoint_auth_method"] = discovery["token_endpoint_auth_method"]
        if discovery["dcr_supported"]:
            auth_config["dcr_supported"] = True
            if discovery["client_id"]:
                auth_config["client_id"] = discovery["client_id"]
            if discovery["client_secret"]:
                auth_config["client_secret"] = discovery["client_secret"]
        else:
            auth_config["dcr_supported"] = False

        config.auth_config = auth_config
        flag_modified(config, "auth_config")

        await self.db.flush()
        await self.db.refresh(config)

        needs_client_credentials = (
            not discovery["dcr_supported"] and not auth_config.get("client_id")
        )

        return {
            "authorization_endpoint": discovery["authorization_endpoint"],
            "token_endpoint": discovery["token_endpoint"],
            "scopes": discovery["scopes"],
            "dcr_supported": discovery["dcr_supported"],
            "client_id": auth_config.get("client_id"),
            "needs_client_credentials": needs_client_credentials,
        }

    async def update_oauth_credentials(
        self,
        server_id: str,
        user_id: str,
        client_id: str,
        client_secret: str | None = None,
        scopes: str | None = None,
        authorization_url: str | None = None,
    ) -> dict:
        """Update OAuth client credentials for a server (after discovery fails DCR).

        Optionally overrides discovered scopes and authorization_url when the
        provider's MCP-specific endpoint doesn't work with pre-registered apps.
        """
        config = await self._get_config(server_id, user_id)
        if config is None:
            raise ValueError("MCP server not found")

        auth_config = config.auth_config or {}
        auth_config["client_id"] = client_id
        if client_secret:
            auth_config["client_secret"] = client_secret
        if scopes is not None:
            auth_config["scopes"] = scopes
        if authorization_url:
            auth_config["authorization_endpoint"] = authorization_url
            auth_config["authorization_url"] = authorization_url

        config.auth_config = auth_config
        flag_modified(config, "auth_config")

        await self.db.flush()
        await self.db.refresh(config)
        return self._to_dict(config)

    async def initiate_oauth(
        self, server_id: str, user_id: str, redirect_uri: str, redis_client
    ) -> dict:
        """Initiate OAuth 2.1 authorization flow with PKCE.

        Returns authorization URL and state for the frontend to redirect to.
        """
        config = await self._get_config(server_id, user_id)
        if config is None:
            raise ValueError("MCP server not found")
        if config.auth_type != MCPAuthType.OAUTH:
            raise ValueError("Server is not configured for OAuth")

        auth_config = config.auth_config or {}
        # Prefer discovered endpoint over user-provided
        authorization_url = (
            auth_config.get("authorization_endpoint")
            or auth_config.get("authorization_url")
        )
        client_id = auth_config.get("client_id")
        scopes = auth_config.get("scopes", "")

        if not authorization_url or not client_id:
            raise ValueError("OAuth configuration incomplete: missing authorization_url or client_id")

        # Generate PKCE code_verifier and code_challenge
        code_verifier = secrets.token_urlsafe(64)
        code_challenge = base64.urlsafe_b64encode(
            hashlib.sha256(code_verifier.encode()).digest()
        ).rstrip(b"=").decode()

        # Generate state
        state = secrets.token_urlsafe(32)

        # Store state in Redis
        state_data = json.dumps({
            "server_id": server_id,
            "user_id": user_id,
            "code_verifier": code_verifier,
            "redirect_uri": redirect_uri,
        })
        await redis_client.setex(
            f"{OAUTH_STATE_PREFIX}{state}",
            OAUTH_STATE_TTL,
            state_data,
        )

        # Build authorization URL
        params = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        if scopes:
            params["scope"] = scopes

        separator = "&" if "?" in authorization_url else "?"
        query_string = "&".join(f"{k}={v}" for k, v in params.items())
        full_auth_url = f"{authorization_url}{separator}{query_string}"

        return {
            "authorization_url": full_auth_url,
            "state": state,
        }

    async def complete_oauth(self, code: str, state: str, redis_client) -> dict:
        """Complete OAuth 2.1 authorization by exchanging code for tokens.

        Returns the updated server config dict.
        """
        # Look up state from Redis
        state_key = f"{OAUTH_STATE_PREFIX}{state}"
        state_data_raw = await redis_client.get(state_key)
        if not state_data_raw:
            raise ValueError("Invalid or expired OAuth state")

        state_data = json.loads(state_data_raw)
        server_id = state_data["server_id"]
        user_id = state_data["user_id"]
        code_verifier = state_data["code_verifier"]
        redirect_uri = state_data["redirect_uri"]

        # Load server config
        config = await self._get_config(server_id, user_id)
        if config is None:
            raise ValueError("MCP server not found")

        auth_config = config.auth_config or {}
        # Prefer discovered endpoint over user-provided
        token_url = (
            auth_config.get("token_endpoint")
            or auth_config.get("token_url")
        )
        client_id = auth_config.get("client_id")
        client_secret = auth_config.get("client_secret")
        token_auth_method = auth_config.get("token_endpoint_auth_method")

        if not token_url or not client_id:
            raise ValueError("OAuth configuration incomplete: missing token_url or client_id")

        # Exchange code for tokens
        token_data = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "code_verifier": code_verifier,
        }

        # Determine auth method: HTTP Basic or POST body
        request_headers = {"Accept": "application/json"}
        auth = None
        if token_auth_method == "client_secret_basic" and client_secret:
            # HTTP Basic Auth (used by Figma and others)
            auth = httpx.BasicAuth(client_id, client_secret)
        else:
            # Default: client credentials in POST body
            token_data["client_id"] = client_id
            if client_secret:
                token_data["client_secret"] = client_secret

        async with httpx.AsyncClient() as http_client:
            response = await http_client.post(
                token_url,
                data=token_data,
                headers=request_headers,
                auth=auth,
            )
            if response.status_code != 200:
                logger.error(f"OAuth token exchange failed: {response.status_code} {response.text}")
                raise ValueError(f"Token exchange failed: {response.status_code}")

            tokens = response.json()

        # Store tokens in auth_config
        auth_config["access_token"] = tokens.get("access_token", "")
        if tokens.get("refresh_token"):
            auth_config["refresh_token"] = tokens["refresh_token"]

        expires_in = tokens.get("expires_in")
        if expires_in:
            auth_config["token_expires_at"] = int(time.time()) + int(expires_in)

        config.auth_config = auth_config
        flag_modified(config, "auth_config")

        # Delete Redis state
        await redis_client.delete(state_key)

        await self.db.flush()
        await self.db.refresh(config)
        return self._to_dict(config)

    async def refresh_oauth_token(self, server_id: str, user_id: str) -> Optional[dict]:
        """Refresh an OAuth access token using the refresh token.

        Returns updated server config dict or None if refresh fails.
        """
        config = await self._get_config(server_id, user_id)
        if config is None:
            return None

        auth_config = config.auth_config or {}
        refresh_token = auth_config.get("refresh_token")
        token_url = (
            auth_config.get("token_endpoint")
            or auth_config.get("token_url")
        )
        client_id = auth_config.get("client_id")
        client_secret = auth_config.get("client_secret")
        token_auth_method = auth_config.get("token_endpoint_auth_method")

        if not refresh_token or not token_url or not client_id:
            logger.warning(f"Cannot refresh OAuth token for server {server_id}: missing config")
            return None

        token_data = {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        }

        request_headers = {"Accept": "application/json"}
        auth = None
        if token_auth_method == "client_secret_basic" and client_secret:
            auth = httpx.BasicAuth(client_id, client_secret)
        else:
            token_data["client_id"] = client_id
            if client_secret:
                token_data["client_secret"] = client_secret

        try:
            async with httpx.AsyncClient() as http_client:
                response = await http_client.post(
                    token_url,
                    data=token_data,
                    headers=request_headers,
                    auth=auth,
                )
                if response.status_code != 200:
                    logger.error(f"OAuth token refresh failed: {response.status_code} {response.text}")
                    return None

                tokens = response.json()

            auth_config["access_token"] = tokens.get("access_token", "")
            if tokens.get("refresh_token"):
                auth_config["refresh_token"] = tokens["refresh_token"]

            expires_in = tokens.get("expires_in")
            if expires_in:
                auth_config["token_expires_at"] = int(time.time()) + int(expires_in)

            config.auth_config = auth_config
            flag_modified(config, "auth_config")

            await self.db.flush()
            await self.db.refresh(config)
            return self._to_dict(config)

        except Exception as e:
            logger.error(f"OAuth token refresh failed for server {server_id}: {e}")
            return None

    # ------------------------------------------------------------------
    # Serialization
    # ------------------------------------------------------------------

    @staticmethod
    def _to_dict(config: MCPServerConfig) -> dict:
        """Convert an MCPServerConfig ORM object to a plain dict."""

        def _dt(val) -> str | None:
            if val is None:
                return None
            if isinstance(val, str):
                return val
            return val.isoformat()

        auth_config = config.auth_config or {}
        auth_type_val = config.auth_type.value if config.auth_type else "none"
        is_oauth = auth_type_val == "oauth"

        return {
            "id": config.id,
            "user_id": config.user_id,
            "name": config.name,
            "description": config.description,
            "endpoint": config.gateway_endpoint,
            "auth_type": auth_type_val,
            "has_api_key": bool(auth_config.get("api_key")),
            "auth_header": auth_config.get("auth_header"),
            "has_oauth": is_oauth,
            "oauth_connected": is_oauth and bool(auth_config.get("access_token")),
            "status": config.status.value if config.status else None,
            "last_connected_at": _dt(config.last_connected_at),
            "created_at": _dt(config.created_at),
            "updated_at": _dt(config.updated_at),
        }
