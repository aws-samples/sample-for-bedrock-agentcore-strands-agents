-- Add role and status columns to users table
-- Migration 002

-- Add role column
ALTER TABLE users ADD COLUMN role ENUM('user', 'admin', 'super_admin') NOT NULL DEFAULT 'user';

-- Add status column
ALTER TABLE users ADD COLUMN status ENUM('pending', 'approved', 'rejected') NOT NULL DEFAULT 'pending';

-- Set super admin for specific email
UPDATE users SET role = 'super_admin', status = 'approved' WHERE email = 'qq258513813@163.com';

-- Create index for status (for filtering pending users)
CREATE INDEX idx_users_status ON users(status);
CREATE INDEX idx_users_role ON users(role);
