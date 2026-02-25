// User types
export type UserRole = 'user' | 'admin' | 'super_admin';
export type UserStatus = 'pending' | 'approved' | 'rejected';

export interface User {
  id: string;
  email: string;
  name: string;
  picture: string;
  role: UserRole;
  status: UserStatus;
}

export interface UserListItem {
  id: string;
  email: string;
  name: string;
  picture: string | null;
  role: UserRole;
  status: UserStatus;
  created_at: string;
  last_login: string | null;
}

// Authentication types
export interface AuthResponse {
  access_token: string;
  user: User;
}

// Conversation types
export interface Conversation {
  id: string;
  user_id: string;
  title: string;
  created_at: string;
  updated_at: string;
  status: 'active' | 'completed' | 'error';
  task_status?: 'running' | 'stopped' | 'completed' | 'error';
}

export interface Message {
  id: string;
  conversation_id: string;
  role: 'user' | 'assistant';
  content: string;
  files?: string[];
  // Uploaded file info for display (used for user messages with attachments)
  uploadedFiles?: {
    id: string;
    filename: string;
    content_type: string;
    size: number;
    url: string;
  }[];
  // Execution data for assistant messages
  execution_data?: {
    events?: StreamEvent[];
    files?: DeliverableFile[];
    duration_ms?: number;
    browserSession?: {
      sessionId: string | null;
      dcvStreamUrl: string | null;
      liveViewUrl: string | null;
      viewerUrl: string | null;
      screenshot: string | null;
      mode: 'agentcore' | 'fallback';
      isActive: boolean;
      actions: Array<{
        action: string;
        url?: string;
        selector?: string;
        status: string;
        title?: string;
        timestamp: string;
      }>;
    };
  };
  created_at: string;
}

// Deliverable types
export interface Deliverable {
  id: string;
  conversation_id: string;
  name: string;
  type: 'image' | 'video' | 'document' | 'webpage';
  url: string;
  preview_url?: string;
  size: number;
  created_at: string;
}

// Template types
export interface Template {
  id: string;
  name: string;
  description: string;
  category: 'document' | 'data_analysis' | 'content' | 'webpage';
  initial_prompt: string;
}

// WebSocket event types
export interface StreamEvent {
  type: 'thinking' | 'step' | 'text' | 'tool_use' | 'tool_result' |
        'file' | 'error' | 'complete' | 'credential_request' |
        'browser_session_started' | 'browser_action' | 'browser_screenshot' |
        'browser_session_ended' | 'browser_fallback_mode' | 'browser_permission_error' |
        'browser_initialization_error' | 'agent_reasoning' | 'browser_event' |
        'reconnect' | 'task_finished';
  data: {
    step_name?: string;
    content?: string;
    tool_name?: string;
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    tool_input?: Record<string, any>;
    tool_output?: object;
    tool_use_id?: string;  // Tool use ID for tracking tool execution
    file?: DeliverableFile;
    error?: ErrorInfo | string;
    credential_type?: 'password' | 'verification_code';
    credential_prompt?: string;
    // Browser event fields
    session_id?: string;
    live_view_url?: string;
    viewer_url?: string;  // Local viewer server URL for iframe embedding
    dcv_stream_url?: string;  // DCV presigned URL for real-time streaming
    mode?: 'agentcore' | 'fallback';
    action?: 'navigate' | 'click' | 'fill' | 'screenshot';
    url?: string;
    selector?: string;
    value?: string;
    status?: 'started' | 'completed' | 'error' | 'running';
    title?: string;
    screenshot?: string;
    reason?: string;
    message?: string;
    documentation?: string;  // IAM permission documentation reference
    error_type?: string;  // Error type for browser initialization errors
    permission?: string;  // Missing IAM permission name
    fallback?: string;  // Fallback mode name
    duration_ms?: number;  // Execution duration in milliseconds
    accumulated_text?: string;  // Accumulated text for reconnection
    // Nested event for browser_event wrapper (AgentCore Runtime mode)
    type?: string;
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    data?: Record<string, any>;
  };
}

export interface DeliverableFile {
  id: string;
  name: string;
  type: 'image' | 'video' | 'document' | 'webpage';
  url: string;
  preview_url?: string;
  size: number;
}

export interface ErrorInfo {
  code?: string;
  type?: string;
  message: string;
  details?: string;
  fallback?: string;
  documentation?: string;
}

// Browser types
export interface BrowserAction {
  action: 'navigate' | 'click' | 'fill' | 'screenshot';
  url?: string;
  selector?: string;
  value?: string;
  status: 'started' | 'completed' | 'error' | 'running';
  error?: string;
  title?: string;
  timestamp: string;
}

export interface BrowserSessionInfo {
  sessionId: string;
  liveViewUrl: string | null;
  viewerUrl: string | null;  // Local viewer server URL for iframe embedding
  mode: 'agentcore' | 'fallback';
  currentUrl: string | null;
  currentTitle: string | null;
  isActive: boolean;
}

// File upload types
export interface FileUpload {
  file: File;
  preview_url?: string;
}


// Knowledge Base types
export interface KnowledgeItem {
  id: string;
  title: string;
  content_type: 'markdown' | 'html' | 'pdf' | 'docx' | 'pptx' | 'image' | 'code';
  tags: string[];
  source_type: 'manual' | 'conversation' | 'url_import' | 'file_upload';
  source_url?: string;
  conversation_id?: string;
  deliverable_id?: string;
  publish_status: 'draft' | 'reviewing' | 'published' | 'rejected';
  publish_url?: string;
  published_at?: string;
  portal_published: boolean;
  portal_category?: string;
  portal_featured: boolean;
  author_name?: string;
  created_at: string;
  updated_at: string;
}

// Portal types
export type PortalCategory = 'aws-services' | 'industry-solutions' | 'best-practices' | 'poc-cases';

export const PORTAL_CATEGORIES: { id: PortalCategory; label: string }[] = [
  { id: 'aws-services', label: 'AWS Services' },
  { id: 'industry-solutions', label: 'Industry Solutions' },
  { id: 'best-practices', label: 'Best Practices' },
  { id: 'poc-cases', label: 'PoC Cases' },
];

export interface PortalArticle {
  id: string;
  title: string;
  content_type: string;
  tags?: string[];
  portal_category?: string;
  portal_featured: boolean;
  author_name?: string;
  publish_url?: string;
  published_at?: string;
  created_at: string;
}

export interface PortalCategoryInfo {
  category_id: string;
  display_name: string;
  description: string;
  article_count: number;
}

// SA Task types
export interface SATask {
  id: string;
  description: string;
  client?: string;
  priority: 'low' | 'medium' | 'high' | 'urgent';
  status: 'pending' | 'in_progress' | 'completed' | 'cancelled';
  due_date?: string;
  completed_at?: string;
  conversation_id?: string;
  notes?: string;
  is_overdue: boolean;
  created_at: string;
}

// MCP Server types (Phase 2)
export interface MCPServerConfig {
  id: string;
  name: string;
  description?: string;
  endpoint?: string;
  auth_type: 'none' | 'api_key' | 'oauth';
  has_api_key: boolean;
  auth_header?: string;
  has_oauth: boolean;
  oauth_connected: boolean;
  status: 'active' | 'inactive' | 'disabled' | 'error';
  last_connected_at?: string;
}

// OAuth Discovery types
export interface OAuthDiscoveryResponse {
  authorization_endpoint?: string;
  token_endpoint?: string;
  scopes?: string;
  dcr_supported: boolean;
  client_id?: string;
  needs_client_credentials: boolean;
}

// Weekly summary types
export interface WeeklySummary {
  week_start: string;
  week_end: string;
  by_client: Record<string, SATask[]>;
  total_pending: number;
  total_completed: number;
}

// Agent Skill types
export interface AgentSkill {
  name: string;
  description: string;
  source: 'preset' | 'custom';
  has_references: boolean;
  has_templates: boolean;
  has_scripts: boolean;
  is_enabled: boolean;
}

