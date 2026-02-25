"""Conversation service for managing conversations and messages."""

import logging
from typing import Optional, List
from uuid import uuid4
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, delete
from sqlalchemy.orm import selectinload

from app.models.conversation import Conversation, ConversationStatus, TaskStatus
from app.models.message import Message, MessageRole
from app.services.template import get_template_service

logger = logging.getLogger(__name__)


class ConversationService:
    """Service for conversation CRUD operations."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def create_conversation(
        self,
        user_id: str,
        title: str = "New Conversation",
        template_id: Optional[str] = None,
    ) -> Conversation:
        """
        Create a new conversation for a user.
        
        Args:
            user_id: The user's ID
            title: Conversation title (default: "New Conversation")
            template_id: Optional template ID to pre-fill conversation
        
        Returns:
            The created Conversation object
        """
        # If template_id provided, get template and use its name as title
        template = None
        if template_id:
            template_service = get_template_service()
            template = template_service.get_template(template_id)
            if template:
                title = template.name
        
        conversation = Conversation(
            id=str(uuid4()),
            user_id=user_id,
            title=title,
            status=ConversationStatus.ACTIVE,
        )
        
        self.db.add(conversation)
        await self.db.flush()
        await self.db.refresh(conversation)
        
        # If template has initial_prompt, add it as the first user message
        if template and template.initial_prompt:
            initial_message = Message(
                id=str(uuid4()),
                conversation_id=conversation.id,
                role=MessageRole.USER,
                content=template.initial_prompt,
            )
            self.db.add(initial_message)
            await self.db.flush()
        
        return conversation
    
    async def get_conversation(
        self,
        conversation_id: str,
        user_id: str,
    ) -> Optional[Conversation]:
        """
        Get a conversation by ID, ensuring it belongs to the user.
        
        Args:
            conversation_id: The conversation ID
            user_id: The user's ID (for ownership verification)
        
        Returns:
            The Conversation object or None if not found
        """
        result = await self.db.execute(
            select(Conversation)
            .where(Conversation.id == conversation_id)
            .where(Conversation.user_id == user_id)
        )
        return result.scalar_one_or_none()
    
    async def get_conversation_with_messages(
        self,
        conversation_id: str,
        user_id: str,
    ) -> Optional[Conversation]:
        """
        Get a conversation with all its messages.
        
        Args:
            conversation_id: The conversation ID
            user_id: The user's ID (for ownership verification)
        
        Returns:
            The Conversation object with messages loaded, or None
        """
        result = await self.db.execute(
            select(Conversation)
            .options(selectinload(Conversation.messages))
            .where(Conversation.id == conversation_id)
            .where(Conversation.user_id == user_id)
        )
        return result.scalar_one_or_none()
    
    async def list_conversations(
        self,
        user_id: str,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[List[Conversation], Optional[str]]:
        """
        List conversations for a user, sorted by most recent.
        
        Args:
            user_id: The user's ID
            limit: Maximum number of conversations to return
            offset: Number of conversations to skip (for pagination)
        
        Returns:
            Tuple of (list of conversations, next_token or None)
        """
        # Get conversations sorted by updated_at descending
        result = await self.db.execute(
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(desc(Conversation.updated_at))
            .limit(limit + 1)  # Fetch one extra to check if there are more
            .offset(offset)
        )
        conversations = list(result.scalars().all())
        
        # Check if there are more results
        next_token = None
        if len(conversations) > limit:
            conversations = conversations[:limit]
            next_token = str(offset + limit)
        
        return conversations, next_token
    
    async def delete_conversation(
        self,
        conversation_id: str,
        user_id: str,
    ) -> bool:
        """
        Delete a conversation and all associated data.
        
        Args:
            conversation_id: The conversation ID
            user_id: The user's ID (for ownership verification)
        
        Returns:
            True if deleted, False if not found
        """
        # First verify the conversation exists and belongs to user
        conversation = await self.get_conversation(conversation_id, user_id)
        if conversation is None:
            return False
        
        # Delete the conversation (cascades to messages and deliverables)
        await self.db.delete(conversation)
        await self.db.flush()
        
        return True
    
    async def update_conversation_title(
        self,
        conversation_id: str,
        user_id: str,
        title: str,
    ) -> Optional[Conversation]:
        """
        Update a conversation's title.
        
        Args:
            conversation_id: The conversation ID
            user_id: The user's ID (for ownership verification)
            title: The new title
        
        Returns:
            The updated Conversation or None if not found
        """
        conversation = await self.get_conversation(conversation_id, user_id)
        if conversation is None:
            return None
        
        conversation.title = title
        await self.db.flush()
        await self.db.refresh(conversation)
        
        return conversation
    
    async def update_task_status(
        self,
        conversation_id: str,
        task_status: Optional[TaskStatus],
        task_id: Optional[str] = None,
    ) -> Optional[Conversation]:
        """
        Update a conversation's task status.
        
        Args:
            conversation_id: The conversation ID
            task_status: The new task status
            task_id: Optional task ID
        
        Returns:
            The updated Conversation or None if not found
        """
        result = await self.db.execute(
            select(Conversation).where(Conversation.id == conversation_id)
        )
        conversation = result.scalar_one_or_none()
        
        if conversation is None:
            return None
        
        conversation.task_status = task_status
        if task_id is not None:
            conversation.task_id = task_id
        
        await self.db.flush()
        await self.db.refresh(conversation)
        
        return conversation
    
    async def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        files: Optional[List[str]] = None,
        uploaded_files: Optional[List[dict]] = None,
        execution_data: Optional[dict] = None,
    ) -> Message:
        """
        Add a message to a conversation.
        
        Args:
            conversation_id: The conversation ID
            role: Message role ('user' or 'assistant')
            content: Message content
            files: Optional list of file IDs (legacy)
            uploaded_files: Optional list of uploaded file info dicts with id, filename, content_type, size, url
            execution_data: Optional execution data (steps, tool calls, etc.)
        
        Returns:
            The created Message object
        """
        message = Message(
            id=str(uuid4()),
            conversation_id=conversation_id,
            role=MessageRole(role),
            content=content,
            files=files,
            uploaded_files=uploaded_files,
            execution_data=execution_data,
        )
        
        self.db.add(message)
        await self.db.flush()
        await self.db.refresh(message)
        
        return message
    async def ensure_conversation_exists(
        self,
        conversation_id: str,
        user_id: str,
        title: str = "New Conversation",
    ) -> Conversation:
        """
        Ensure a conversation exists, creating it if necessary.

        This prevents foreign key constraint errors when saving messages
        to conversations that may not have been persisted yet.

        Args:
            conversation_id: The conversation ID
            user_id: The user's ID
            title: Default title if creating new

        Returns:
            The existing or newly created Conversation
        """
        conversation = await self.get_conversation(conversation_id, user_id)
        if conversation is not None:
            return conversation

        # Conversation doesn't exist — create it
        try:
            from app.models.conversation import ConversationStatus
            conversation = Conversation(
                id=conversation_id,
                user_id=user_id,
                title=title,
                status=ConversationStatus.ACTIVE,
            )
            self.db.add(conversation)
            await self.db.flush()
            await self.db.refresh(conversation)
            logger.info(f"ensure_conversation_exists: created conversation {conversation_id} for user {user_id}")
            return conversation
        except Exception as e:
            await self.db.rollback()
            # Another request may have created it concurrently — try fetching again
            conversation = await self.get_conversation(conversation_id, user_id)
            if conversation is not None:
                return conversation
            logger.warning(f"ensure_conversation_exists: failed for {conversation_id}: {e}")
            raise


    
    async def get_messages(
        self,
        conversation_id: str,
        limit: int = 100,
    ) -> List[Message]:
        """
        Get messages for a conversation.
        
        Args:
            conversation_id: The conversation ID
            limit: Maximum number of messages to return
        
        Returns:
            List of Message objects
        """
        result = await self.db.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at)
            .limit(limit)
        )
        return list(result.scalars().all())
