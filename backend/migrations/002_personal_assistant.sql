-- Zmead Personal Assistant (SA) Database Schema
-- Migration 002: Knowledge Base, Task Management, MCP, Skills

-- 知识库条目表
CREATE TABLE IF NOT EXISTS knowledge_items (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(255) NOT NULL,
    title VARCHAR(500) NOT NULL,
    content_type ENUM('markdown', 'html', 'pdf', 'docx', 'pptx', 'image', 'code') NOT NULL,
    s3_key VARCHAR(1000) NOT NULL,
    tags JSON NULL,                           -- ["EC2", "客户A", "迁移方案"]
    source_type ENUM('manual', 'conversation', 'url_import', 'file_upload') DEFAULT 'manual',
    source_url VARCHAR(2000) NULL,            -- URL 导入来源
    conversation_id VARCHAR(36) NULL,         -- 关联对话（溯源）
    deliverable_id VARCHAR(36) NULL,          -- 关联交付物（溯源）
    publish_status ENUM('draft', 'reviewing', 'published', 'rejected') DEFAULT 'draft',
    publish_url VARCHAR(1000) NULL,           -- CloudFront 公网 URL
    published_at TIMESTAMP NULL,
    space ENUM('personal', 'team') DEFAULT 'personal',
    team_id VARCHAR(36) NULL,                 -- Phase 2: 团队空间
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_user_id (user_id),
    INDEX idx_tags ((CAST(tags->'$[*]' AS CHAR(255) ARRAY))),
    INDEX idx_publish_status (publish_status),
    INDEX idx_space (space),
    INDEX idx_created_at (created_at),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE SET NULL
);

-- SA 任务表
CREATE TABLE IF NOT EXISTS sa_tasks (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(255) NOT NULL,
    description TEXT NOT NULL,
    client VARCHAR(255) NULL,                 -- 关联客户名称
    priority ENUM('low', 'medium', 'high', 'urgent') DEFAULT 'medium',
    status ENUM('pending', 'in_progress', 'completed', 'cancelled') DEFAULT 'pending',
    due_date TIMESTAMP NULL,
    completed_at TIMESTAMP NULL,
    conversation_id VARCHAR(36) NULL,         -- 创建该任务的对话
    notes TEXT NULL,                          -- 备注
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_user_id (user_id),
    INDEX idx_status (status),
    INDEX idx_due_date (due_date),
    INDEX idx_client (client),
    INDEX idx_priority (priority),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE SET NULL
);

-- MCP Server 配置表（Phase 2，但表结构 Phase 1 预建）
CREATE TABLE IF NOT EXISTS mcp_server_configs (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(255) NOT NULL,
    name VARCHAR(255) NOT NULL,
    description TEXT NULL,
    target_type ENUM('lambda', 'openapi', 'smithy', 'mcp_server') NOT NULL,
    gateway_target_id VARCHAR(255) NULL,      -- AgentCore Gateway Target ID
    gateway_endpoint VARCHAR(1000) NULL,      -- Gateway 连接端点
    connection_config JSON NOT NULL,          -- 连接参数（地址、传输类型等）
    auth_type ENUM('cognito', 'api_key', 'iam_sigv4') DEFAULT 'cognito',
    auth_config JSON NULL,                    -- 认证配置（加密存储）
    status ENUM('active', 'inactive', 'error') DEFAULT 'active',
    last_connected_at TIMESTAMP NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_user_id (user_id),
    INDEX idx_status (status),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- Skill 配置表（Phase 2，但表结构 Phase 1 预建）
CREATE TABLE IF NOT EXISTS skill_configs (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(255) NOT NULL,
    skill_name VARCHAR(255) NOT NULL,
    source ENUM('preset', 'custom', 'shared') DEFAULT 'preset',
    source_path VARCHAR(1000) NULL,           -- 自定义 Skill 来源路径
    is_enabled BOOLEAN DEFAULT TRUE,
    installed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_user_id (user_id),
    INDEX idx_skill_name (skill_name),
    UNIQUE KEY uk_user_skill (user_id, skill_name),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
