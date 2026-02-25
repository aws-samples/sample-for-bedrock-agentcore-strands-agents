-- Projects Table Migration
-- Adds projects table for organizing conversations and tasks

-- Create projects table
CREATE TABLE IF NOT EXISTS projects (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(255) NOT NULL,
    name VARCHAR(500) NOT NULL,
    description TEXT NULL,
    status ENUM('active', 'completed', 'archived') DEFAULT 'active' NOT NULL,
    progress INT DEFAULT 0 NOT NULL CHECK (progress >= 0 AND progress <= 100),
    tags JSON NULL,
    metadata JSON NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_user_id (user_id),
    INDEX idx_status (status),
    INDEX idx_created_at (created_at),
    INDEX idx_updated_at (updated_at),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- Add project_id to conversations table
ALTER TABLE conversations
ADD COLUMN project_id VARCHAR(36) NULL AFTER user_id,
ADD INDEX idx_project_id (project_id),
ADD FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE SET NULL;
