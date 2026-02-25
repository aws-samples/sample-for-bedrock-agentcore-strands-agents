"""Knowledge Portal service for publishing articles to a public static website."""

import html as html_mod
import json
import logging
import re
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import select, desc, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.tools.content_review import ContentReviewTool
from app.core.config import get_settings
from app.core.s3 import S3Storage
from app.models.knowledge_item import KnowledgeItem, PublishStatus

logger = logging.getLogger(__name__)
settings = get_settings()

# Portal category definitions (English, international)
PORTAL_CATEGORIES = {
    "aws-services": {
        "display_name": "AWS Services",
        "description": "Product guides, service comparisons, and usage tutorials for AWS cloud services.",
        "icon": '<svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="1.5" stroke="currentColor" width="24" height="24"><path stroke-linecap="round" stroke-linejoin="round" d="M2.25 15a4.5 4.5 0 004.5 4.5H18a3.75 3.75 0 001.332-7.257 3 3 0 00-3.758-3.848 5.25 5.25 0 00-10.233 2.33A4.502 4.502 0 002.25 15z"/></svg>',
    },
    "industry-solutions": {
        "display_name": "Industry Solutions",
        "description": "Architecture patterns and solutions for finance, healthcare, gaming, and more.",
        "icon": '<svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="1.5" stroke="currentColor" width="24" height="24"><path stroke-linecap="round" stroke-linejoin="round" d="M3.75 21h16.5M4.5 3h15M5.25 3v18m13.5-18v18M9 6.75h1.5m-1.5 3h1.5m-1.5 3h1.5m3-6H15m-1.5 3H15m-1.5 3H15M9 21v-3.375c0-.621.504-1.125 1.125-1.125h3.75c.621 0 1.125.504 1.125 1.125V21"/></svg>',
    },
    "best-practices": {
        "display_name": "Best Practices",
        "description": "Architecture design, security compliance, cost optimization, and operational excellence.",
        "icon": '<svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="1.5" stroke="currentColor" width="24" height="24"><path stroke-linecap="round" stroke-linejoin="round" d="M9 12.75L11.25 15 15 9.75M21 12c0 1.268-.63 2.39-1.593 3.068a3.745 3.745 0 01-1.043 3.296 3.745 3.745 0 01-3.296 1.043A3.745 3.745 0 0112 21c-1.268 0-2.39-.63-3.068-1.593a3.746 3.746 0 01-3.296-1.043 3.745 3.745 0 01-1.043-3.296A3.745 3.745 0 013 12c0-1.268.63-2.39 1.593-3.068a3.745 3.745 0 011.043-3.296 3.746 3.746 0 013.296-1.043A3.746 3.746 0 0112 3c1.268 0 2.39.63 3.068 1.593a3.746 3.746 0 013.296 1.043 3.746 3.746 0 011.043 3.296A3.745 3.745 0 0121 12z"/></svg>',
    },
    "poc-cases": {
        "display_name": "PoC Cases",
        "description": "Proof-of-concept project records, demos, and outcome showcases.",
        "icon": '<svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="1.5" stroke="currentColor" width="24" height="24"><path stroke-linecap="round" stroke-linejoin="round" d="M9.75 3.104v5.714a2.25 2.25 0 01-.659 1.591L5 14.5M9.75 3.104c-.251.023-.501.05-.75.082m.75-.082a24.301 24.301 0 014.5 0m0 0v5.714c0 .597.237 1.17.659 1.591L19.8 15.3M14.25 3.104c.251.023.501.05.75.082M19.8 15.3l-1.57.393A9.065 9.065 0 0112 15a9.065 9.065 0 00-6.23.693L5 14.5m14.8.8l1.402 1.402c1.232 1.232.65 3.318-1.067 3.611A48.309 48.309 0 0112 21c-2.773 0-5.491-.235-8.135-.687-1.718-.293-2.3-2.379-1.067-3.61L5 14.5"/></svg>',
    },
}

# Shared CSS for the modern portal design system
_PORTAL_CSS = """
  :root {
    --color-primary: #6366f1;
    --color-primary-dark: #4f46e5;
    --color-accent: #8b5cf6;
    --color-cyan: #06b6d4;
    --color-bg: #f8fafc;
    --color-white: #ffffff;
    --color-text: #0f172a;
    --color-text-secondary: #475569;
    --color-text-muted: #64748b;
    --color-border: #e2e8f0;
    --color-tag-bg: #e0e7ff;
    --color-tag-text: #3730a3;
    --font-sans: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    --radius-sm: 8px;
    --radius-md: 12px;
    --radius-lg: 16px;
    --shadow-sm: 0 1px 2px rgba(0,0,0,0.05);
    --shadow-md: 0 4px 6px -1px rgba(0,0,0,0.07), 0 2px 4px -2px rgba(0,0,0,0.05);
    --shadow-lg: 0 10px 15px -3px rgba(0,0,0,0.08), 0 4px 6px -4px rgba(0,0,0,0.04);
  }
  @media (prefers-reduced-motion: reduce) {
    *, *::before, *::after { animation-duration: 0.01ms !important; transition-duration: 0.01ms !important; }
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: var(--font-sans);
    color: var(--color-text);
    background: var(--color-bg);
    line-height: 1.7;
    -webkit-font-smoothing: antialiased;
  }
  a { color: var(--color-primary-dark); text-decoration: none; transition: color 0.2s; }
  a:hover { color: var(--color-accent); }
  a:focus-visible { outline: 2px solid var(--color-primary); outline-offset: 2px; border-radius: 2px; }
"""

# Shared nav bar HTML
_NAV_HTML = """
<nav style="position:sticky;top:0;z-index:50;background:rgba(255,255,255,0.85);backdrop-filter:blur(12px);border-bottom:1px solid var(--color-border);">
  <div style="max-width:1100px;margin:0 auto;padding:0.75rem 1.5rem;display:flex;align-items:center;justify-content:space-between;">
    <a href="/" style="display:flex;align-items:center;gap:0.5rem;font-weight:700;font-size:1.125rem;color:var(--color-text);">
      <svg width="28" height="28" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
        <rect width="24" height="24" rx="6" fill="url(#g)"/>
        <path d="M7 8h10M7 12h6M7 16h8" stroke="#fff" stroke-width="2" stroke-linecap="round"/>
        <defs><linearGradient id="g" x1="0" y1="0" x2="24" y2="24"><stop stop-color="#6366f1"/><stop offset="1" stop-color="#8b5cf6"/></linearGradient></defs>
      </svg>
      Zmead Docs
    </a>
    <div style="display:flex;gap:1.25rem;font-size:0.875rem;font-weight:500;color:var(--color-text-secondary);">
      <a href="/" style="color:var(--color-text-secondary);">Home</a>
      <a href="https://zmead.com" style="color:var(--color-text-secondary);" target="_blank" rel="noopener">Zmead AI</a>
    </div>
  </div>
</nav>
"""

# Shared footer HTML
_FOOTER_HTML = """
<footer style="max-width:1100px;margin:0 auto;padding:2rem 1.5rem;border-top:1px solid var(--color-border);display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:1rem;font-size:0.8125rem;color:var(--color-text-muted);">
  <span>&copy; {year} <a href="https://zmead.com" style="color:var(--color-text-muted);">Zmead AI</a>. All rights reserved.</span>
  <span>Powered by Zmead Knowledge Platform</span>
</footer>
""".format(year=datetime.utcnow().year)


class KnowledgePortalService:
    """Service for managing the public knowledge portal website.

    Handles publishing/unpublishing articles, generating static HTML pages,
    and managing the portal index and category pages.
    """

    def __init__(self, db: AsyncSession):
        self.db = db
        self.s3 = S3Storage()
        self.content_review = ContentReviewTool()
        # Separate S3 client for publishing to the CloudFront-served bucket
        publish_bucket = settings.knowledge_publish_bucket or settings.s3_bucket_name
        self.publish_s3 = S3Storage(bucket_name=publish_bucket)

    # ------------------------------------------------------------------
    # Portal S3 prefix helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _portal_prefix() -> str:
        return getattr(settings, "portal_s3_prefix", "portal")

    @staticmethod
    def _portal_domain() -> str:
        return getattr(settings, "portal_domain", "") or settings.knowledge_public_domain

    # ------------------------------------------------------------------
    # Publish / Unpublish
    # ------------------------------------------------------------------

    async def publish_to_portal(
        self,
        item_id: str,
        user_id: str,
        category: str,
        author_name: str,
    ) -> dict:
        """Publish a knowledge item to the portal.

        Flow:
        1. Fetch the knowledge item and its content from S3
        2. Run Content_Review_Tool to check for sensitive info
        3. If review passes -> generate article HTML -> upload to S3 portal path
        4. Regenerate index and category pages
        5. Return public URL
        """
        # 1. Fetch item
        result = await self.db.execute(
            select(KnowledgeItem)
            .where(KnowledgeItem.id == item_id, KnowledgeItem.user_id == user_id)
        )
        item = result.scalar_one_or_none()
        if not item:
            return {"success": False, "error": "Knowledge item not found"}

        # Download content from S3
        try:
            content_bytes = await self.s3.download_file(item.s3_key)
            content = content_bytes.decode("utf-8")
        except Exception as e:
            logger.warning(f"Failed to download content for item {item_id}: {e}")
            return {"success": False, "error": f"Failed to read item content: {e}"}

        # 2. Content review
        review_raw = self.content_review.review_content(
            content=content, content_type="markdown"
        )
        review = json.loads(review_raw) if isinstance(review_raw, str) else review_raw

        if not review.get("passed", False):
            return {
                "success": False,
                "error": "Content review failed",
                "issues": review.get("issues", []),
            }

        # 3. Generate article HTML and upload
        article_html = self.generate_article_html(
            item=item,
            content=content,
            author_name=author_name,
        )

        portal_prefix = self._portal_prefix()
        article_key = f"{portal_prefix}/articles/{item_id}/index.html"
        await self.publish_s3.upload_bytes_to_key(
            data=article_html.encode("utf-8"),
            s3_key=article_key,
            content_type="text/html; charset=utf-8",
        )

        # Build public URL
        domain = self._portal_domain()
        cf_origin = settings.knowledge_public_prefix  # "public/knowledge"
        if domain and portal_prefix.startswith(cf_origin):
            url_path = portal_prefix[len(cf_origin):]
            portal_url = f"https://{domain}{url_path}/articles/{item_id}/index.html"
        elif domain:
            portal_url = f"https://{domain}/articles/{item_id}/index.html"
        else:
            portal_url = (
                f"https://{settings.s3_bucket_name}"
                f".s3.{settings.s3_region}.amazonaws.com/{article_key}"
            )

        # 4. Update item metadata
        item.portal_published = True
        item.portal_category = category
        item.author_name = author_name
        if item.publish_status != PublishStatus.PUBLISHED:
            item.publish_status = PublishStatus.PUBLISHED
            item.published_at = datetime.utcnow()
        if not item.publish_url:
            item.publish_url = portal_url
        await self.db.flush()

        # 5. Regenerate portal index/category pages (best-effort)
        try:
            await self.regenerate_portal_pages()
        except Exception as e:
            logger.warning(f"Failed to regenerate portal pages: {e}")

        logger.info(f"Published item {item_id} to portal: {portal_url}")
        return {"success": True, "url": portal_url}

    async def unpublish_from_portal(self, item_id: str, user_id: str) -> bool:
        """Remove an article from the portal."""
        result = await self.db.execute(
            select(KnowledgeItem)
            .where(KnowledgeItem.id == item_id, KnowledgeItem.user_id == user_id)
        )
        item = result.scalar_one_or_none()
        if not item:
            return False

        portal_prefix = self._portal_prefix()
        await self.publish_s3.delete_directory(f"{portal_prefix}/articles/{item_id}/")

        item.portal_published = False
        item.portal_category = None
        item.portal_featured = False
        await self.db.flush()

        try:
            await self.regenerate_portal_pages()
        except Exception as e:
            logger.warning(f"Failed to regenerate portal pages after unpublish: {e}")

        # CloudFront invalidation
        if settings.cloudfront_distribution_id:
            try:
                import boto3
                cf = boto3.client("cloudfront")
                cf_origin = settings.knowledge_public_prefix
                if portal_prefix.startswith(cf_origin):
                    cf_path = portal_prefix[len(cf_origin):]
                else:
                    cf_path = f"/{portal_prefix}"
                cf.create_invalidation(
                    DistributionId=settings.cloudfront_distribution_id,
                    InvalidationBatch={
                        "Paths": {
                            "Quantity": 2,
                            "Items": [
                                f"{cf_path}/articles/{item_id}/*",
                                f"{cf_path}/*",
                            ],
                        },
                        "CallerReference": str(uuid.uuid4()),
                    },
                )
            except Exception as e:
                logger.warning(f"CloudFront invalidation failed: {e}")

        logger.info(f"Unpublished item {item_id} from portal")
        return True

    # ------------------------------------------------------------------
    # Unified publish (merges publish + portal into one step)
    # ------------------------------------------------------------------

    async def unified_publish(
        self,
        item_id: str,
        user_id: str,
        category: str = "best-practices",
        author_name: str = "",
    ) -> dict:
        """Unified publish: uploads article to portal, regenerates pages, invalidates cache.

        Content review runs as a non-blocking warning instead of a hard blocker.
        Returns {"success": True, "url": ..., "review_warnings": [...]} on success.
        """
        # 1. Fetch item
        result = await self.db.execute(
            select(KnowledgeItem)
            .where(KnowledgeItem.id == item_id, KnowledgeItem.user_id == user_id)
        )
        item = result.scalar_one_or_none()
        if not item:
            return {"success": False, "error": "Knowledge item not found"}

        # 2. Download content from S3
        try:
            content_bytes = await self.s3.download_file(item.s3_key)
            content = content_bytes.decode("utf-8")
        except Exception as e:
            logger.warning(f"Failed to download content for item {item_id}: {e}")
            return {"success": False, "error": f"Failed to read item content: {e}"}

        # 3. Content review (non-blocking — issues become warnings)
        review_warnings = None
        try:
            review_raw = self.content_review.review_content(
                content=content, content_type="markdown"
            )
            review = json.loads(review_raw) if isinstance(review_raw, str) else review_raw
            if not review.get("passed", False):
                review_warnings = review.get("issues", [])
                logger.info(
                    f"Content review for {item_id} found {len(review_warnings)} issue(s) — proceeding as warnings"
                )
        except Exception as e:
            logger.warning(f"Content review failed for {item_id}, skipping: {e}")

        # 4. Generate article HTML and upload to portal path
        article_html = self.generate_article_html(
            item=item,
            content=content,
            author_name=author_name,
        )

        portal_prefix = self._portal_prefix()
        article_key = f"{portal_prefix}/articles/{item_id}/index.html"
        await self.publish_s3.upload_bytes_to_key(
            data=article_html.encode("utf-8"),
            s3_key=article_key,
            content_type="text/html; charset=utf-8",
        )

        # 5. Build public URL
        domain = self._portal_domain()
        cf_origin = settings.knowledge_public_prefix  # "public/knowledge"
        if domain and portal_prefix.startswith(cf_origin):
            url_path = portal_prefix[len(cf_origin):]
            portal_url = f"https://{domain}{url_path}/articles/{item_id}/index.html"
        elif domain:
            portal_url = f"https://{domain}/articles/{item_id}/index.html"
        else:
            portal_url = (
                f"https://{settings.s3_bucket_name}"
                f".s3.{settings.s3_region}.amazonaws.com/{article_key}"
            )

        # 6. Update item metadata
        item.publish_status = PublishStatus.PUBLISHED
        item.publish_url = portal_url
        item.published_at = datetime.utcnow()
        item.portal_published = True
        item.portal_category = category
        item.author_name = author_name or item.author_name
        await self.db.flush()

        # 7. Regenerate portal index/category pages (best-effort)
        try:
            await self.regenerate_portal_pages()
        except Exception as e:
            logger.warning(f"Failed to regenerate portal pages: {e}")

        # 8. Invalidate CloudFront cache
        if settings.cloudfront_distribution_id:
            try:
                import boto3
                cf = boto3.client("cloudfront")
                cf.create_invalidation(
                    DistributionId=settings.cloudfront_distribution_id,
                    InvalidationBatch={
                        "Paths": {
                            "Quantity": 2,
                            "Items": [
                                f"/articles/{item_id}/*",
                                "/*",
                            ],
                        },
                        "CallerReference": str(uuid.uuid4()),
                    },
                )
            except Exception as e:
                logger.warning(f"CloudFront invalidation failed: {e}")

        logger.info(f"Unified publish item {item_id} to portal: {portal_url}")
        return {"success": True, "url": portal_url, "review_warnings": review_warnings}

    # ------------------------------------------------------------------
    # Portal page generation
    # ------------------------------------------------------------------

    async def regenerate_portal_pages(self) -> None:
        """Regenerate the portal index page, 404 page, and all category pages."""
        articles = await self._query_published_articles()
        portal_prefix = self._portal_prefix()

        # --- Portal index (= site root) ---
        featured = [a for a in articles if a.portal_featured]
        latest = sorted(articles, key=lambda a: a.published_at or a.created_at, reverse=True)[:10]

        index_html = self._build_index_html(featured=featured, latest=latest, total=len(articles))
        await self.publish_s3.upload_bytes_to_key(
            data=index_html.encode("utf-8"),
            s3_key=f"{portal_prefix}/index.html",
            content_type="text/html; charset=utf-8",
        )

        # --- 404 page ---
        not_found_html = self._build_404_html()
        await self.publish_s3.upload_bytes_to_key(
            data=not_found_html.encode("utf-8"),
            s3_key=f"{portal_prefix}/404.html",
            content_type="text/html; charset=utf-8",
        )

        # --- Category pages (always generate all defined categories) ---
        by_category: dict[str, list[KnowledgeItem]] = {
            cid: [] for cid in PORTAL_CATEGORIES
        }
        for a in articles:
            cat = a.portal_category or "uncategorized"
            by_category.setdefault(cat, []).append(a)

        for cat_id, cat_articles in by_category.items():
            cat_html = self._build_category_html(cat_id, cat_articles)
            await self.publish_s3.upload_bytes_to_key(
                data=cat_html.encode("utf-8"),
                s3_key=f"{portal_prefix}/categories/{cat_id}/index.html",
                content_type="text/html; charset=utf-8",
            )

    # ------------------------------------------------------------------
    # Article HTML generation
    # ------------------------------------------------------------------

    @staticmethod
    def _is_standalone_html(content: str) -> bool:
        """Detect if content is a complete standalone HTML page (e.g. PPT slides, dashboards).

        These should NOT be wrapped in the portal article template.
        """
        lower = content.strip().lower()
        return (
            "<!doctype html" in lower[:100]
            or ("<html" in lower[:500] and "<body" in lower)
        )

    @staticmethod
    def _wrap_standalone_html(content: str, title: str) -> str:
        """Inject a minimal floating back-to-home link into standalone HTML pages.

        Preserves the original page layout completely — only adds a small
        fixed-position link so users can navigate back to the portal.
        """
        back_link_html = """
<div id="zmead-portal-back" style="position:fixed;top:12px;left:12px;z-index:99999;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;">
  <a href="/" style="display:inline-flex;align-items:center;gap:4px;padding:6px 14px;background:rgba(255,255,255,0.92);backdrop-filter:blur(8px);border:1px solid rgba(0,0,0,0.1);border-radius:8px;font-size:13px;font-weight:500;color:#475569;text-decoration:none;box-shadow:0 1px 3px rgba(0,0,0,0.1);transition:all 0.2s;"
     onmouseover="this.style.color='#4f46e5';this.style.borderColor='#6366f1'" onmouseout="this.style.color='#475569';this.style.borderColor='rgba(0,0,0,0.1)'">
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 12H5M12 19l-7-7 7-7"/></svg>
    Zmead Docs
  </a>
</div>
"""
        # Inject right after <body> tag
        import re as _re
        body_match = _re.search(r"(<body[^>]*>)", content, _re.IGNORECASE)
        if body_match:
            insert_pos = body_match.end()
            return content[:insert_pos] + back_link_html + content[insert_pos:]
        # Fallback: prepend
        return back_link_html + content

    def generate_article_html(
        self,
        item: KnowledgeItem,
        content: str,
        author_name: str,
    ) -> str:
        """Generate a full static HTML page for a single article.

        If the content is already a complete standalone HTML page (e.g. PPT slides,
        dashboards), it is published as-is with only a minimal back-link injected.
        """
        # Standalone HTML detection — skip portal template wrapping
        if self._is_standalone_html(content):
            return self._wrap_standalone_html(content, item.title)

        safe_title = html_mod.escape(item.title)
        safe_author = html_mod.escape(author_name)
        tags = item.tags or []
        tags_html = "".join(
            f'<span style="background:var(--color-tag-bg);color:var(--color-tag-text);padding:2px 12px;border-radius:9999px;font-size:0.75rem;font-weight:500;">{html_mod.escape(t)}</span>'
            for t in tags
        )
        published_date = (item.published_at or datetime.utcnow()).strftime("%B %d, %Y")
        description = self._make_description(content)
        safe_description = html_mod.escape(description)
        body_html = self._content_to_html(content)

        domain = self._portal_domain()
        portal_prefix = self._portal_prefix()
        cf_origin = settings.knowledge_public_prefix
        if domain and portal_prefix.startswith(cf_origin):
            url_path = portal_prefix[len(cf_origin):]
            canonical = f"https://{domain}{url_path}/articles/{item.id}"
        elif domain:
            canonical = f"https://{domain}/articles/{item.id}"
        else:
            canonical = ""

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{safe_title} | Zmead Docs</title>
<meta name="description" content="{safe_description}">
<meta name="author" content="{safe_author}">
<meta property="og:title" content="{safe_title}">
<meta property="og:description" content="{safe_description}">
<meta property="og:type" content="article">
{f'<meta property="og:url" content="{canonical}">' if canonical else ''}
{f'<link rel="canonical" href="{canonical}">' if canonical else ''}
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
{_PORTAL_CSS}
  .article-container {{ max-width: 780px; margin: 0 auto; padding: 2.5rem 1.5rem 4rem; }}
  .article-container h1 {{ font-size: 2.25rem; font-weight: 700; line-height: 1.3; margin-bottom: 0.75rem; }}
  .article-meta {{ display: flex; align-items: center; gap: 0.5rem; color: var(--color-text-muted); font-size: 0.875rem; margin-bottom: 1rem; }}
  .article-meta .author {{ font-weight: 600; color: var(--color-text-secondary); }}
  .article-tags {{ display: flex; gap: 0.5rem; flex-wrap: wrap; margin-bottom: 2rem; }}
  .article-body {{ font-size: 1.0625rem; line-height: 1.8; color: var(--color-text-secondary); }}
  .article-body h1, .article-body h2, .article-body h3 {{ color: var(--color-text); margin-top: 2rem; margin-bottom: 0.75rem; }}
  .article-body h2 {{ font-size: 1.5rem; font-weight: 600; }}
  .article-body h3 {{ font-size: 1.25rem; font-weight: 600; }}
  .article-body p {{ margin-bottom: 1rem; }}
  .article-body ul, .article-body ol {{ margin-bottom: 1rem; padding-left: 1.5rem; }}
  .article-body li {{ margin-bottom: 0.25rem; }}
  .article-body pre {{ background: #1e293b; color: #e2e8f0; padding: 1.25rem; border-radius: var(--radius-sm); overflow-x: auto; font-size: 0.875rem; margin-bottom: 1rem; }}
  .article-body code {{ font-size: 0.9em; background: #f1f5f9; padding: 2px 6px; border-radius: 4px; }}
  .article-body pre code {{ background: none; padding: 0; }}
  .article-body blockquote {{ border-left: 3px solid var(--color-primary); padding-left: 1rem; margin: 1rem 0; color: var(--color-text-muted); font-style: italic; }}
  .article-body a {{ color: var(--color-primary-dark); text-decoration: underline; text-underline-offset: 2px; }}
  .article-body img {{ max-width: 100%; height: auto; border-radius: var(--radius-sm); margin: 1rem 0; }}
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
    <div class="article-meta">
      <span class="author">{safe_author}</span>
      <span aria-hidden="true">&middot;</span>
      <time datetime="{(item.published_at or datetime.utcnow()).strftime('%Y-%m-%d')}">{published_date}</time>
    </div>
    <div class="article-tags">{tags_html}</div>
    <div class="article-body">{body_html}</div>
  </article>
</main>
{_FOOTER_HTML}
</body>
</html>"""

    # ------------------------------------------------------------------
    # Query helpers
    # ------------------------------------------------------------------

    async def _query_published_articles(self) -> list[KnowledgeItem]:
        """Return all portal-published articles ordered by published_at desc."""
        result = await self.db.execute(
            select(KnowledgeItem)
            .where(KnowledgeItem.portal_published.is_(True))
            .order_by(desc(KnowledgeItem.published_at))
        )
        return list(result.scalars().all())

    async def get_portal_articles(
        self,
        category: Optional[str] = None,
        query: Optional[str] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[KnowledgeItem]:
        """Query portal articles with optional category and text filters."""
        stmt = (
            select(KnowledgeItem)
            .where(KnowledgeItem.portal_published.is_(True))
        )
        if category:
            stmt = stmt.where(KnowledgeItem.portal_category == category)
        if query:
            like = f"%{query}%"
            stmt = stmt.where(KnowledgeItem.title.ilike(like))
        stmt = stmt.order_by(desc(KnowledgeItem.published_at)).limit(limit).offset(offset)
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def get_featured_articles(self, limit: int = 5) -> list[KnowledgeItem]:
        """Return featured portal articles."""
        result = await self.db.execute(
            select(KnowledgeItem)
            .where(
                KnowledgeItem.portal_published.is_(True),
                KnowledgeItem.portal_featured.is_(True),
            )
            .order_by(desc(KnowledgeItem.published_at))
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_related_articles(
        self, item_id: str, limit: int = 5
    ) -> list[KnowledgeItem]:
        """Find related articles based on tag similarity."""
        result = await self.db.execute(
            select(KnowledgeItem).where(KnowledgeItem.id == item_id)
        )
        source = result.scalar_one_or_none()
        if not source or not source.tags:
            return []

        result = await self.db.execute(
            select(KnowledgeItem)
            .where(
                KnowledgeItem.portal_published.is_(True),
                KnowledgeItem.id != item_id,
            )
        )
        candidates = list(result.scalars().all())

        source_tags = set(source.tags)
        scored = []
        for c in candidates:
            c_tags = set(c.tags) if c.tags else set()
            overlap = len(source_tags & c_tags)
            if overlap > 0:
                scored.append((overlap, c))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in scored[:limit]]

    async def get_categories_with_counts(self) -> list[dict]:
        """Return portal categories with article counts."""
        result = await self.db.execute(
            select(
                KnowledgeItem.portal_category,
                func.count(KnowledgeItem.id).label("cnt"),
            )
            .where(KnowledgeItem.portal_published.is_(True))
            .group_by(KnowledgeItem.portal_category)
        )
        rows = result.all()

        categories = []
        for cat_id, count in rows:
            if not cat_id:
                continue
            meta = PORTAL_CATEGORIES.get(cat_id, {})
            categories.append({
                "category_id": cat_id,
                "display_name": meta.get("display_name", cat_id),
                "description": meta.get("description", ""),
                "article_count": count,
            })
        return categories

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _make_description(content: str, max_len: int = 160) -> str:
        """Extract a short plain-text description from content."""
        text = re.sub(r"[#*_`>\[\]!]", "", content)
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) > max_len:
            text = text[: max_len - 3] + "..."
        return text

    @staticmethod
    def _content_to_html(content: str) -> str:
        """Convert markdown content to HTML.

        Handles headings, bold, italic, code blocks, inline code, links,
        images, blockquotes, lists, and paragraphs. Falls through to
        escaped <pre> for already-HTML content.
        """
        if "<html" in content.lower() or "<body" in content.lower():
            return content

        safe = html_mod.escape(content)

        # Fenced code blocks: ```lang\n...\n```
        safe = re.sub(
            r"```(\w*)\n(.*?)```",
            lambda m: f'<pre><code>{m.group(2)}</code></pre>',
            safe,
            flags=re.DOTALL,
        )

        # Headings
        safe = re.sub(r"^### (.+)$", r"<h3>\1</h3>", safe, flags=re.MULTILINE)
        safe = re.sub(r"^## (.+)$", r"<h2>\1</h2>", safe, flags=re.MULTILINE)
        safe = re.sub(r"^# (.+)$", r"<h1>\1</h1>", safe, flags=re.MULTILINE)

        # Bold and italic
        safe = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", safe)
        safe = re.sub(r"\*(.+?)\*", r"<em>\1</em>", safe)

        # Inline code
        safe = re.sub(r"`([^`]+)`", r"<code>\1</code>", safe)

        # Links: [text](url)
        safe = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', safe)

        # Images: ![alt](url)
        safe = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", r'<img src="\2" alt="\1">', safe)

        # Blockquotes
        safe = re.sub(
            r"^&gt; (.+)$", r"<blockquote>\1</blockquote>", safe, flags=re.MULTILINE
        )

        # Unordered lists (- item)
        safe = re.sub(r"^- (.+)$", r"<li>\1</li>", safe, flags=re.MULTILINE)
        safe = re.sub(r"(<li>.*?</li>\n?)+", r"<ul>\g<0></ul>", safe)

        # Paragraphs: double newlines
        parts = re.split(r"\n{2,}", safe)
        processed = []
        for part in parts:
            part = part.strip()
            if not part:
                continue
            # Don't wrap block elements in <p>
            if re.match(r"<(h[1-6]|ul|ol|pre|blockquote|div|table)", part):
                processed.append(part)
            else:
                # Convert single newlines to <br> within paragraphs
                part = part.replace("\n", "<br>")
                processed.append(f"<p>{part}</p>")

        return "\n".join(processed)

    def _build_index_html(
        self,
        featured: list[KnowledgeItem],
        latest: list[KnowledgeItem],
        total: int,
    ) -> str:
        """Build the portal index page with modern card-based layout."""
        featured_cards = self._article_cards_html(featured) if featured else ""
        latest_cards = self._article_cards_html(latest) if latest else ""

        # Category cards with icons
        cat_cards = ""
        for cid, meta in PORTAL_CATEGORIES.items():
            icon = meta.get("icon", "")
            cat_cards += f"""
            <a href="categories/{cid}/index.html" style="display:flex;flex-direction:column;gap:0.75rem;padding:1.5rem;background:var(--color-white);border:1px solid var(--color-border);border-radius:var(--radius-md);transition:box-shadow 0.2s,border-color 0.2s;cursor:pointer;text-decoration:none;" onmouseover="this.style.boxShadow='var(--shadow-md)';this.style.borderColor='var(--color-primary)'" onmouseout="this.style.boxShadow='none';this.style.borderColor='var(--color-border)'">
              <div style="width:40px;height:40px;display:flex;align-items:center;justify-content:center;background:linear-gradient(135deg,#6366f1,#8b5cf6);border-radius:var(--radius-sm);color:#fff;">{icon}</div>
              <div>
                <div style="font-weight:600;font-size:1rem;color:var(--color-text);">{html_mod.escape(meta["display_name"])}</div>
                <div style="font-size:0.8125rem;color:var(--color-text-muted);margin-top:0.25rem;line-height:1.5;">{html_mod.escape(meta["description"])}</div>
              </div>
            </a>"""

        # Empty state for when there are no articles yet
        empty_state = """
        <div style="text-align:center;padding:3rem 1rem;">
          <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="#94a3b8" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" style="margin:0 auto 1rem;">
            <path d="M19.5 14.25v-2.625a3.375 3.375 0 00-3.375-3.375h-1.5A1.125 1.125 0 0113.5 7.125v-1.5a3.375 3.375 0 00-3.375-3.375H8.25m0 12.75h7.5m-7.5 3H12M10.5 2.25H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 00-9-9z"/>
          </svg>
          <p style="color:var(--color-text-muted);font-size:0.9375rem;">No articles published yet. Check back soon.</p>
        </div>"""

        featured_section = f"""
        <section style="margin-bottom:3rem;">
          <h2 style="font-size:1.375rem;font-weight:600;margin-bottom:1.25rem;display:flex;align-items:center;gap:0.5rem;">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>
            Featured
          </h2>
          {featured_cards}
        </section>""" if featured else ""

        latest_section = f"""
        <section style="margin-bottom:3rem;">
          <h2 style="font-size:1.375rem;font-weight:600;margin-bottom:1.25rem;">Latest Articles</h2>
          {latest_cards if latest else empty_state}
        </section>"""

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Zmead Docs | Knowledge Portal</title>
<meta name="description" content="Zmead Knowledge Portal — Technical articles, AWS guides, best practices, and proof-of-concept showcases.">
<meta property="og:title" content="Zmead Docs">
<meta property="og:description" content="Technical articles, AWS guides, best practices, and PoC showcases.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
{_PORTAL_CSS}
</style>
</head>
<body>
{_NAV_HTML}

<!-- Hero -->
<header style="background:linear-gradient(135deg,#6366f1 0%,#8b5cf6 50%,#06b6d4 100%);padding:4rem 1.5rem;text-align:center;">
  <div style="max-width:700px;margin:0 auto;">
    <h1 style="font-size:2.5rem;font-weight:700;color:#fff;margin-bottom:0.75rem;line-height:1.2;">Zmead Knowledge Portal</h1>
    <p style="font-size:1.125rem;color:rgba(255,255,255,0.85);line-height:1.6;">Technical articles, architecture guides, and real-world case studies from the Zmead AI team.</p>
    <p style="margin-top:1rem;font-size:0.875rem;color:rgba(255,255,255,0.65);">{total} article{"s" if total != 1 else ""} published</p>
  </div>
</header>

<main style="max-width:1100px;margin:0 auto;padding:2.5rem 1.5rem;">

  <!-- Categories -->
  <section style="margin-bottom:3rem;">
    <h2 style="font-size:1.375rem;font-weight:600;margin-bottom:1.25rem;">Browse by Category</h2>
    <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:1rem;">
      {cat_cards}
    </div>
  </section>

  {featured_section}
  {latest_section}

</main>
{_FOOTER_HTML}
</body>
</html>"""

    def _build_category_html(self, cat_id: str, articles: list[KnowledgeItem]) -> str:
        """Build a category page with modern card layout."""
        meta = PORTAL_CATEGORIES.get(cat_id, {})
        display_name = html_mod.escape(meta.get("display_name", cat_id))
        description = html_mod.escape(meta.get("description", ""))
        cards = self._article_cards_html(articles, relative_prefix="../../") if articles else (
            '<p style="color:var(--color-text-muted);text-align:center;padding:2rem;">No articles in this category yet.</p>'
        )

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{display_name} | Zmead Docs</title>
<meta name="description" content="{description}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
{_PORTAL_CSS}
</style>
</head>
<body>
{_NAV_HTML}
<main style="max-width:1100px;margin:0 auto;padding:2.5rem 1.5rem;">
  <a href="/" style="display:inline-flex;align-items:center;gap:0.375rem;font-size:0.875rem;font-weight:500;color:var(--color-text-muted);margin-bottom:1.5rem;">
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 12H5M12 19l-7-7 7-7"/></svg>
    Back to Home
  </a>
  <h1 style="font-size:2rem;font-weight:700;margin-bottom:0.5rem;">{display_name}</h1>
  <p style="color:var(--color-text-muted);margin-bottom:2rem;font-size:1rem;">{description}</p>
  <p style="font-size:0.875rem;color:var(--color-text-muted);margin-bottom:1.5rem;">{len(articles)} article{"s" if len(articles) != 1 else ""}</p>
  {cards}
</main>
{_FOOTER_HTML}
</body>
</html>"""

    @staticmethod
    def _build_404_html() -> str:
        """Build a modern 404 page."""
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Page Not Found | Zmead Docs</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
{_PORTAL_CSS}
</style>
</head>
<body>
{_NAV_HTML}
<main style="max-width:600px;margin:0 auto;padding:6rem 1.5rem;text-align:center;">
  <div style="font-size:5rem;font-weight:700;background:linear-gradient(135deg,#6366f1,#8b5cf6);-webkit-background-clip:text;-webkit-text-fill-color:transparent;background-clip:text;margin-bottom:1rem;">404</div>
  <h1 style="font-size:1.5rem;font-weight:600;margin-bottom:0.75rem;">Page Not Found</h1>
  <p style="color:var(--color-text-muted);margin-bottom:2rem;">The page you're looking for doesn't exist or has been moved.</p>
  <a href="/" style="display:inline-flex;align-items:center;gap:0.5rem;padding:0.625rem 1.5rem;background:linear-gradient(135deg,#6366f1,#8b5cf6);color:#fff;border-radius:var(--radius-sm);font-weight:500;font-size:0.9375rem;transition:opacity 0.2s;cursor:pointer;" onmouseover="this.style.opacity='0.9'" onmouseout="this.style.opacity='1'">
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 12H5M12 19l-7-7 7-7"/></svg>
    Back to Home
  </a>
</main>
{_FOOTER_HTML}
</body>
</html>"""

    @staticmethod
    def _article_cards_html(articles: list[KnowledgeItem], relative_prefix: str = "") -> str:
        """Render articles as modern card grid."""
        cards = []
        for a in articles:
            title = html_mod.escape(a.title)
            author = html_mod.escape(a.author_name or "Anonymous")
            date = ""
            if a.published_at or a.created_at:
                date = (a.published_at or a.created_at).strftime("%b %d, %Y")
            cat = a.portal_category or ""
            cat_meta = PORTAL_CATEGORIES.get(cat, {})
            cat_label = html_mod.escape(cat_meta.get("display_name", cat))

            tags_html = ""
            if a.tags:
                for t in a.tags[:3]:
                    tags_html += f'<span style="background:var(--color-tag-bg);color:var(--color-tag-text);padding:1px 8px;border-radius:9999px;font-size:0.6875rem;font-weight:500;">{html_mod.escape(t)}</span>'

            cards.append(f"""
            <a href="{relative_prefix}articles/{a.id}/index.html" style="display:block;padding:1.25rem 1.5rem;background:var(--color-white);border:1px solid var(--color-border);border-radius:var(--radius-md);transition:box-shadow 0.2s,border-color 0.2s;cursor:pointer;text-decoration:none;" onmouseover="this.style.boxShadow='var(--shadow-md)';this.style.borderColor='var(--color-primary)'" onmouseout="this.style.boxShadow='none';this.style.borderColor='var(--color-border)'">
              <div style="display:flex;align-items:center;gap:0.5rem;margin-bottom:0.5rem;">
                {f'<span style="font-size:0.6875rem;font-weight:500;color:var(--color-primary-dark);background:#ede9fe;padding:1px 8px;border-radius:9999px;">{cat_label}</span>' if cat_label else ''}
                <span style="font-size:0.75rem;color:var(--color-text-muted);">{date}</span>
              </div>
              <div style="font-weight:600;font-size:1rem;color:var(--color-text);margin-bottom:0.375rem;line-height:1.4;">{title}</div>
              <div style="display:flex;align-items:center;justify-content:space-between;gap:0.5rem;">
                <span style="font-size:0.8125rem;color:var(--color-text-muted);">By {author}</span>
                <div style="display:flex;gap:0.375rem;">{tags_html}</div>
              </div>
            </a>""")

        return f'<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:1rem;">{"".join(cards)}</div>'

    # Keep backward-compatible alias
    @staticmethod
    def _article_list_html(articles: list[KnowledgeItem], relative_prefix: str = "") -> str:
        """Render articles as HTML cards (alias for _article_cards_html)."""
        return KnowledgePortalService._article_cards_html(articles, relative_prefix)
