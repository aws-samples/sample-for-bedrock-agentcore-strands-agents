-- Migration: Add execution_data column to messages table
-- This stores execution steps, tool calls, and other metadata for assistant messages

ALTER TABLE messages ADD COLUMN execution_data JSON DEFAULT NULL;
