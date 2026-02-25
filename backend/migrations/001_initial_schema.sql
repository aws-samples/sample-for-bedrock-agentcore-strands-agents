-- Zmead Database Schema
-- Initial migration

-- Users table
CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(255) PRIMARY KEY,          -- Google user ID
    email VARCHAR(255) NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    picture VARCHAR(500),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_login TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_email (email)
);

-- Conversations table
CREATE TABLE IF NOT EXISTS conversations (
    id VARCHAR(36) PRIMARY KEY,           -- UUID
    user_id VARCHAR(255) NOT NULL,
    title VARCHAR(500) NOT NULL,
    status ENUM('active', 'completed', 'error') DEFAULT 'active',
    task_status ENUM('running', 'stopped', 'completed', 'error') NULL,
    task_id VARCHAR(36) NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_user_id (user_id),
    INDEX idx_created_at (created_at),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- Messages table
CREATE TABLE IF NOT EXISTS messages (
    id VARCHAR(36) PRIMARY KEY,           -- UUID
    conversation_id VARCHAR(36) NOT NULL,
    role ENUM('user', 'assistant') NOT NULL,
    content TEXT NOT NULL,                -- Message content (text or JSON)
    files JSON NULL,                      -- File IDs attached to message
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_conversation_id (conversation_id),
    INDEX idx_created_at (created_at),
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

-- Deliverables table
CREATE TABLE IF NOT EXISTS deliverables (
    id VARCHAR(36) PRIMARY KEY,           -- UUID
    user_id VARCHAR(255) NOT NULL,
    conversation_id VARCHAR(36) NOT NULL,
    name VARCHAR(500) NOT NULL,
    type ENUM('image', 'video', 'document', 'webpage') NOT NULL,
    s3_key VARCHAR(1000) NOT NULL,        -- S3 object key
    size BIGINT NOT NULL,                 -- File size in bytes
    content_type VARCHAR(255) NOT NULL,   -- MIME type
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_user_id (user_id),
    INDEX idx_conversation_id (conversation_id),
    INDEX idx_created_at (created_at),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);
