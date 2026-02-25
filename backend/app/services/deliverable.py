"""Deliverable service for managing user deliverables."""

import uuid
from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from app.models.deliverable import Deliverable, DeliverableType


class DeliverableService:
    """Service for deliverable CRUD operations."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def create_deliverable(
        self,
        user_id: str,
        conversation_id: str,
        name: str,
        deliverable_type: str,
        s3_key: str,
        size: int,
        content_type: str,
    ) -> Deliverable:
        """
        Create a new deliverable record.
        
        Args:
            user_id: The user's ID
            conversation_id: The conversation ID
            name: Display name for the deliverable
            deliverable_type: Type of deliverable (image, video, document, webpage)
            s3_key: S3 key where the file is stored
            size: File size in bytes
            content_type: MIME type of the file
        
        Returns:
            The created Deliverable object
        """
        # Map string type to enum
        type_map = {
            "image": DeliverableType.IMAGE,
            "video": DeliverableType.VIDEO,
            "document": DeliverableType.DOCUMENT,
            "webpage": DeliverableType.WEBPAGE,
        }
        dtype = type_map.get(deliverable_type.lower(), DeliverableType.DOCUMENT)
        
        deliverable = Deliverable(
            id=str(uuid.uuid4()),
            user_id=user_id,
            conversation_id=conversation_id,
            name=name,
            type=dtype,
            s3_key=s3_key,
            size=size,
            content_type=content_type,
        )
        
        self.db.add(deliverable)
        await self.db.commit()
        await self.db.refresh(deliverable)
        
        return deliverable
    
    async def get_deliverable(
        self,
        deliverable_id: str,
        user_id: str,
    ) -> Optional[Deliverable]:
        """
        Get a deliverable by ID, ensuring it belongs to the user.
        
        Args:
            deliverable_id: The deliverable ID
            user_id: The user's ID (for ownership verification)
        
        Returns:
            The Deliverable object or None if not found
        """
        result = await self.db.execute(
            select(Deliverable)
            .where(Deliverable.id == deliverable_id)
            .where(Deliverable.user_id == user_id)
        )
        return result.scalar_one_or_none()
    
    async def list_deliverables(
        self,
        user_id: str,
        conversation_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[List[Deliverable], Optional[str]]:
        """
        List deliverables for a user, optionally filtered by conversation.
        
        Args:
            user_id: The user's ID
            conversation_id: Optional conversation ID to filter by
            limit: Maximum number of deliverables to return
            offset: Number of deliverables to skip (for pagination)
        
        Returns:
            Tuple of (list of deliverables, next_token or None)
        """
        query = select(Deliverable).where(Deliverable.user_id == user_id)
        
        if conversation_id:
            query = query.where(Deliverable.conversation_id == conversation_id)
        
        query = query.order_by(desc(Deliverable.created_at)).limit(limit + 1).offset(offset)
        
        result = await self.db.execute(query)
        deliverables = list(result.scalars().all())
        
        # Check if there are more results
        next_token = None
        if len(deliverables) > limit:
            deliverables = deliverables[:limit]
            next_token = str(offset + limit)
        
        return deliverables, next_token
    
    async def delete_deliverable(
        self,
        deliverable_id: str,
        user_id: str,
    ) -> Optional[Deliverable]:
        """
        Delete a deliverable.
        
        Args:
            deliverable_id: The deliverable ID
            user_id: The user's ID (for ownership verification)
        
        Returns:
            The deleted Deliverable object (for S3 cleanup) or None if not found
        """
        deliverable = await self.get_deliverable(deliverable_id, user_id)
        if deliverable is None:
            return None
        
        # Store the deliverable info before deletion for S3 cleanup
        await self.db.delete(deliverable)
        await self.db.flush()
        
        return deliverable
