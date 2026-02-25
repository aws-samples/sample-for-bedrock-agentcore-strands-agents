"""MCPServerConfig model for MCP server management."""

from uuid import uuid4

from sqlalchemy import Column, String, DateTime, Enum, ForeignKey, Text, JSON, func
from sqlalchemy.orm import relationship
import enum

from app.core.database import Base


class MCPTargetType(str, enum.Enum):
    """MCP server target type — only Streamable HTTP is supported."""
    MCP_SERVER = "mcp_server"


class MCPAuthType(str, enum.Enum):
    """Authentication type for MCP server."""
    NONE = "none"
    API_KEY = "api_key"
    OAUTH = "oauth"


class MCPServerStatus(str, enum.Enum):
    """MCP server connection status."""
    ACTIVE = "active"
    INACTIVE = "inactive"
    DISABLED = "disabled"
    ERROR = "error"


class MCPServerConfig(Base):
    """MCP server configuration — Streamable HTTP only."""
    __tablename__ = "mcp_server_configs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id = Column(
        String(255),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    target_type = Column(
        Enum(MCPTargetType, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        default=MCPTargetType.MCP_SERVER,
    )
    gateway_target_id = Column(String(255), nullable=True)
    gateway_endpoint = Column(String(1000), nullable=True)
    connection_config = Column(JSON, nullable=False)
    auth_type = Column(
        Enum(MCPAuthType, values_callable=lambda x: [e.value for e in x]),
        default=MCPAuthType.NONE,
    )
    auth_config = Column(JSON, nullable=True)
    status = Column(
        Enum(MCPServerStatus, values_callable=lambda x: [e.value for e in x]),
        default=MCPServerStatus.ACTIVE,
        index=True,
    )
    last_connected_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    # Relationships
    user = relationship("User", backref="mcp_server_configs")

    def __repr__(self):
        return f"<MCPServerConfig(id={self.id}, name={self.name}, status={self.status})>"
