-- Add 'oauth' to auth_type enum for MCP server configs
ALTER TABLE mcp_server_configs MODIFY COLUMN auth_type ENUM('none','api_key','oauth') DEFAULT 'none';
