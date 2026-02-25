"""Knowledge Portal API router (Phase 2, Requirement 8).

Public query endpoints for portal articles and categories.
Publish/unpublish is handled by the unified endpoint in knowledge.py.
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.knowledge import (
    PortalArticleResponse,
    PortalCategoryResponse,
)
from app.services.knowledge_portal import KnowledgePortalService

logger = logging.getLogger(__name__)
router = APIRouter(tags=["portal"])


async def get_portal_service(
    db: AsyncSession = Depends(get_db),
) -> KnowledgePortalService:
    return KnowledgePortalService(db)


def _item_to_portal_response(item) -> PortalArticleResponse:
    return PortalArticleResponse(
        id=item.id,
        title=item.title,
        content_type=item.content_type.value if item.content_type else "markdown",
        tags=item.tags,
        portal_category=item.portal_category,
        portal_featured=item.portal_featured or False,
        author_name=item.author_name,
        publish_url=item.publish_url,
        published_at=item.published_at,
        created_at=item.created_at,
    )


# --- Public portal queries ---

@router.get("/portal/articles", response_model=list[PortalArticleResponse])
async def list_portal_articles(
    category: Optional[str] = Query(None, description="Filter by portal category"),
    q: Optional[str] = Query(None, description="Search query"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    service: KnowledgePortalService = Depends(get_portal_service),
):
    """List portal articles with optional category and search filters."""
    items = await service.get_portal_articles(
        category=category, query=q, limit=limit, offset=offset,
    )
    return [_item_to_portal_response(item) for item in items]


@router.get("/portal/articles/featured", response_model=list[PortalArticleResponse])
async def list_featured_articles(
    limit: int = Query(5, ge=1, le=20),
    service: KnowledgePortalService = Depends(get_portal_service),
):
    """Get featured portal articles."""
    items = await service.get_featured_articles(limit=limit)
    return [_item_to_portal_response(item) for item in items]


@router.get("/portal/articles/latest", response_model=list[PortalArticleResponse])
async def list_latest_articles(
    limit: int = Query(10, ge=1, le=50),
    service: KnowledgePortalService = Depends(get_portal_service),
):
    """Get the most recently published portal articles."""
    items = await service.get_portal_articles(limit=limit)
    return [_item_to_portal_response(item) for item in items]


@router.get("/portal/categories", response_model=list[PortalCategoryResponse])
async def list_portal_categories(
    service: KnowledgePortalService = Depends(get_portal_service),
):
    """Get portal categories with article counts."""
    categories = await service.get_categories_with_counts()
    return [PortalCategoryResponse(**cat) for cat in categories]
