-- Zmead Personal Assistant - Knowledge Portal Migration
-- Migration 003: Extend knowledge_items table for portal support

-- Add portal fields
ALTER TABLE knowledge_items
    ADD COLUMN portal_published BOOLEAN DEFAULT FALSE AFTER published_at,
    ADD COLUMN portal_category VARCHAR(100) NULL AFTER portal_published,
    ADD COLUMN portal_featured BOOLEAN DEFAULT FALSE AFTER portal_category,
    ADD COLUMN author_name VARCHAR(255) NULL AFTER portal_featured;

-- Remove deprecated space and team_id columns
ALTER TABLE knowledge_items
    DROP INDEX idx_space,
    DROP COLUMN space,
    DROP COLUMN team_id;

-- Add portal indexes
CREATE INDEX idx_portal_published ON knowledge_items (portal_published);
CREATE INDEX idx_portal_category ON knowledge_items (portal_category);
