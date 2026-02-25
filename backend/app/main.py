import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager

from app.core.config import get_settings
from app.core.database import init_db, close_db
from app.core.redis import get_redis, close_redis
from app.core.metrics import init_metrics_collector
from app.routers import auth, conversations, library, templates, upload, websocket, projects, analytics, presigned_url, admin, knowledge, tasks, portal, mcp, skills
# Import models to ensure table schemas are registered
from app.models import User, Conversation, Message, Deliverable, TaskPlan, SubTask, Project


settings = get_settings()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
# Set specific loggers to INFO level
logging.getLogger('app.agent').setLevel(logging.INFO)
logging.getLogger('app.agent.tools.browser').setLevel(logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    print("Starting Zmead API...")

    # Debug: Log AgentCore Memory configuration
    print(f"🔍 AgentCore Memory Config:")
    print(f"   - AGENTCORE_MEMORY_ID: '{settings.agentcore_memory_id}'")
    print(f"   - AGENTCORE_MEMORY_REGION: '{settings.agentcore_memory_region}'")

    await init_db()
    redis_client = await get_redis()  # Initialize Redis connection
    init_metrics_collector(redis_client)  # Initialize metrics collector
    print("Metrics collector initialized")

    # ✅ Initialize Agent Cache Manager
    if getattr(settings, 'agent_cache_enabled', True):
        from app.services.agent_cache import get_agent_cache_manager
        agent_cache = get_agent_cache_manager()
        agent_cache.start_cleanup_task()
        print(f"✅ Agent cache initialized (max_size={agent_cache.max_size}, TTL={agent_cache.ttl.total_seconds()/60:.0f}min)")
    else:
        print("⚠️  Agent cache disabled")

    # ✅ Warm up AgentCore Runtime Service
    if settings.agentcore_runtime_enabled:
        from app.services.agentcore_runtime import get_agentcore_runtime
        runtime_service = get_agentcore_runtime()
        is_healthy = await runtime_service.warmup()
        if is_healthy:
            print("✅ AgentCore Runtime is ready")
        else:
            print("⚠️  AgentCore Runtime health check failed")

    yield

    # Shutdown
    print("Shutting down Zmead API...")

    # ✅ Shutdown Agent Cache
    if getattr(settings, 'agent_cache_enabled', True):
        from app.services.agent_cache import get_agent_cache_manager
        agent_cache = get_agent_cache_manager()
        await agent_cache.shutdown()
        stats = agent_cache.get_stats()
        print(f"Agent cache stats: {stats}")

    # ✅ Close AgentCore Runtime Service
    if settings.agentcore_runtime_enabled:
        from app.services.agentcore_runtime import get_agentcore_runtime
        runtime_service = get_agentcore_runtime()
        await runtime_service.close()

    await close_db()
    await close_redis()


app = FastAPI(
    title=settings.app_name,
    description="Zmead AI Agent API",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_origin_regex=r"https://([a-zA-Z0-9-]+\.)?zmead\.com",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"message": "Internal server error", "detail": str(exc) if settings.debug else None}
    )


# Health check
@app.get("/health")
async def health_check():
    return {"status": "healthy"}


# Include routers
app.include_router(auth.router, prefix="/api")
app.include_router(conversations.router, prefix="/api")
app.include_router(projects.router)  # Already has /api/projects prefix
app.include_router(analytics.router)  # Already has /api/analytics prefix
app.include_router(library.router, prefix="/api")
app.include_router(templates.router, prefix="/api")
app.include_router(upload.router, prefix="/api")
app.include_router(presigned_url.router)  # Already has /api/presigned-url prefix
app.include_router(websocket.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
app.include_router(knowledge.router, prefix="/api")
app.include_router(tasks.router, prefix="/api")
app.include_router(portal.router, prefix="/api")
app.include_router(mcp.router, prefix="/api")
app.include_router(skills.router, prefix="/api")
