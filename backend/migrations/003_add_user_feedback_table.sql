-- User Feedback Table Migration
-- Stores explicit user feedback for learning and improvement

CREATE TABLE IF NOT EXISTS user_feedback (
    id VARCHAR(36) PRIMARY KEY,                                    -- UUID
    user_id VARCHAR(255) NOT NULL,                                -- User identifier
    conversation_id VARCHAR(36) NOT NULL,                         -- Related conversation
    task_id VARCHAR(36) NULL,                                     -- Related task (if applicable)
    feedback_type ENUM('explicit', 'implicit', 'behavioral') DEFAULT 'explicit' NOT NULL,
    rating INT NOT NULL CHECK (rating >= 1 AND rating <= 5),     -- 1-5 star rating
    feedback_text TEXT NULL,                                      -- Optional text feedback
    context JSON NULL,                                            -- Task/conversation context
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_user_id (user_id),
    INDEX idx_conversation_id (conversation_id),
    INDEX idx_task_id (task_id),
    INDEX idx_rating (rating),
    INDEX idx_created_at (created_at),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE,
    FOREIGN KEY (task_id) REFERENCES task_plans(id) ON DELETE SET NULL
);
