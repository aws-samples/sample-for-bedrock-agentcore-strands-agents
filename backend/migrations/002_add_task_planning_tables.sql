-- Task Planning Tables Migration
-- Adds task_plans and subtasks tables for intelligent task decomposition

-- Task Plans table
CREATE TABLE IF NOT EXISTS task_plans (
    id VARCHAR(36) PRIMARY KEY,                                    -- UUID
    conversation_id VARCHAR(36) NOT NULL,
    user_goal TEXT NOT NULL,                                       -- Original user request
    complexity ENUM('simple', 'moderate', 'complex', 'multi_phase') NOT NULL,
    status ENUM('pending', 'executing', 'completed', 'failed') DEFAULT 'pending' NOT NULL,
    success_criteria JSON NULL,                                    -- Success validation criteria
    fallback_strategies JSON NULL,                                 -- Fallback strategies on failure
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP NULL,
    INDEX idx_conversation_id (conversation_id),
    INDEX idx_complexity (complexity),
    INDEX idx_status (status),
    INDEX idx_created_at (created_at),
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

-- SubTasks table
CREATE TABLE IF NOT EXISTS subtasks (
    id VARCHAR(36) PRIMARY KEY,                                    -- UUID
    plan_id VARCHAR(36) NOT NULL,
    description TEXT NOT NULL,                                     -- Task description
    tool_name VARCHAR(100) NOT NULL,                              -- Tool to use
    inputs JSON NULL,                                             -- Tool input parameters
    dependencies JSON NULL,                                        -- List of prerequisite subtask IDs ["task_id_1", "task_id_2"]
    can_parallel VARCHAR(10) NULL,                                -- "true" or "false" for parallel execution
    verification_criteria JSON NULL,                              -- Quality verification criteria
    status ENUM('pending', 'running', 'completed', 'failed') DEFAULT 'pending' NOT NULL,
    result JSON NULL,                                             -- Execution result
    verification_score FLOAT NULL,                                -- Quality score (0-100)
    error_message TEXT NULL,                                      -- Error details if failed
    started_at TIMESTAMP NULL,
    completed_at TIMESTAMP NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_plan_id (plan_id),
    INDEX idx_tool_name (tool_name),
    INDEX idx_status (status),
    INDEX idx_created_at (created_at),
    FOREIGN KEY (plan_id) REFERENCES task_plans(id) ON DELETE CASCADE
);
