#!/usr/bin/env python3
"""Run pending database migrations against production RDS."""
import json
import os
import pymysql
import boto3

# Get DB credentials from Secrets Manager
sm = boto3.client('secretsmanager', region_name='us-west-2')
secret_arn = os.environ.get('DB_SECRET_ARN', '')
secret = json.loads(sm.get_secret_value(SecretId=secret_arn)['SecretString'])

conn = pymysql.connect(
    host=os.environ['DB_HOST'],
    user=secret['username'],
    password=secret['password'],
    database=os.environ['DB_NAME'],
    charset='utf8mb4'
)
cursor = conn.cursor()

# Check current columns on knowledge_items
cursor.execute('DESCRIBE knowledge_items')
cols = [row[0] for row in cursor.fetchall()]
print(f'Current columns: {cols}')

# Migration 003: Add portal fields
if 'portal_published' not in cols:
    print('Running migration 003...')
    stmts = [
        "ALTER TABLE knowledge_items ADD COLUMN portal_published BOOLEAN DEFAULT FALSE AFTER published_at",
        "ALTER TABLE knowledge_items ADD COLUMN portal_category VARCHAR(100) NULL AFTER portal_published",
        "ALTER TABLE knowledge_items ADD COLUMN portal_featured BOOLEAN DEFAULT FALSE AFTER portal_category",
        "ALTER TABLE knowledge_items ADD COLUMN author_name VARCHAR(255) NULL AFTER portal_featured",
    ]
    for s in stmts:
        try:
            cursor.execute(s)
            print(f'  OK: {s[:60]}...')
        except Exception as e:
            print(f'  SKIP: {e}')

    # Drop deprecated columns
    for s in [
        "ALTER TABLE knowledge_items DROP INDEX idx_space",
        "ALTER TABLE knowledge_items DROP COLUMN space",
        "ALTER TABLE knowledge_items DROP COLUMN team_id",
    ]:
        try:
            cursor.execute(s)
            print(f'  OK: {s}')
        except Exception as e:
            print(f'  SKIP: {e}')

    # Add indexes
    for s in [
        "CREATE INDEX idx_portal_published ON knowledge_items (portal_published)",
        "CREATE INDEX idx_portal_category ON knowledge_items (portal_category)",
    ]:
        try:
            cursor.execute(s)
            print(f'  OK: {s}')
        except Exception as e:
            print(f'  SKIP: {e}')

    conn.commit()
    print('Migration 003 complete!')
else:
    print('Migration 003 already applied.')

# Check mcp_server_configs
cursor.execute("SHOW TABLES LIKE 'mcp_server_configs'")
if cursor.fetchone():
    print('Running migration 007/008...')
    for s in [
        "UPDATE mcp_server_configs SET target_type = 'mcp_server' WHERE target_type != 'mcp_server'",
        "ALTER TABLE mcp_server_configs MODIFY COLUMN auth_type ENUM('none','api_key','oauth') DEFAULT 'none'",
        "ALTER TABLE mcp_server_configs MODIFY COLUMN status ENUM('active','inactive','disabled','error') DEFAULT 'active'",
    ]:
        try:
            cursor.execute(s)
            print(f'  OK: {s[:60]}...')
        except Exception as e:
            print(f'  SKIP: {e}')
    conn.commit()
    print('Migration 007/008 complete!')
else:
    print('mcp_server_configs not found (create_all will handle it).')

conn.close()
print('All migrations done!')
