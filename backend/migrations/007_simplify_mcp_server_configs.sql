-- Migration 007: Simplify MCP server configs to Streamable HTTP only
-- Adds 'none' to auth_type enum, 'disabled' to status enum, updates existing rows

-- Update target_type: convert all to 'mcp_server'
UPDATE mcp_server_configs SET target_type = 'mcp_server' WHERE target_type != 'mcp_server';

-- Alter auth_type enum to include 'none' and remove unused values
ALTER TABLE mcp_server_configs
  MODIFY COLUMN auth_type ENUM('none', 'api_key', 'cognito', 'iam_sigv4') DEFAULT 'none';

-- Alter status enum to include 'disabled'
ALTER TABLE mcp_server_configs
  MODIFY COLUMN status ENUM('active', 'inactive', 'disabled', 'error') DEFAULT 'active';

-- Migrate existing cognito/iam_sigv4 rows without actual credentials to 'none'
UPDATE mcp_server_configs
  SET auth_type = 'none'
  WHERE auth_type IN ('cognito', 'iam_sigv4')
    AND (auth_config IS NULL OR JSON_LENGTH(auth_config) = 0);

-- Copy endpoint from connection_config to gateway_endpoint if missing
UPDATE mcp_server_configs
  SET gateway_endpoint = JSON_UNQUOTE(JSON_EXTRACT(connection_config, '$.endpoint'))
  WHERE gateway_endpoint IS NULL
    AND connection_config IS NOT NULL
    AND JSON_EXTRACT(connection_config, '$.endpoint') IS NOT NULL;
