"""File upload router for handling file uploads to S3."""

from fastapi import APIRouter, UploadFile, File, Depends, HTTPException, status, Form
from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.upload import UploadResponse, MultiUploadResponse
from app.core.auth import get_current_user, AuthenticatedUser
from app.core.s3 import get_s3_storage, S3Storage
from app.core.database import get_db
from app.core.exceptions import FileTooLargeError, UnsupportedFileTypeError
from app.services.conversation import ConversationService

router = APIRouter(prefix="/upload", tags=["upload"])

# Maximum file size: 200MB
MAX_FILE_SIZE = 200 * 1024 * 1024  # 200MB in bytes


async def get_conversation_service(
    db: AsyncSession = Depends(get_db),
) -> ConversationService:
    """Dependency to get conversation service."""
    return ConversationService(db)


def validate_file_type(filename: str, s3_storage: S3Storage) -> None:
    """
    Validate that the file type is supported.
    
    Raises UnsupportedFileTypeError if the file type is not supported.
    """
    if not s3_storage.is_supported_type(filename):
        supported = s3_storage.get_supported_extensions()
        raise UnsupportedFileTypeError(supported_types=supported)


async def validate_file_size(file: UploadFile) -> int:
    """
    Validate that the file size is within limits.
    
    Returns the file size in bytes.
    Raises FileTooLargeError if the file exceeds 200MB.
    """
    # Read file content to get actual size
    content = await file.read()
    size = len(content)
    
    if size > MAX_FILE_SIZE:
        raise FileTooLargeError(max_size_mb=200)
    
    # Reset file position for later reading
    await file.seek(0)
    
    return size


@router.post("", response_model=UploadResponse)
async def upload_file(
    file: UploadFile = File(...),
    conversation_id: str = Form(...),
    current_user: AuthenticatedUser = Depends(get_current_user),
    s3_storage: S3Storage = Depends(get_s3_storage),
    conversation_service: ConversationService = Depends(get_conversation_service),
):
    """
    Upload a single file.
    
    Validates file type and size, then uploads to S3 under the user's
    directory structure: {user_id}/{conversation_id}/uploads/{file_id}.{ext}
    
    Supported file types:
    - Documents: PDF, Word (doc, docx), Excel (xls, xlsx), PowerPoint (ppt, pptx), CSV, JSON, Markdown
    - Images: JPG, JPEG, PNG, GIF, WebP, SVG
    - Videos: MP4, WebM, MOV, AVI
    
    Maximum file size: 200MB
    """
    # Verify conversation exists and belongs to user
    conversation = await conversation_service.get_conversation(
        conversation_id=conversation_id,
        user_id=current_user.user_id,
    )
    
    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    
    # Validate file type
    filename = file.filename or "unnamed"
    validate_file_type(filename, s3_storage)
    
    # Validate file size
    await validate_file_size(file)
    
    # Upload to S3
    result = await s3_storage.upload_file(
        file_data=file.file,
        filename=filename,
        user_id=current_user.user_id,
        conversation_id=conversation_id,
        category="uploads",
    )
    
    return UploadResponse(
        id=result["id"],
        filename=filename,
        content_type=result["content_type"],
        size=result["size"],
        url=result["url"],
    )


@router.post("/multiple", response_model=MultiUploadResponse)
async def upload_multiple_files(
    files: List[UploadFile] = File(...),
    conversation_id: str = Form(...),
    current_user: AuthenticatedUser = Depends(get_current_user),
    s3_storage: S3Storage = Depends(get_s3_storage),
    conversation_service: ConversationService = Depends(get_conversation_service),
):
    """
    Upload multiple files at once.
    
    Validates each file's type and size, then uploads to S3.
    Returns successful uploads and any failures separately.
    
    Supported file types:
    - Documents: PDF, Word (doc, docx), Excel (xls, xlsx), PowerPoint (ppt, pptx), CSV, JSON, Markdown
    - Images: JPG, JPEG, PNG, GIF, WebP, SVG
    - Videos: MP4, WebM, MOV, AVI
    
    Maximum file size per file: 200MB
    """
    # Verify conversation exists and belongs to user
    conversation = await conversation_service.get_conversation(
        conversation_id=conversation_id,
        user_id=current_user.user_id,
    )
    
    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    
    successful_uploads: List[UploadResponse] = []
    failed_uploads: List[dict] = []
    
    for file in files:
        filename = file.filename or "unnamed"
        
        try:
            # Validate file type
            validate_file_type(filename, s3_storage)
            
            # Validate file size
            await validate_file_size(file)
            
            # Upload to S3
            result = await s3_storage.upload_file(
                file_data=file.file,
                filename=filename,
                user_id=current_user.user_id,
                conversation_id=conversation_id,
                category="uploads",
            )
            
            successful_uploads.append(UploadResponse(
                id=result["id"],
                filename=filename,
                content_type=result["content_type"],
                size=result["size"],
                url=result["url"],
            ))
            
        except UnsupportedFileTypeError as e:
            failed_uploads.append({
                "filename": filename,
                "error": e.detail,
            })
        except FileTooLargeError as e:
            failed_uploads.append({
                "filename": filename,
                "error": e.detail,
            })
        except Exception as e:
            failed_uploads.append({
                "filename": filename,
                "error": f"Upload failed: {str(e)}",
            })
    
    return MultiUploadResponse(
        files=successful_uploads,
        failed=failed_uploads,
    )


@router.get("/supported-types")
async def get_supported_types(
    s3_storage: S3Storage = Depends(get_s3_storage),
):
    """
    Get list of supported file types for upload.
    
    Returns the list of supported file extensions and their MIME types.
    """
    return {
        "extensions": s3_storage.get_supported_extensions(),
        "max_size_mb": 200,
        "max_size_bytes": MAX_FILE_SIZE,
    }
