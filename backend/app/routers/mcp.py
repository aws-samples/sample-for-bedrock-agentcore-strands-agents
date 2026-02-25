"""MCP Server management API router.

Provides endpoints for managing MCP server configurations:
- List, add, and remove MCP servers (Streamable HTTP only)
- Reconnect to a server
- List available tools from connected servers
- OAuth 2.1 authorization flow
"""

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.database import get_db
from app.core.redis import get_redis
from app.schemas.mcp import (
    AddMCPServerRequest,
    UpdateMCPServerRequest,
    MCPServerResponse,
    OAuthAuthorizeResponse,
    OAuthCallbackRequest,
    OAuthDiscoveryResponse,
    UpdateMCPServerOAuthRequest,
)
from app.services.mcp_service import MCPService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/mcp", tags=["mcp"])


async def get_mcp_service(db: AsyncSession = Depends(get_db)) -> MCPService:
    return MCPService(db)


def _dict_to_response(data: dict) -> MCPServerResponse:
    """Convert service dict to response schema."""
    return MCPServerResponse(
        id=data["id"],
        user_id=data["user_id"],
        name=data["name"],
        description=data.get("description"),
        endpoint=data.get("endpoint"),
        auth_type=data.get("auth_type", "none"),
        has_api_key=data.get("has_api_key", False),
        auth_header=data.get("auth_header"),
        has_oauth=data.get("has_oauth", False),
        oauth_connected=data.get("oauth_connected", False),
        status=data.get("status", "inactive"),
        last_connected_at=data.get("last_connected_at"),
        created_at=data.get("created_at"),
        updated_at=data.get("updated_at"),
    )


@router.get("/servers", response_model=list[MCPServerResponse])
async def list_servers(
    user: AuthenticatedUser = Depends(get_current_user),
    service: MCPService = Depends(get_mcp_service),
):
    """List all MCP server configurations for the current user."""
    servers = await service.list_servers(user.user_id)
    return [_dict_to_response(s) for s in servers]


@router.post("/servers", response_model=MCPServerResponse, status_code=201)
async def add_server(
    req: AddMCPServerRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    service: MCPService = Depends(get_mcp_service),
):
    """Add a new MCP server configuration (Streamable HTTP)."""
    try:
        result = await service.add_server(
            user_id=user.user_id,
            name=req.name,
            endpoint=req.endpoint,
            description=req.description,
            auth_type_str=req.auth_type,
            api_key=req.api_key,
            auth_header=req.auth_header,
            client_id=req.client_id,
            client_secret=req.client_secret,
            authorization_url=req.authorization_url,
            token_url=req.token_url,
            scopes=req.scopes,
        )
        return _dict_to_response(result)
    except Exception as e:
        logger.warning(f"Failed to add MCP server: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to add MCP server: {str(e)}")


@router.delete("/servers/{server_id}")
async def remove_server(
    server_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: MCPService = Depends(get_mcp_service),
):
    """Remove an MCP server configuration."""
    deleted = await service.remove_server(user.user_id, server_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="MCP server not found")
    return {"success": True}


@router.patch("/servers/{server_id}", response_model=MCPServerResponse)
async def update_server(
    server_id: str,
    req: UpdateMCPServerRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    service: MCPService = Depends(get_mcp_service),
):
    """Update an existing MCP server configuration."""
    result = await service.update_server(
        server_id=server_id,
        user_id=user.user_id,
        name=req.name,
        endpoint=req.endpoint,
        description=req.description,
        api_key=req.api_key,
        auth_header=req.auth_header,
        clear_api_key=req.clear_api_key,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="MCP server not found")
    return _dict_to_response(result)


@router.post("/servers/{server_id}/enable", response_model=MCPServerResponse)
async def enable_server(
    server_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: MCPService = Depends(get_mcp_service),
):
    """Enable a disabled MCP server."""
    result = await service.enable_server(server_id, user.user_id)
    if result is None:
        raise HTTPException(status_code=404, detail="MCP server not found")
    return _dict_to_response(result)


@router.post("/servers/{server_id}/disable", response_model=MCPServerResponse)
async def disable_server(
    server_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: MCPService = Depends(get_mcp_service),
):
    """Disable an MCP server — agent will skip it."""
    result = await service.disable_server(server_id, user.user_id)
    if result is None:
        raise HTTPException(status_code=404, detail="MCP server not found")
    return _dict_to_response(result)


@router.post("/servers/{server_id}/retry", response_model=MCPServerResponse)
async def retry_server(
    server_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: MCPService = Depends(get_mcp_service),
):
    """Retry an errored MCP server — sets status back to active."""
    result = await service.retry_server(server_id, user.user_id)
    if result is None:
        raise HTTPException(status_code=404, detail="MCP server not found")
    return _dict_to_response(result)


# ------------------------------------------------------------------
# OAuth 2.1 Endpoints
# ------------------------------------------------------------------

@router.post(
    "/servers/{server_id}/oauth/discover",
    response_model=OAuthDiscoveryResponse,
)
async def oauth_discover(
    server_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: MCPService = Depends(get_mcp_service),
):
    """Discover OAuth metadata from an MCP server.

    Probes the server endpoint, discovers authorization/token URLs,
    and attempts Dynamic Client Registration. Returns whether DCR
    succeeded so the frontend knows if client credentials are needed.
    """
    from app.core.config import get_settings
    settings = get_settings()

    frontend_origin = settings.cors_origins_list[0] if settings.cors_origins_list else "http://localhost:5173"
    redirect_uri = f"{frontend_origin}/mcp/oauth/callback"

    try:
        result = await service.discover_and_store_oauth(
            server_id=server_id,
            user_id=user.user_id,
            redirect_uri=redirect_uri,
        )
        return OAuthDiscoveryResponse(
            authorization_endpoint=result.get("authorization_endpoint"),
            token_endpoint=result.get("token_endpoint"),
            scopes=result.get("scopes"),
            dcr_supported=result.get("dcr_supported", False),
            client_id=result.get("client_id"),
            needs_client_credentials=result.get("needs_client_credentials", False),
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"OAuth discovery failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Discovery failed: {str(e)}")


@router.patch(
    "/servers/{server_id}/oauth/credentials",
    response_model=MCPServerResponse,
)
async def update_oauth_credentials(
    server_id: str,
    req: UpdateMCPServerOAuthRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    service: MCPService = Depends(get_mcp_service),
):
    """Update OAuth client_id and client_secret for a server after discovery."""
    try:
        result = await service.update_oauth_credentials(
            server_id=server_id,
            user_id=user.user_id,
            client_id=req.client_id,
            client_secret=req.client_secret,
            scopes=req.scopes,
            authorization_url=req.authorization_url,
        )
        return _dict_to_response(result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post(
    "/servers/{server_id}/oauth/authorize",
    response_model=OAuthAuthorizeResponse,
)
async def oauth_authorize(
    server_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: MCPService = Depends(get_mcp_service),
):
    """Initiate OAuth 2.1 authorization for an MCP server.

    Returns the provider's authorization URL for the frontend to open in a popup.
    """
    from app.core.config import get_settings
    settings = get_settings()

    # Build redirect URI from frontend origin
    frontend_origin = settings.cors_origins_list[0] if settings.cors_origins_list else "http://localhost:5173"
    redirect_uri = f"{frontend_origin}/mcp/oauth/callback"

    redis_client = await get_redis()
    try:
        result = await service.initiate_oauth(
            server_id=server_id,
            user_id=user.user_id,
            redirect_uri=redirect_uri,
            redis_client=redis_client,
        )
        return OAuthAuthorizeResponse(
            authorization_url=result["authorization_url"],
            state=result["state"],
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/servers/oauth/callback", response_model=MCPServerResponse)
async def oauth_callback(
    req: OAuthCallbackRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    service: MCPService = Depends(get_mcp_service),
):
    """Complete OAuth 2.1 authorization by exchanging code for tokens.

    Called by the frontend callback page after the provider redirects back.
    """
    redis_client = await get_redis()
    try:
        result = await service.complete_oauth(
            code=req.code,
            state=req.state,
            redis_client=redis_client,
        )
        return _dict_to_response(result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ------------------------------------------------------------------
# Tool Discovery
# ------------------------------------------------------------------

@router.get("/servers/{server_id}/tools")
async def list_server_tools(
    server_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: MCPService = Depends(get_mcp_service),
):
    """List available tools from a connected MCP server."""
    from sqlalchemy import select
    from app.models.mcp_server_config import MCPServerConfig, MCPServerStatus, MCPAuthType

    result = await service.db.execute(
        select(MCPServerConfig).where(
            MCPServerConfig.id == server_id,
            MCPServerConfig.user_id == user.user_id,
        )
    )
    config = result.scalar_one_or_none()
    if config is None:
        raise HTTPException(status_code=404, detail="MCP server not found")

    endpoint = config.gateway_endpoint
    if config.status != MCPServerStatus.ACTIVE or not endpoint:
        return {
            "server_id": server_id,
            "server_name": config.name,
            "tools": [],
            "message": "Server is not active or endpoint is not configured",
        }

    # Attempt to discover tools via MCPClient
    tools_list: list[dict] = []
    try:
        from strands.tools.mcp import MCPClient
        from mcp.client.streamable_http import streamablehttp_client

        # Build auth headers
        headers = {}
        auth_config = config.auth_config or {}

        if config.auth_type == MCPAuthType.OAUTH:
            access_token = auth_config.get("access_token")
            if access_token:
                headers["Authorization"] = f"Bearer {access_token}"
        else:
            api_key = auth_config.get("api_key")
            if api_key:
                header_name = auth_config.get("auth_header", "Authorization")
                if header_name.lower() == "authorization":
                    headers["Authorization"] = f"Bearer {api_key}"
                else:
                    headers[header_name] = api_key

        if headers:
            client = MCPClient(
                lambda ep=endpoint, h=headers: streamablehttp_client(url=ep, headers=h)
            )
        else:
            client = MCPClient(
                lambda ep=endpoint: streamablehttp_client(url=ep)
            )

        with client:
            raw_tools = client.list_tools_sync()
            for t in raw_tools:
                tools_list.append({
                    "name": getattr(t, "name", str(t)),
                    "description": getattr(t, "description", ""),
                })
    except ImportError:
        logger.warning("strands.tools.mcp not available; returning empty tool list")
    except Exception as e:
        logger.warning(f"Failed to discover tools for server {server_id}: {e}")
        return {
            "server_id": server_id,
            "server_name": config.name,
            "tools": [],
            "message": f"Failed to discover tools: {str(e)}",
        }

    return {
        "server_id": server_id,
        "server_name": config.name,
        "tools": tools_list,
    }
