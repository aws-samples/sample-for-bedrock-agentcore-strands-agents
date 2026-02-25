"""Knowledge Base API router."""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.database import get_db
from app.schemas.knowledge import (
    CreateKnowledgeItemRequest,
    KnowledgeItemResponse,
    ImportUrlRequest,
    SaveDeliverableRequest,
    PublishRequest,
    PublishResponse,
)
from app.services.knowledge_base import KnowledgeBaseService
from app.services.knowledge_portal import KnowledgePortalService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/knowledge", tags=["knowledge"])


async def get_kb_service(db: AsyncSession = Depends(get_db)) -> KnowledgeBaseService:
    return KnowledgeBaseService(db)


async def get_portal_service(db: AsyncSession = Depends(get_db)) -> KnowledgePortalService:
    return KnowledgePortalService(db)


def _item_to_response(item) -> KnowledgeItemResponse:
    return KnowledgeItemResponse(
        id=item.id,
        title=item.title,
        content_type=item.content_type.value if item.content_type else "markdown",
        s3_key=item.s3_key,
        tags=item.tags,
        source_type=item.source_type.value if item.source_type else "manual",
        source_url=item.source_url,
        conversation_id=item.conversation_id,
        deliverable_id=item.deliverable_id,
        publish_status=item.publish_status.value if item.publish_status else "draft",
        publish_url=item.publish_url,
        published_at=item.published_at,
        portal_published=getattr(item, "portal_published", False) or False,
        portal_category=getattr(item, "portal_category", None),
        portal_featured=getattr(item, "portal_featured", False) or False,
        author_name=getattr(item, "author_name", None),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


@router.get("", response_model=list[KnowledgeItemResponse])
async def list_knowledge(
    q: Optional[str] = Query(None, description="Search query"),
    tags: Optional[str] = Query(None, description="Comma-separated tags"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: AuthenticatedUser = Depends(get_current_user),
    service: KnowledgeBaseService = Depends(get_kb_service),
):
    """List knowledge items with optional search and tag filtering."""
    tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else None

    if q or tag_list:
        items = await service.search(
            user_id=user.user_id, query=q, tags=tag_list, limit=limit, offset=offset,
        )
    else:
        items = await service.list_items(
            user_id=user.user_id, limit=limit, offset=offset,
        )
    return [_item_to_response(item) for item in items]


@router.get("/{item_id}", response_model=KnowledgeItemResponse)
async def get_knowledge(
    item_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: KnowledgeBaseService = Depends(get_kb_service),
):
    """Get a single knowledge item by ID."""
    item = await service.get_item(item_id, user.user_id)
    if not item:
        raise HTTPException(status_code=404, detail="Knowledge item not found")
    return _item_to_response(item)


@router.post("", response_model=KnowledgeItemResponse, status_code=201)
async def create_knowledge(
    req: CreateKnowledgeItemRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    service: KnowledgeBaseService = Depends(get_kb_service),
):
    """Create a new knowledge item."""
    item = await service.save_item(
        user_id=user.user_id,
        title=req.title,
        content=req.content,
        content_type=req.content_type,
        tags=req.tags,
        source_url=req.source_url,
        conversation_id=req.conversation_id,
        deliverable_id=req.deliverable_id,
    )
    return _item_to_response(item)


@router.delete("/{item_id}")
async def delete_knowledge(
    item_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: KnowledgeBaseService = Depends(get_kb_service),
):
    """Delete a knowledge item."""
    deleted = await service.delete_item(item_id, user.user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Knowledge item not found")
    return {"success": True}


@router.post("/{item_id}/publish", response_model=PublishResponse)
async def publish_knowledge(
    item_id: str,
    req: PublishRequest = PublishRequest(),
    user: AuthenticatedUser = Depends(get_current_user),
    service: KnowledgeBaseService = Depends(get_kb_service),
    portal_service: KnowledgePortalService = Depends(get_portal_service),
):
    """Unified publish: publishes to web and portal in one step.

    Accepts optional category and author_name for portal integration.
    Content review runs as a warning (non-blocking).
    """
    try:
        # Use portal service for the unified publish
        result = await portal_service.unified_publish(
            item_id=item_id,
            user_id=user.user_id,
            category=req.category or "best-practices",
            author_name=req.author_name or "",
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Publish failed"))

    return PublishResponse(
        publish_url=result["url"],
        review_warnings=result.get("review_warnings"),
    )


@router.post("/{item_id}/unpublish")
async def unpublish_knowledge(
    item_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: KnowledgeBaseService = Depends(get_kb_service),
):
    """Unpublish a knowledge item."""
    result = await service.unpublish(item_id, user.user_id)
    if not result:
        raise HTTPException(status_code=404, detail="Knowledge item not found")
    return {"success": True}


@router.post("/import-url", response_model=KnowledgeItemResponse, status_code=201)
async def import_from_url(
    req: ImportUrlRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    service: KnowledgeBaseService = Depends(get_kb_service),
):
    """Import content from a URL into the knowledge base."""
    try:
        item = await service.import_from_url(user.user_id, req.url)
        return _item_to_response(item)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to import URL: {str(e)}")


@router.post("/upload", response_model=KnowledgeItemResponse, status_code=201)
async def upload_file(
    file: UploadFile = File(...),
    title: Optional[str] = Query(None),
    tags: Optional[str] = Query(None),
    user: AuthenticatedUser = Depends(get_current_user),
    service: KnowledgeBaseService = Depends(get_kb_service),
):
    """Upload a file to the knowledge base."""
    content = await file.read()
    tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else None

    # Determine content type from file extension
    ext = file.filename.rsplit(".", 1)[-1].lower() if file.filename and "." in file.filename else "md"
    content_type_map = {
        "md": "markdown", "html": "html", "pdf": "pdf",
        "docx": "docx", "pptx": "pptx", "py": "code", "js": "code", "ts": "code",
    }
    ct = content_type_map.get(ext, "markdown")

    item = await service.save_item(
        user_id=user.user_id,
        title=title or file.filename or "Untitled",
        content=content.decode("utf-8", errors="replace"),
        content_type=ct,
        tags=tag_list,
        source_type="file_upload",
    )
    return _item_to_response(item)


@router.post("/save-deliverable", response_model=KnowledgeItemResponse, status_code=201)
async def save_deliverable(
    req: SaveDeliverableRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    service: KnowledgeBaseService = Depends(get_kb_service),
    db: AsyncSession = Depends(get_db),
):
    """Save a deliverable from a conversation to the knowledge base."""
    from sqlalchemy import select
    from app.models.deliverable import Deliverable
    from app.core.s3 import S3Storage

    # Look up the deliverable to get its S3 content
    result = await db.execute(
        select(Deliverable)
        .where(Deliverable.id == req.deliverable_id)
        .where(Deliverable.user_id == user.user_id)
    )
    deliverable = result.scalar_one_or_none()

    content = ""
    content_type = "markdown"
    if deliverable:
        # Download the actual deliverable content from S3
        try:
            s3 = S3Storage()
            content_bytes = await s3.download_file(deliverable.s3_key)
            content = content_bytes.decode("utf-8", errors="replace")
        except Exception as e:
            logger.warning(f"Failed to download deliverable content: {e}")
            content = f"(Content linked to deliverable {req.deliverable_id})"

        # Map deliverable content type
        mime = deliverable.content_type or ""
        if "html" in mime:
            content_type = "html"
        elif "pdf" in mime:
            content_type = "pdf"
        elif "image" in mime:
            content_type = "image"
        elif any(x in mime for x in ["javascript", "python", "json", "xml", "css"]):
            content_type = "code"

    item = await service.save_item(
        user_id=user.user_id,
        title=req.title or (deliverable.name if deliverable else f"Deliverable {req.deliverable_id}"),
        content=content,
        content_type=content_type,
        source_type="conversation",
        deliverable_id=req.deliverable_id,
        conversation_id=deliverable.conversation_id if deliverable else None,
        tags=req.tags,
    )
    return _item_to_response(item)
