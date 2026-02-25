"""Pydantic schemas for MCP server configuration management."""

from pydantic import BaseModel
from typing import Literal, Optional
from datetime import datetime


class AddMCPServerRequest(BaseModel):
    """Request schema for adding a new MCP server (Streamable HTTP only)."""
    name: str
    endpoint: str
    description: Optional[str] = None
    auth_type: Literal["none", "api_key", "oauth"] = "none"
    # API Key fields
    api_key: Optional[str] = None
    auth_header: Optional[str] = None  # Custom header name, defaults to "Authorization"
    # OAuth fields
    client_id: Optional[str] = None
    client_secret: Optional[str] = None
    authorization_url: Optional[str] = None
    token_url: Optional[str] = None
    scopes: Optional[str] = None


class UpdateMCPServerRequest(BaseModel):
    """Request schema for updating an existing MCP server."""
    name: Optional[str] = None
    endpoint: Optional[str] = None
    description: Optional[str] = None
    api_key: Optional[str] = None
    auth_header: Optional[str] = None
    clear_api_key: bool = False
    # OAuth fields
    auth_type: Optional[Literal["none", "api_key", "oauth"]] = None
    client_id: Optional[str] = None
    client_secret: Optional[str] = None
    authorization_url: Optional[str] = None
    token_url: Optional[str] = None
    scopes: Optional[str] = None
    clear_oauth: bool = False


class MCPServerResponse(BaseModel):
    """Response schema for an MCP server configuration."""
    id: str
    user_id: str
    name: str
    description: Optional[str] = None
    endpoint: Optional[str] = None
    auth_type: str = "none"
    has_api_key: bool = False
    auth_header: Optional[str] = None
    has_oauth: bool = False
    oauth_connected: bool = False
    status: str
    last_connected_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class OAuthAuthorizeResponse(BaseModel):
    """Response from initiating OAuth flow."""
    authorization_url: str
    state: str


class OAuthCallbackRequest(BaseModel):
    """Request schema for OAuth callback."""
    code: str
    state: str


class OAuthDiscoveryResponse(BaseModel):
    """Response from OAuth metadata discovery."""
    authorization_endpoint: Optional[str] = None
    token_endpoint: Optional[str] = None
    scopes: Optional[str] = None
    dcr_supported: bool = False
    client_id: Optional[str] = None
    needs_client_credentials: bool = False


class UpdateMCPServerOAuthRequest(BaseModel):
    """Request to update OAuth client credentials after discovery."""
    client_id: str
    client_secret: Optional[str] = None
    scopes: Optional[str] = None
    authorization_url: Optional[str] = None
