"""Knowledge Base tool - calls backend API instead of direct DB access."""

import json
import logging
from typing import Optional

from strands import tool

from app.agent.tools.api_client import get_api_client

logger = logging.getLogger(__name__)


class KnowledgeBaseTool:
    """Agent tool for knowledge base operations via backend API."""

    def __init__(self, user_id: str, conversation_id: str, **kwargs):
        self.user_id = user_id
        self.conversation_id = conversation_id
        self.api = get_api_client(user_id)

    @tool
    def save_knowledge(
        self,
        title: str,
        content: str,
        tags: Optional[list] = None,
        source_url: Optional[str] = None,
    ) -> str:
        """Save a knowledge item to the personal knowledge base.

        Args:
            title: Title of the knowledge item.
            content: The content to save (text or markdown).
            tags: Optional list of tags for categorization.
            source_url: Optional source URL if imported from web.

        Returns:
            JSON with saved item details including id and title.
        """
        try:
            body = {"title": title, "content": content}
            if tags:
                body["tags"] = tags
            if source_url:
                body["source_url"] = source_url
            if self.conversation_id:
                body["conversation_id"] = self.conversation_id

            result = self.api.post("/knowledge", json=body)
            return json.dumps({
                "success": True,
                "id": result.get("id"),
                "title": result.get("title"),
                "tags": result.get("tags"),
            }, ensure_ascii=False)
        except Exception as e:
            logger.error(f"save_knowledge error: {e}", exc_info=True)
            return json.dumps({"error": str(e)}, ensure_ascii=False)

    @tool
    def search_knowledge(
        self,
        query: str,
        tags: Optional[list] = None,
        limit: int = 10,
    ) -> str:
        """Search the personal knowledge base.

        Args:
            query: Search query text.
            tags: Optional tags to filter by.
            limit: Maximum number of results.

        Returns:
            JSON list of matching knowledge items.
        """
        try:
            params = {"q": query, "limit": limit}
            if tags:
                params["tags"] = ",".join(tags)

            items = self.api.get("/knowledge", params=params)
            return json.dumps({
                "results": [
                    {
                        "id": item.get("id"),
                        "title": item.get("title"),
                        "content_type": item.get("content_type"),
                        "tags": item.get("tags"),
                        "source_type": item.get("source_type"),
                        "publish_status": item.get("publish_status"),
                        "created_at": item.get("created_at"),
                    }
                    for item in items
                ],
                "count": len(items),
            }, ensure_ascii=False)
        except Exception as e:
            logger.error(f"search_knowledge error: {e}", exc_info=True)
            return json.dumps({"error": str(e)}, ensure_ascii=False)

    @tool
    def delete_knowledge(self, item_id: str) -> str:
        """Delete a knowledge item from the personal knowledge base.

        Args:
            item_id: The ID of the knowledge item to delete.

        Returns:
            JSON with success status.
        """
        try:
            result = self.api.delete(f"/knowledge/{item_id}")
            return json.dumps({"success": result.get("success", True)}, ensure_ascii=False)
        except Exception as e:
            logger.error(f"delete_knowledge error: {e}", exc_info=True)
            return json.dumps({"error": str(e)}, ensure_ascii=False)

    @tool
    def import_url(self, url: str) -> str:
        """Import content from a URL into the knowledge base.

        Args:
            url: The URL to fetch and import.

        Returns:
            JSON with imported item details.
        """
        try:
            result = self.api.post("/knowledge/import-url", json={"url": url})
            return json.dumps({
                "success": True,
                "id": result.get("id"),
                "title": result.get("title"),
                "source_url": result.get("source_url"),
            }, ensure_ascii=False)
        except Exception as e:
            logger.error(f"import_url error: {e}", exc_info=True)
            return json.dumps({"error": str(e)}, ensure_ascii=False)

    @tool
    def publish_knowledge(self, item_id: str) -> str:
        """Publish a knowledge item to the internet via CloudFront.

        Args:
            item_id: The ID of the knowledge item to publish.

        Returns:
            JSON with the public URL.
        """
        try:
            result = self.api.post(f"/knowledge/{item_id}/publish")
            return json.dumps({
                "success": True,
                "publish_url": result.get("publish_url"),
            }, ensure_ascii=False)
        except Exception as e:
            logger.error(f"publish_knowledge error: {e}", exc_info=True)
            return json.dumps({"error": str(e)}, ensure_ascii=False)

    @tool
    def unpublish_knowledge(self, item_id: str) -> str:
        """Unpublish a knowledge item, removing public access.

        Args:
            item_id: The ID of the knowledge item to unpublish.

        Returns:
            JSON with success status.
        """
        try:
            result = self.api.post(f"/knowledge/{item_id}/unpublish")
            return json.dumps({"success": result.get("success", True)}, ensure_ascii=False)
        except Exception as e:
            logger.error(f"unpublish_knowledge error: {e}", exc_info=True)
            return json.dumps({"error": str(e)}, ensure_ascii=False)
