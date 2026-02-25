"""Knowledge Base service for storing, searching, and publishing knowledge items."""

import json
import logging
import uuid
from datetime import datetime
from typing import Optional

import httpx
from sqlalchemy import select, desc, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.s3 import S3Storage
from app.models.knowledge_item import (
    KnowledgeItem, ContentType, SourceType, PublishStatus,
)

logger = logging.getLogger(__name__)
settings = get_settings()


class KnowledgeBaseService:
    """Service for knowledge base CRUD, search, and publishing."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.s3 = S3Storage()
        # Separate S3 client for publishing to the CloudFront-served bucket
        # Falls back to the default bucket if KNOWLEDGE_PUBLISH_BUCKET is not set
        publish_bucket = settings.knowledge_publish_bucket or settings.s3_bucket_name
        self.publish_s3 = S3Storage(bucket_name=publish_bucket)

    async def save_item(
        self,
        user_id: str,
        title: str,
        content: str,
        content_type: str = "markdown",
        tags: Optional[list[str]] = None,
        source_type: str = "manual",
        source_url: Optional[str] = None,
        conversation_id: Optional[str] = None,
        deliverable_id: Optional[str] = None,
    ) -> KnowledgeItem:
        """Save a knowledge item: content to S3, metadata to MySQL."""
        item_id = str(uuid.uuid4())

        # Upload content to S3 and use the actual key returned
        result = await self.s3.upload_bytes(
            data=content.encode("utf-8"),
            filename=f"{item_id}.md",
            user_id=user_id,
            conversation_id=settings.knowledge_s3_prefix,
            category="items",
            content_type="text/markdown; charset=utf-8",
        )
        actual_s3_key = result["key"]

        item = KnowledgeItem(
            id=item_id,
            user_id=user_id,
            title=title,
            content_type=ContentType(content_type),
            s3_key=actual_s3_key,
            tags=tags,
            source_type=SourceType(source_type),
            source_url=source_url,
            conversation_id=conversation_id,
            deliverable_id=deliverable_id,
        )
        self.db.add(item)
        await self.db.flush()
        await self.db.refresh(item)

        logger.info(f"Saved knowledge item {item_id}: {title} (s3_key={actual_s3_key})")
        return item

    async def get_item(self, item_id: str, user_id: str) -> Optional[KnowledgeItem]:
        """Get a single knowledge item by ID, scoped to user."""
        result = await self.db.execute(
            select(KnowledgeItem)
            .where(KnowledgeItem.id == item_id)
            .where(KnowledgeItem.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def search(
        self,
        user_id: str,
        query: Optional[str] = None,
        tags: Optional[list[str]] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[KnowledgeItem]:
        """Search knowledge items by text query and/or tags."""
        stmt = (
            select(KnowledgeItem)
            .where(KnowledgeItem.user_id == user_id)
        )

        if query:
            like_pattern = f"%{query}%"
            stmt = stmt.where(
                or_(
                    KnowledgeItem.title.ilike(like_pattern),
                    KnowledgeItem.s3_key.ilike(like_pattern),
                )
            )

        if tags:
            for tag in tags:
                stmt = stmt.where(
                    KnowledgeItem.tags.op("LIKE")(f'%"{tag}"%')
                )

        stmt = stmt.order_by(desc(KnowledgeItem.created_at)).limit(limit).offset(offset)
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def list_items(
        self,
        user_id: str,
        limit: int = 50,
        offset: int = 0,
    ) -> list[KnowledgeItem]:
        """List all knowledge items for a user."""
        result = await self.db.execute(
            select(KnowledgeItem)
            .where(KnowledgeItem.user_id == user_id)
            .order_by(desc(KnowledgeItem.created_at))
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    async def delete_item(self, item_id: str, user_id: str) -> bool:
        """Delete a knowledge item: remove S3 files (source + published + portal) + MySQL record."""
        item = await self.get_item(item_id, user_id)
        if not item:
            return False

        # Delete source content from S3
        await self.s3.delete_file(item.s3_key)

        invalidation_paths = []
        was_published = item.publish_status == PublishStatus.PUBLISHED
        was_portal = item.portal_published

        # Always clean up both publish paths (direct + portal) to be safe
        if was_published or was_portal:
            # Direct publish path
            public_key = f"{settings.knowledge_public_prefix}/{item_id}/index.html"
            await self.publish_s3.delete_file(public_key)
            invalidation_paths.append(f"/{item_id}/*")

            # Portal article path (always try, even if portal_published is False)
            portal_prefix = getattr(settings, "portal_s3_prefix", "portal")
            await self.publish_s3.delete_directory(f"{portal_prefix}/articles/{item_id}/")
            invalidation_paths.append(f"/articles/{item_id}/*")
            invalidation_paths.append("/*")  # portal index pages need refresh

        await self.db.delete(item)
        await self.db.flush()

        # Regenerate portal pages so the deleted item disappears from index/category
        if was_published or was_portal:
            try:
                from app.services.knowledge_portal import KnowledgePortalService
                portal_svc = KnowledgePortalService(self.db)
                await portal_svc.regenerate_portal_pages()
            except Exception as e:
                logger.warning(f"Failed to regenerate portal pages after delete: {e}")

        # Invalidate CloudFront cache
        if settings.cloudfront_distribution_id and invalidation_paths:
            try:
                import boto3
                cf = boto3.client("cloudfront")
                cf.create_invalidation(
                    DistributionId=settings.cloudfront_distribution_id,
                    InvalidationBatch={
                        "Paths": {"Quantity": len(invalidation_paths), "Items": invalidation_paths},
                        "CallerReference": str(uuid.uuid4()),
                    },
                )
            except Exception as e:
                logger.warning(f"CloudFront invalidation failed: {e}")

        logger.info(f"Deleted knowledge item {item_id} (was_published={was_published}, was_portal={was_portal})")
        return True

    async def import_from_url(self, user_id: str, url: str) -> KnowledgeItem:
        """Fetch a URL and store its content as a knowledge item."""
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(url, follow_redirects=True)
            response.raise_for_status()

        # Extract title from HTML if possible
        content = response.text
        title = url
        if "<title>" in content.lower():
            import re
            match = re.search(r"<title[^>]*>(.*?)</title>", content, re.IGNORECASE | re.DOTALL)
            if match:
                title = match.group(1).strip()[:200]

        return await self.save_item(
            user_id=user_id,
            title=title,
            content=content,
            content_type="html" if "text/html" in response.headers.get("content-type", "") else "markdown",
            source_type="url_import",
            source_url=url,
        )

    async def _recover_item_content(self, item: KnowledgeItem) -> Optional[str]:
        """Try to recover content for an item whose S3 key is broken.

        Falls back to re-downloading from the linked deliverable if available.
        """
        if not item.deliverable_id:
            return None

        try:
            from sqlalchemy import select
            from app.models.deliverable import Deliverable

            result = await self.db.execute(
                select(Deliverable)
                .where(Deliverable.id == item.deliverable_id)
                .where(Deliverable.user_id == item.user_id)
            )
            deliverable = result.scalar_one_or_none()
            if not deliverable or not deliverable.s3_key:
                return None

            content_bytes = await self.s3.download_file(deliverable.s3_key)
            content = content_bytes.decode("utf-8", errors="replace")

            # Re-upload to a correct S3 key and update the item
            upload_result = await self.s3.upload_bytes(
                data=content.encode("utf-8"),
                filename=f"{item.id}.md",
                user_id=item.user_id,
                conversation_id=settings.knowledge_s3_prefix,
                category="items",
                content_type="text/markdown; charset=utf-8",
            )
            item.s3_key = upload_result["key"]
            await self.db.flush()
            logger.info(f"Recovered content for knowledge item {item.id}, new s3_key={item.s3_key}")
            return content
        except Exception as e:
            logger.warning(f"Failed to recover content for item {item.id}: {e}")
            return None

    @staticmethod
    def _render_publish_html(title: str, content: str) -> str:
        """Render markdown content into a modern styled HTML page for publishing.

        If the content is already a complete standalone HTML page (e.g. PPT slides),
        it is published as-is with only a minimal back-link injected.
        """
        from app.services.knowledge_portal import (
            _PORTAL_CSS,
            _NAV_HTML,
            _FOOTER_HTML,
            KnowledgePortalService,
        )
        import html as html_mod

        # Standalone HTML detection — skip portal template wrapping
        if KnowledgePortalService._is_standalone_html(content):
            return KnowledgePortalService._wrap_standalone_html(content, title)

        safe_title = html_mod.escape(title)
        body = KnowledgePortalService._content_to_html(content)

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{safe_title} | Zmead Docs</title>
<meta name="description" content="{html_mod.escape(KnowledgePortalService._make_description(content))}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
{_PORTAL_CSS}
  .article-container {{ max-width: 780px; margin: 0 auto; padding: 2.5rem 1.5rem 4rem; }}
  .article-container h1 {{ font-size: 2.25rem; font-weight: 700; line-height: 1.3; margin-bottom: 1.5rem; }}
  .article-body {{ font-size: 1.0625rem; line-height: 1.8; color: var(--color-text-secondary); }}
  .article-body h1, .article-body h2, .article-body h3 {{ color: var(--color-text); margin-top: 2rem; margin-bottom: 0.75rem; }}
  .article-body h2 {{ font-size: 1.5rem; font-weight: 600; }}
  .article-body h3 {{ font-size: 1.25rem; font-weight: 600; }}
  .article-body p {{ margin-bottom: 1rem; }}
  .article-body ul, .article-body ol {{ margin-bottom: 1rem; padding-left: 1.5rem; }}
  .article-body li {{ margin-bottom: 0.25rem; }}
  .article-body pre {{ background: #1e293b; color: #e2e8f0; padding: 1.25rem; border-radius: 8px; overflow-x: auto; font-size: 0.875rem; margin-bottom: 1rem; }}
  .article-body code {{ font-size: 0.9em; background: #f1f5f9; padding: 2px 6px; border-radius: 4px; }}
  .article-body pre code {{ background: none; padding: 0; }}
  .article-body blockquote {{ border-left: 3px solid var(--color-primary); padding-left: 1rem; margin: 1rem 0; color: var(--color-text-muted); font-style: italic; }}
  .article-body a {{ color: var(--color-primary-dark); text-decoration: underline; text-underline-offset: 2px; }}
  .article-body img {{ max-width: 100%; height: auto; border-radius: 8px; margin: 1rem 0; }}
  .back-link {{ display: inline-flex; align-items: center; gap: 0.375rem; font-size: 0.875rem; font-weight: 500; color: var(--color-text-muted); margin-bottom: 2rem; }}
  .back-link:hover {{ color: var(--color-primary-dark); }}
</style>
</head>
<body>
{_NAV_HTML}
<main class="article-container">
  <a href="/" class="back-link">
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 12H5M12 19l-7-7 7-7"/></svg>
    Back to Home
  </a>
  <article>
    <h1>{safe_title}</h1>
    <div class="article-body">{body}</div>
  </article>
</main>
{_FOOTER_HTML}
</body>
</html>"""

    async def publish(self, item_id: str, user_id: str) -> Optional[str]:
        """Publish a knowledge item to the public S3 path via CloudFront.

        Returns the public URL on success, None if item not found.
        """
        item = await self.get_item(item_id, user_id)
        if not item:
            return None

        # Download content from S3, with recovery fallback for broken keys
        try:
            content_bytes = await self.s3.download_file(item.s3_key)
            content = content_bytes.decode("utf-8")
        except Exception as e:
            logger.warning(f"Failed to download s3_key={item.s3_key} for item {item_id}: {e}")
            content = await self._recover_item_content(item)
            if content is None:
                raise ValueError(
                    f"Content not found in S3 for knowledge item '{item.title}'. "
                    "The item may need to be re-saved from the Library."
                )

        # Convert markdown to styled HTML page
        html = self._render_publish_html(item.title, content)

        # Upload to the publish bucket (CloudFront-served, may differ from default bucket)
        public_key = f"{settings.knowledge_public_prefix}/{item_id}/index.html"
        publish_bucket = self.publish_s3.bucket_name
        logger.info(
            f"Publishing item {item_id}: s3_key={public_key}, "
            f"bucket={publish_bucket}, html_size={len(html)}"
        )
        try:
            await self.publish_s3.upload_bytes_to_key(
                data=html.encode("utf-8"),
                s3_key=public_key,
                content_type="text/html; charset=utf-8",
            )
        except Exception as e:
            logger.warning(f"S3 upload failed for item {item_id} to bucket {publish_bucket}: {e}", exc_info=True)
            raise

        # Build public URL — use explicit /index.html path so it works even
        # without CloudFront Function rewrite (safer, no CDK deploy dependency)
        if settings.knowledge_public_domain:
            publish_url = f"https://{settings.knowledge_public_domain}/{item_id}/index.html"
        else:
            publish_url = f"https://{settings.s3_bucket_name}.s3.{settings.s3_region}.amazonaws.com/{public_key}"

        # Invalidate CloudFront cache if configured
        if settings.cloudfront_distribution_id:
            try:
                import boto3
                cf = boto3.client("cloudfront")
                cf.create_invalidation(
                    DistributionId=settings.cloudfront_distribution_id,
                    InvalidationBatch={
                        "Paths": {"Quantity": 1, "Items": [f"/{item_id}/*"]},
                        "CallerReference": str(uuid.uuid4()),
                    },
                )
            except Exception as e:
                logger.warning(f"CloudFront invalidation failed: {e}")

        # Update item status
        item.publish_status = PublishStatus.PUBLISHED
        item.publish_url = publish_url
        item.published_at = datetime.utcnow()
        await self.db.flush()

        logger.info(f"Published knowledge item {item_id} to {publish_url}")
        return publish_url

    async def unpublish(self, item_id: str, user_id: str) -> bool:
        """Unpublish a knowledge item: remove public S3 files (including portal) + invalidate cache."""
        item = await self.get_item(item_id, user_id)
        if not item:
            return False

        invalidation_paths = [f"/{item_id}/*"]

        # Delete the old direct-publish S3 file (if any)
        public_key = f"{settings.knowledge_public_prefix}/{item_id}/index.html"
        await self.publish_s3.delete_file(public_key)

        # Also clean up portal article path if it was portal-published
        if item.portal_published:
            portal_prefix = getattr(settings, "portal_s3_prefix", "portal")
            await self.publish_s3.delete_directory(f"{portal_prefix}/articles/{item_id}/")
            invalidation_paths.append(f"/articles/{item_id}/*")
            invalidation_paths.append("/*")  # regenerate portal index

            item.portal_published = False
            item.portal_category = None
            item.portal_featured = False

            # Regenerate portal pages (best-effort)
            try:
                from app.services.knowledge_portal import KnowledgePortalService
                portal_svc = KnowledgePortalService(self.db)
                await portal_svc.regenerate_portal_pages()
            except Exception as e:
                logger.warning(f"Failed to regenerate portal pages after unpublish: {e}")

        # Invalidate CloudFront
        if settings.cloudfront_distribution_id:
            try:
                import boto3
                cf = boto3.client("cloudfront")
                cf.create_invalidation(
                    DistributionId=settings.cloudfront_distribution_id,
                    InvalidationBatch={
                        "Paths": {"Quantity": len(invalidation_paths), "Items": invalidation_paths},
                        "CallerReference": str(uuid.uuid4()),
                    },
                )
            except Exception as e:
                logger.warning(f"CloudFront invalidation failed: {e}")

        item.publish_status = PublishStatus.DRAFT
        item.publish_url = None
        item.published_at = None
        await self.db.flush()

        logger.info(f"Unpublished knowledge item {item_id}")
        return True

    async def republish_all(self) -> dict:
        """Re-publish all items with publish_status=PUBLISHED.

        Iterates every published item, re-downloads content from S3,
        re-renders the HTML, and re-uploads to the public path.
        Useful for fixing items whose S3 upload failed silently.

        Returns a summary dict with counts of succeeded/failed items.
        """
        result = await self.db.execute(
            select(KnowledgeItem)
            .where(KnowledgeItem.publish_status == PublishStatus.PUBLISHED)
        )
        items = list(result.scalars().all())

        succeeded = []
        failed = []

        for item in items:
            try:
                # Download content
                try:
                    content_bytes = await self.s3.download_file(item.s3_key)
                    content = content_bytes.decode("utf-8")
                except Exception:
                    content = await self._recover_item_content(item)
                    if content is None:
                        failed.append({"id": item.id, "title": item.title, "error": "Content not found in S3"})
                        continue

                # Re-render and upload to publish bucket
                html = self._render_publish_html(item.title, content)
                public_key = f"{settings.knowledge_public_prefix}/{item.id}/index.html"
                await self.publish_s3.upload_bytes_to_key(
                    data=html.encode("utf-8"),
                    s3_key=public_key,
                    content_type="text/html; charset=utf-8",
                )

                # Update publish_url if needed
                if settings.knowledge_public_domain:
                    expected_url = f"https://{settings.knowledge_public_domain}/{item.id}/index.html"
                    if item.publish_url != expected_url:
                        item.publish_url = expected_url
                        await self.db.flush()

                succeeded.append({"id": item.id, "title": item.title})
                logger.info(f"Re-published item {item.id}: {item.title}")
            except Exception as e:
                failed.append({"id": item.id, "title": item.title, "error": str(e)})
                logger.error(f"Failed to re-publish item {item.id}: {e}", exc_info=True)

        # Invalidate CloudFront cache for all re-published items
        if settings.cloudfront_distribution_id and succeeded:
            try:
                import boto3
                cf = boto3.client("cloudfront")
                cf.create_invalidation(
                    DistributionId=settings.cloudfront_distribution_id,
                    InvalidationBatch={
                        "Paths": {"Quantity": 1, "Items": ["/*"]},
                        "CallerReference": str(uuid.uuid4()),
                    },
                )
            except Exception as e:
                logger.warning(f"CloudFront invalidation failed: {e}")

        return {
            "total": len(items),
            "succeeded": len(succeeded),
            "failed": len(failed),
            "succeeded_items": succeeded,
            "failed_items": failed,
        }

