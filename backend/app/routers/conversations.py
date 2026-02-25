"""Conversation router for CRUD operations."""

from fastapi import APIRouter, Depends, HTTPException, status
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.conversation import (
    CreateConversationRequest,
    ConversationResponse,
    ConversationListResponse,
    ConversationDetailResponse,
    MessageResponse,
)
from app.core.database import get_db
from app.core.auth import get_current_user, AuthenticatedUser
from app.core.s3 import get_s3_storage, S3Storage
from app.services.conversation import ConversationService

router = APIRouter(prefix="/conversations", tags=["conversations"])


async def get_conversation_service(
    db: AsyncSession = Depends(get_db),
) -> ConversationService:
    """Dependency to get conversation service."""
    return ConversationService(db)


def conversation_to_response(conversation) -> ConversationResponse:
    """Convert Conversation model to response schema."""
    return ConversationResponse(
        id=conversation.id,
        user_id=conversation.user_id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        status=conversation.status.value,
        task_status=conversation.task_status.value if conversation.task_status else None,
    )


def message_to_response(message) -> MessageResponse:
    """Convert Message model to response schema."""
    return MessageResponse(
        id=message.id,
        conversation_id=message.conversation_id,
        role=message.role.value,
        content=message.content,
        files=message.files,
        uploaded_files=message.uploaded_files,
        execution_data=message.execution_data,
        created_at=message.created_at,
    )


@router.post("", response_model=ConversationResponse)
async def create_conversation(
    request: CreateConversationRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: ConversationService = Depends(get_conversation_service),
):
    """
    Create a new conversation.
    
    Creates a new conversation for the authenticated user. Optionally accepts
    a template_id to pre-fill the conversation with template context.
    """
    conversation = await service.create_conversation(
        user_id=current_user.user_id,
        template_id=request.template_id,
    )
    
    return conversation_to_response(conversation)


@router.get("", response_model=ConversationListResponse)
async def list_conversations(
    next_token: Optional[str] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: ConversationService = Depends(get_conversation_service),
):
    """
    List all conversations for the current user.
    
    Returns conversations sorted by most recent first. Supports pagination
    via the next_token parameter.
    """
    # Parse offset from next_token
    offset = int(next_token) if next_token else 0
    
    conversations, new_next_token = await service.list_conversations(
        user_id=current_user.user_id,
        offset=offset,
    )
    
    return ConversationListResponse(
        conversations=[conversation_to_response(c) for c in conversations],
        next_token=new_next_token,
    )


@router.get("/{conversation_id}", response_model=ConversationDetailResponse)
async def get_conversation(
    conversation_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: ConversationService = Depends(get_conversation_service),
):
    """
    Get a specific conversation with all messages.
    
    Returns the conversation details along with all messages in chronological order.
    """
    conversation = await service.get_conversation_with_messages(
        conversation_id=conversation_id,
        user_id=current_user.user_id,
    )
    
    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    
    # Sort messages by created_at
    messages = sorted(conversation.messages, key=lambda m: m.created_at)
    
    return ConversationDetailResponse(
        conversation=conversation_to_response(conversation),
        messages=[message_to_response(m) for m in messages],
    )


@router.delete("/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: ConversationService = Depends(get_conversation_service),
    s3_storage: S3Storage = Depends(get_s3_storage),
):
    """
    Delete a conversation and all associated data.
    
    Removes the conversation, all messages, and all deliverables from both
    the database and S3 storage.
    """
    # First check if conversation exists
    conversation = await service.get_conversation(
        conversation_id=conversation_id,
        user_id=current_user.user_id,
    )
    
    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    
    # Delete S3 files for this conversation
    s3_prefix = f"{current_user.user_id}/{conversation_id}/"
    await s3_storage.delete_directory(s3_prefix)
    
    # Delete from database (cascades to messages and deliverables)
    deleted = await service.delete_conversation(
        conversation_id=conversation_id,
        user_id=current_user.user_id,
    )
    
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete conversation",
        )
    
    return {"success": True}
