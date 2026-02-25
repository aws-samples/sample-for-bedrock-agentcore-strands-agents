from pydantic_settings import BaseSettings
from functools import lru_cache
from dotenv import load_dotenv
import os

load_dotenv()


def _get_database_url() -> str:
    """构建数据库 URL：云端环境从 Secrets Manager 获取，本地用 DATABASE_URL"""
    db_host = os.getenv("DB_HOST")
    print(f"[Config] DB_HOST={db_host}")
    if db_host:
        try:
            import boto3
            import json
            db_name = os.getenv("DB_NAME", "zmead")
            secret_arn = os.getenv("DB_SECRET_ARN")
            print(f"[Config] Getting secret from {secret_arn}")
            client = boto3.client("secretsmanager", region_name="us-west-2")
            secret = client.get_secret_value(SecretId=secret_arn)
            creds = json.loads(secret["SecretString"])
            url = f"mysql+aiomysql://{creds['username']}:{creds['password']}@{db_host}:3306/{db_name}"
            print(f"[Config] Database URL: mysql+aiomysql://{creds['username']}:***@{db_host}:3306/{db_name}")
            return url
        except Exception as e:
            print(f"[Config] Error getting secret: {e}")
            raise
    return os.getenv("DATABASE_URL", "mysql+aiomysql://root:password@localhost:3306/zmead")


def _get_redis_url() -> str:
    """构建 Redis URL：Lambda 环境用 REDIS_HOST，本地用 REDIS_URL"""
    redis_host = os.getenv("REDIS_HOST")
    if redis_host:
        return f"redis://{redis_host}:6379/0"
    return os.getenv("REDIS_URL", "redis://localhost:6379/0")


class Settings(BaseSettings):
    # Application
    app_name: str = "Zmead AI"
    debug: bool = False
    
    # Database - 使用 property 延迟加载
    _database_url: str | None = None
    
    @property
    def database_url(self) -> str:
        if self._database_url is None:
            self._database_url = _get_database_url()
        return self._database_url
    
    # Redis - 使用 property 延迟加载
    _redis_url: str | None = None
    
    @property
    def redis_url(self) -> str:
        if self._redis_url is None:
            self._redis_url = _get_redis_url()
        return self._redis_url
    
    # AWS - General settings (may be overridden by system env vars)
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_region: str = "us-west-2"
    s3_bucket_name: str = "zmead-deliverables"
    
    # S3 region - explicitly for S3 operations (not affected by AWS_REGION env var)
    # This ensures S3 always uses the correct region where the bucket is located
    s3_region: str = "us-west-2"
    
    # Bedrock region - explicitly for AI models (not affected by AWS_REGION env var)
    # This ensures Bedrock always uses us-west-2 where models are available
    bedrock_region: str = "us-west-2"
    
    # AgentCore Browser
    use_agentcore_browser: bool = True
    
    # AgentCore Memory
    agentcore_memory_id: str = ""  # Memory resource ID (create via AWS CLI or console)
    agentcore_memory_region: str = "us-west-2"
    
    # AgentCore Runtime
    agentcore_runtime_enabled: bool = False  # Set to True to use AgentCore Runtime
    agentcore_runtime_url: str = "http://localhost:8080"  # Local mode URL
    agentcore_runtime_arn: str = ""  # Deployed agent ARN (for cloud mode)
    agentcore_local_mode: bool = True  # True for local, False for deployed

    # AgentCore Gateway (MCP)
    agentcore_gateway_endpoint: str = ""  # Gateway endpoint URL for MCP tools
    agentcore_gateway_region: str = "us-west-2"

    # AgentCore Observability
    agentcore_observability_enabled: bool = True
    agentcore_log_level: str = "INFO"
    aws_cloudwatch_observability_enabled: bool = False
    aws_cloudwatch_namespace: str = "ZmeadAgentCore"
    otel_traces_exporter: str = "none"
    otel_metrics_exporter: str = "none"
    otel_service_name: str = "zmead_agent"

    # Google OAuth
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:5173/auth/callback"
    
    # GitHub OAuth
    github_client_id: str = ""
    github_client_secret: str = ""
    github_redirect_uri: str = "http://localhost:5173/auth/github/callback"
    
    # Amazon Cognito
    cognito_user_pool_id: str = ""
    cognito_client_id: str = ""
    cognito_client_secret: str = ""
    cognito_domain: str = ""  # e.g. "zmead-auth" (prefix only, not full URL)
    cognito_region: str = "us-west-2"
    
    # JWT
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    jwt_expiration_hours: int = 24

    # Agent Cache Configuration
    agent_cache_enabled: bool = True
    agent_cache_max_size: int = 100
    agent_cache_ttl_minutes: int = 30

    # Knowledge Base
    knowledge_s3_prefix: str = "knowledge"  # S3 path prefix for knowledge items
    knowledge_public_prefix: str = "public/knowledge"  # S3 path prefix for published items

    # CloudFront Publishing
    cloudfront_distribution_id: str = ""  # CloudFront distribution ID for knowledge publishing
    knowledge_public_domain: str = ""  # Custom domain for published knowledge (e.g. knowledge.zmead.com)

    # Bedrock Knowledge Bases (semantic search)
    bedrock_kb_id: str = ""  # Bedrock Knowledge Base ID for semantic search
    bedrock_kb_region: str = "us-west-2"

    # Knowledge Publishing - separate bucket for CloudFront-served content
    # When set, publish/portal uploads go to this bucket instead of s3_bucket_name
    # This allows local dev to publish to the production CloudFront bucket
    knowledge_publish_bucket: str = ""  # e.g. "zmeadstack-deliverablesbucket6ce68fcc-irlrcrmee5ui"

    # Knowledge Portal (Phase 2)
    portal_s3_prefix: str = "portal"  # S3 path prefix for portal static pages
    portal_domain: str = ""  # Custom domain for portal (e.g. portal.zmead.com), falls back to knowledge_public_domain
    portal_categories: str = "aws-services,industry-solutions,best-practices,poc-cases"  # Comma-separated portal category IDs

    # Skills
    skill_directory: str = "backend/app/agent/skills/installed"  # Directory for installed Agent Skills

    # SES Email
    ses_sender_email: str = ""  # Verified SES sender email (e.g. noreply@zmead.com)
    ses_region: str = ""  # SES region (defaults to aws_region if empty)

    # Internal API Key (for agent tools calling backend API)
    # Loaded from INTERNAL_API_KEY env var, or fetched from Secrets Manager
    internal_api_key: str = ""

    @property
    def resolved_internal_api_key(self) -> str:
        if self.internal_api_key:
            return self.internal_api_key
        try:
            import boto3, json
            client = boto3.client("secretsmanager", region_name="us-west-2")
            return client.get_secret_value(SecretId="zmead/internal-api-key")["SecretString"]
        except Exception:
            return ""

    # Super Admin Emails (comma-separated)
    super_admin_emails: str = ""
    
    @property
    def super_admin_emails_list(self) -> list[str]:
        if not self.super_admin_emails:
            return []
        return [e.strip() for e in self.super_admin_emails.split(",") if e.strip()]

    # CORS - 不要用 cors_origins 作为字段名，避免与环境变量 CORS_ORIGINS 冲突
    cors_origins_default: list[str] = ["http://localhost:5173", "https://zmead.com", "https://www.zmead.com"]

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse CORS_ORIGINS env var if set, otherwise use default"""
        import os
        import json
        env_origins = os.getenv("CORS_ORIGINS")
        if env_origins:
            # Try JSON format first, then comma-separated
            try:
                return json.loads(env_origins)
            except json.JSONDecodeError:
                return [o.strip() for o in env_origins.split(",")]
        return self.cors_origins_default

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"  # Ignore extra fields in .env file


@lru_cache()
def get_settings() -> Settings:
    return Settings()
