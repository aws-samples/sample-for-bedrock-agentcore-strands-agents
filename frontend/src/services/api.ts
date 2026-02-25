const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api';

// Cache for presigned URLs to avoid unnecessary API calls
// Cache is cleared on page refresh automatically
const presignedUrlCache = new Map<string, { url: string; expiresAt: number }>();

// Clear cache function for debugging
export function clearPresignedUrlCache() {
  presignedUrlCache.clear();
  console.log('Presigned URL cache cleared');
}

class ApiService {
  private baseUrl: string;
  private token: string | null = null;
  private authErrorHandler: (() => void) | null = null;

  constructor(baseUrl: string) {
    this.baseUrl = baseUrl;
  }

  setToken(token: string | null) {
    this.token = token;
  }

  setAuthErrorHandler(handler: () => void) {
    this.authErrorHandler = handler;
  }

  private async request<T>(
    endpoint: string,
    options: RequestInit = {}
  ): Promise<T> {
    const headers: HeadersInit = {
      'Content-Type': 'application/json',
      ...options.headers,
    };

    if (this.token) {
      (headers as Record<string, string>)['Authorization'] = `Bearer ${this.token}`;
    }

    const response = await fetch(`${this.baseUrl}${endpoint}`, {
      ...options,
      headers,
    });

    // Handle 401 Unauthorized - token expired or invalid
    if (response.status === 401) {
      if (this.authErrorHandler) {
        this.authErrorHandler();
      }
      throw new Error('Session expired. Please log in again.');
    }

    if (!response.ok) {
      const error = await response.json().catch(() => ({ message: 'Request failed' }));
      // FastAPI returns errors as { detail: string | object }
      const detail = error.detail || error.message || `HTTP error! status: ${response.status}`;
      if (typeof detail === 'object') {
        const err = new Error(detail.error || detail.message || JSON.stringify(detail));
        (err as any).detail = detail;
        throw err;
      }
      throw new Error(typeof detail === 'string' ? detail : `HTTP error! status: ${response.status}`);
    }

    if (response.status === 204) return undefined as T;
    return response.json();
  }

  async get<T>(endpoint: string): Promise<T> {
    return this.request<T>(endpoint, { method: 'GET' });
  }

  async post<T>(endpoint: string, data?: unknown): Promise<T> {
    return this.request<T>(endpoint, {
      method: 'POST',
      body: JSON.stringify(data ?? {}),
    });
  }

  async delete<T>(endpoint: string): Promise<T> {
    return this.request<T>(endpoint, { method: 'DELETE' });
  }

  async put<T>(endpoint: string, data?: unknown): Promise<T> {
    return this.request<T>(endpoint, {
      method: 'PUT',
      body: JSON.stringify(data ?? {}),
    });
  }

  async patch<T>(endpoint: string, data?: unknown): Promise<T> {
    return this.request<T>(endpoint, {
      method: 'PATCH',
      body: JSON.stringify(data ?? {}),
    });
  }

  async uploadFile(endpoint: string, file: File, conversationId?: string): Promise<unknown> {
    const formData = new FormData();
    formData.append('file', file);
    if (conversationId) {
      formData.append('conversation_id', conversationId);
    }

    const headers: HeadersInit = {};
    if (this.token) {
      headers['Authorization'] = `Bearer ${this.token}`;
    }

    const response = await fetch(`${this.baseUrl}${endpoint}`, {
      method: 'POST',
      headers,
      body: formData,
    });

    // Handle 401 Unauthorized - token expired or invalid
    if (response.status === 401) {
      if (this.authErrorHandler) {
        this.authErrorHandler();
      }
      throw new Error('Session expired. Please log in again.');
    }

    if (!response.ok) {
      const error = await response.json().catch(() => ({ message: 'Upload failed' }));
      throw new Error(error.message || `HTTP error! status: ${response.status}`);
    }

    return response.json();
  }

  /**
   * Upload a file directly to S3 using presigned URL.
   * This is more efficient than going through the backend.
   */
  async uploadFileDirect(
    file: File,
    conversationId: string
  ): Promise<{ id: string; filename: string; content_type: string; size: number; url: string }> {
    // Get presigned upload URL from backend
    const presignedData = await this.post<{
      url: string;
      fields: Record<string, string>;
      s3_key: string;
      file_url: string;
    }>('/library/presign-upload', {
      filename: file.name,
      content_type: file.type || 'application/octet-stream',
      conversation_id: conversationId,
    });

    // Upload directly to S3
    const formData = new FormData();
    // Add all presigned fields first
    Object.entries(presignedData.fields).forEach(([key, value]) => {
      formData.append(key, value);
    });
    // Add file last (required by S3)
    formData.append('file', file);

    const uploadResponse = await fetch(presignedData.url, {
      method: 'POST',
      body: formData,
    });

    if (!uploadResponse.ok) {
      throw new Error(`S3 upload failed: ${uploadResponse.status}`);
    }

    // Extract file ID from s3_key
    const fileId = presignedData.s3_key.split('/').pop()?.split('.')[0] || '';

    return {
      id: fileId,
      filename: file.name,
      content_type: file.type || 'application/octet-stream',
      size: file.size,
      url: presignedData.file_url,
    };
  }

  /**
   * Get a presigned URL for an S3 object.
   * Uses caching to avoid unnecessary API calls.
   * 
   * @param s3Key - The S3 key of the object
   * @param forDownload - Whether to add Content-Disposition header
   * @param expirationHours - URL validity in hours (default 1, max 12)
   */
  async getPresignedUrl(
    s3Key: string,
    forDownload: boolean = false,
    expirationHours: number = 1
  ): Promise<string> {
    const cacheKey = `${s3Key}:${forDownload}`;
    const cached = presignedUrlCache.get(cacheKey);
    
    // Return cached URL if still valid (with 5 minute buffer)
    if (cached && cached.expiresAt > Date.now() + 5 * 60 * 1000) {
      return cached.url;
    }

    const response = await this.post<{ url: string; expires_in_seconds: number }>(
      '/library/presign',
      {
        s3_key: s3Key,
        expiration_hours: expirationHours,
        for_download: forDownload,
      }
    );

    // Cache the URL
    presignedUrlCache.set(cacheKey, {
      url: response.url,
      expiresAt: Date.now() + response.expires_in_seconds * 1000,
    });

    return response.url;
  }

  /**
   * Extract S3 key from a full S3 URL.
   * Handles multiple URL formats:
   * - https://bucket.s3.region.amazonaws.com/key
   * - https://bucket.s3-region.amazonaws.com/key
   * - https://s3.region.amazonaws.com/bucket/key
   */
  extractS3Key(url: string): string | null {
    try {
      const urlObj = new URL(url);
      const hostname = urlObj.hostname;
      
      // Virtual-hosted style: bucket.s3.region.amazonaws.com/key or bucket.s3-region.amazonaws.com/key
      if (hostname.includes('.s3.') || hostname.includes('.s3-')) {
        // Get the pathname and decode it
        let pathname = urlObj.pathname;
        // Remove leading slash
        if (pathname.startsWith('/')) {
          pathname = pathname.slice(1);
        }
        // Decode the pathname to get the raw S3 key
        try {
          return decodeURIComponent(pathname);
        } catch {
          // If decoding fails, return as-is
          return pathname;
        }
      }
      
      // Path style: s3.region.amazonaws.com/bucket/key or s3.amazonaws.com/bucket/key
      if (hostname.startsWith('s3.') || hostname === 's3.amazonaws.com') {
        const parts = urlObj.pathname.split('/');
        // Decode the key parts
        try {
          return decodeURIComponent(parts.slice(2).join('/'));
        } catch {
          return parts.slice(2).join('/');
        }
      }
      
      return null;
    } catch {
      return null;
    }
  }

  /**
   * Convert an S3 URL to a presigned URL for access.
   * Returns the original URL if it's not an S3 URL or if presigning fails.
   */
  async resolveS3Url(url: string, forDownload: boolean = false): Promise<string> {
    const s3Key = this.extractS3Key(url);
    if (!s3Key) {
      return url; // Not an S3 URL, return as-is
    }

    try {
      const presignedUrl = await this.getPresignedUrl(s3Key, forDownload);
      return presignedUrl;
    } catch (error) {
      // Log more details for debugging
      const errorMessage = error instanceof Error ? error.message : 'Unknown error';
      console.warn(`Failed to get presigned URL for S3 key "${s3Key}":`, errorMessage);
      // Return original URL as fallback - it might work if bucket has public access
      return url;
    }
  }

  /**
   * Export markdown content as a PDF file.
   * Returns a Blob that can be downloaded.
   */
  async exportPdf(content: string, title?: string, filename?: string): Promise<Blob> {
    const headers: HeadersInit = {
      'Content-Type': 'application/json',
    };
    if (this.token) {
      headers['Authorization'] = `Bearer ${this.token}`;
    }

    const response = await fetch(`${this.baseUrl}/library/export-pdf`, {
      method: 'POST',
      headers,
      body: JSON.stringify({ content, title, filename }),
    });

    if (response.status === 401) {
      if (this.authErrorHandler) this.authErrorHandler();
      throw new Error('Session expired. Please log in again.');
    }

    if (!response.ok) {
      const error = await response.json().catch(() => ({ detail: 'PDF export failed' }));
      throw new Error(error.detail || 'PDF export failed');
    }

    return response.blob();
  }

  // --- Knowledge Base API ---

  async getKnowledgeItems(params?: { query?: string; tags?: string[]; limit?: number }) {
    const qs = new URLSearchParams();
    if (params?.query) qs.set('query', params.query);
    if (params?.tags?.length) params.tags.forEach(t => qs.append('tags', t));
    if (params?.limit) qs.set('limit', String(params.limit));
    const q = qs.toString();
    const data = await this.get<import('../types').KnowledgeItem[]>(`/knowledge${q ? `?${q}` : ''}`);
    // Backend returns a plain array; wrap it for consistency
    return { items: Array.isArray(data) ? data : (data as any).items || [] };
  }

  async getKnowledgeItem(id: string) {
    return this.get<import('../types').KnowledgeItem>(`/knowledge/${id}`);
  }

  async createKnowledgeItem(data: { title: string; content: string; content_type?: string; tags?: string[] }) {
    return this.post<import('../types').KnowledgeItem>('/knowledge', data);
  }

  async deleteKnowledgeItem(id: string) {
    return this.delete<void>(`/knowledge/${id}`);
  }

  async publishKnowledgeItem(id: string, data?: { category?: string; author_name?: string }) {
    return this.post<{ publish_url: string; review_warnings?: Array<{ type: string; matched: string; suggestion: string; location: string }> }>(`/knowledge/${id}/publish`, data || {});
  }

  async unpublishKnowledgeItem(id: string) {
    return this.post<void>(`/knowledge/${id}/unpublish`);
  }

  async importFromUrl(url: string) {
    return this.post<import('../types').KnowledgeItem>('/knowledge/import-url', { url });
  }

  // --- Tasks API ---

  async getTasks(params?: { status?: string; client?: string }) {
    const qs = new URLSearchParams();
    if (params?.status) qs.set('status', params.status);
    if (params?.client) qs.set('client', params.client);
    const q = qs.toString();
    return this.get<{ tasks: import('../types').SATask[] }>(`/tasks${q ? `?${q}` : ''}`);
  }

  async createTask(data: { description: string; client?: string; due_date?: string; priority?: string }) {
    return this.post<import('../types').SATask>('/tasks', data);
  }

  async updateTask(id: string, data: { description?: string; client?: string; due_date?: string; priority?: string; notes?: string }) {
    return this.put<import('../types').SATask>(`/tasks/${id}`, data);
  }

  async completeTask(id: string) {
    return this.post<import('../types').SATask>(`/tasks/${id}/complete`);
  }

  async uncompleteTask(id: string) {
    return this.post<import('../types').SATask>(`/tasks/${id}/uncomplete`);
  }

  async deleteTask(id: string) {
    return this.delete(`/tasks/${id}`);
  }

  async getWeeklySummary(weekOffset?: number) {
    const qs = weekOffset ? `?week_offset=${weekOffset}` : '';
    return this.get<import('../types').WeeklySummary>(`/tasks/weekly-summary${qs}`);
  }

  async getReminders() {
    return this.get<{ tasks: import('../types').SATask[] }>('/tasks/reminders');
  }

  // --- Portal API (public queries only — publish/unpublish via knowledge endpoints) ---

  async getPortalArticles(params?: { category?: string; q?: string; limit?: number }) {
    const qs = new URLSearchParams();
    if (params?.category) qs.set('category', params.category);
    if (params?.q) qs.set('q', params.q);
    if (params?.limit) qs.set('limit', String(params.limit));
    const q = qs.toString();
    return this.get<import('../types').PortalArticle[]>(`/portal/articles${q ? `?${q}` : ''}`);
  }

  async getPortalCategories() {
    return this.get<import('../types').PortalCategoryInfo[]>('/portal/categories');
  }

  // MCP Server management
  async getMCPServers() {
    return this.get<import('../types').MCPServerConfig[]>('/mcp/servers');
  }

  async addMCPServer(data: {
    name: string;
    endpoint: string;
    description?: string;
    auth_type?: string;
    api_key?: string;
    auth_header?: string;
    client_id?: string;
    client_secret?: string;
    authorization_url?: string;
    token_url?: string;
    scopes?: string;
  }) {
    return this.post<import('../types').MCPServerConfig>('/mcp/servers', data);
  }

  async removeMCPServer(serverId: string) {
    return this.delete<{ success: boolean }>(`/mcp/servers/${serverId}`);
  }

  async updateMCPServer(serverId: string, data: {
    name?: string;
    endpoint?: string;
    description?: string;
    api_key?: string;
    auth_header?: string;
    clear_api_key?: boolean;
  }) {
    return this.patch<import('../types').MCPServerConfig>(`/mcp/servers/${serverId}`, data);
  }

  async reconnectMCPServer(serverId: string) {
    return this.post<import('../types').MCPServerConfig>(`/mcp/servers/${serverId}/enable`);
  }

  async enableMCPServer(serverId: string) {
    return this.post<import('../types').MCPServerConfig>(`/mcp/servers/${serverId}/enable`);
  }

  async disableMCPServer(serverId: string) {
    return this.post<import('../types').MCPServerConfig>(`/mcp/servers/${serverId}/disable`);
  }

  async retryMCPServer(serverId: string) {
    return this.post<import('../types').MCPServerConfig>(`/mcp/servers/${serverId}/retry`);
  }

  async getMCPServerTools(serverId: string) {
    return this.get<{ server_id: string; server_name: string; tools: { name: string; description: string }[]; message?: string }>(`/mcp/servers/${serverId}/tools`);
  }

  async initiateMCPOAuth(serverId: string) {
    return this.post<{ authorization_url: string; state: string }>(`/mcp/servers/${serverId}/oauth/authorize`);
  }

  async completeMCPOAuth(code: string, state: string) {
    return this.post<import('../types').MCPServerConfig>('/mcp/servers/oauth/callback', { code, state });
  }

  async discoverMCPOAuth(serverId: string) {
    return this.post<import('../types').OAuthDiscoveryResponse>(`/mcp/servers/${serverId}/oauth/discover`);
  }

  async updateMCPServerOAuthCredentials(serverId: string, data: { client_id: string; client_secret?: string; scopes?: string; authorization_url?: string }) {
    return this.patch<import('../types').MCPServerConfig>(`/mcp/servers/${serverId}/oauth/credentials`, data);
  }

  // Skills API
  async getSkills() {
    return this.get<import('../types').AgentSkill[]>('/skills');
  }

  async enableSkill(name: string) {
    return this.post<{ success: boolean }>(`/skills/${name}/enable`);
  }

  async disableSkill(name: string) {
    return this.post<{ success: boolean }>(`/skills/${name}/disable`);
  }

  async installSkill(data: { skill_md_content: string; resources?: Record<string, string> }) {
    return this.post<{ success: boolean; skill?: import('../types').AgentSkill; error?: string }>('/skills/install', data);
  }

  async uninstallSkill(name: string) {
    return this.delete<{ success: boolean }>(`/skills/${name}`);
  }

  async installSkillFromGithub(githubUrl: string) {
    return this.post<{ success: boolean; skill?: import('../types').AgentSkill; error?: string }>('/skills/install-from-github', { github_url: githubUrl });
  }
}

export const api = new ApiService(API_BASE_URL);
export default api;
