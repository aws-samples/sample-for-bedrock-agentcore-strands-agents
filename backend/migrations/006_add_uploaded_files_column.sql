-- Add uploaded_files column to messages table
-- This stores full file info (id, filename, content_type, size, url) for user-uploaded files

ALTER TABLE messages ADD COLUMN uploaded_files JSON NULL AFTER files;
