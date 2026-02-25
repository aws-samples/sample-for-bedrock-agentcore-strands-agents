"""Library router for managing deliverables."""

from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.responses import RedirectResponse, Response
from typing import Optional
from datetime import timedelta
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.deliverable import DeliverableResponse, LibraryResponse
from app.core.database import get_db
from app.core.auth import get_current_user, AuthenticatedUser
from app.core.s3 import get_s3_storage, S3Storage
from app.core.config import get_settings
from app.services.deliverable import DeliverableService

router = APIRouter(prefix="/library", tags=["library"])
settings = get_settings()


async def get_deliverable_service(
    db: AsyncSession = Depends(get_db),
) -> DeliverableService:
    """Dependency to get deliverable service."""
    return DeliverableService(db)


def deliverable_to_response(deliverable, s3_storage: S3Storage) -> DeliverableResponse:
    """Convert Deliverable model to response schema."""
    # Generate URL for the deliverable
    url = f"https://{settings.s3_bucket_name}.s3.{settings.s3_region}.amazonaws.com/{deliverable.s3_key}"
    
    # Generate preview URL for images
    preview_url = None
    if deliverable.type.value == "image":
        preview_url = url
    
    return DeliverableResponse(
        id=deliverable.id,
        conversation_id=deliverable.conversation_id,
        name=deliverable.name,
        type=deliverable.type.value,
        url=url,
        preview_url=preview_url,
        size=deliverable.size,
        created_at=deliverable.created_at,
    )


@router.get("", response_model=LibraryResponse)
async def list_deliverables(
    next_token: Optional[str] = None,
    conversation_id: Optional[str] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: DeliverableService = Depends(get_deliverable_service),
    s3_storage: S3Storage = Depends(get_s3_storage),
):
    """
    List all deliverables for the current user.
    
    Returns deliverables organized by conversation and date. Supports pagination
    via the next_token parameter and optional filtering by conversation_id.
    """
    # Parse offset from next_token
    offset = int(next_token) if next_token else 0
    
    deliverables, new_next_token = await service.list_deliverables(
        user_id=current_user.user_id,
        conversation_id=conversation_id,
        offset=offset,
    )
    
    return LibraryResponse(
        deliverables=[deliverable_to_response(d, s3_storage) for d in deliverables],
        next_token=new_next_token,
    )


@router.get("/{deliverable_id}", response_model=DeliverableResponse)
async def get_deliverable(
    deliverable_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: DeliverableService = Depends(get_deliverable_service),
    s3_storage: S3Storage = Depends(get_s3_storage),
):
    """
    Get a specific deliverable.
    
    Returns the deliverable details including type, name, and access URL.
    """
    deliverable = await service.get_deliverable(
        deliverable_id=deliverable_id,
        user_id=current_user.user_id,
    )
    
    if deliverable is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deliverable not found",
        )
    
    return deliverable_to_response(deliverable, s3_storage)


@router.get("/{deliverable_id}/download")
async def download_deliverable(
    deliverable_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: DeliverableService = Depends(get_deliverable_service),
    s3_storage: S3Storage = Depends(get_s3_storage),
):
    """
    Get presigned URL for downloading a deliverable.
    
    Returns a redirect to a presigned S3 URL that allows direct download
    of the file. The URL is valid for 1 hour.
    """
    deliverable = await service.get_deliverable(
        deliverable_id=deliverable_id,
        user_id=current_user.user_id,
    )
    
    if deliverable is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deliverable not found",
        )
    
    # Generate presigned URL for download
    presigned_url = s3_storage.generate_presigned_url(
        s3_key=deliverable.s3_key,
        for_download=True,
    )
    
    return {"url": presigned_url}


@router.delete("/{deliverable_id}")
async def delete_deliverable(
    deliverable_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: DeliverableService = Depends(get_deliverable_service),
    s3_storage: S3Storage = Depends(get_s3_storage),
):
    """
    Delete a deliverable.
    
    Removes the deliverable from both the database and S3 storage.
    """
    # Delete from database and get the deliverable info for S3 cleanup
    deliverable = await service.delete_deliverable(
        deliverable_id=deliverable_id,
        user_id=current_user.user_id,
    )
    
    if deliverable is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deliverable not found",
        )
    
    # Delete from S3
    await s3_storage.delete_file(deliverable.s3_key)
    
    return {"success": True}


class PresignedUrlRequest(BaseModel):
    """Request for presigned URL."""
    s3_key: str
    expiration_hours: Optional[int] = 1
    for_download: Optional[bool] = False


class PresignedUploadRequest(BaseModel):
    """Request for presigned upload URL."""
    filename: str
    content_type: str
    conversation_id: str


class PresignedUploadResponse(BaseModel):
    """Response with presigned upload URL and fields."""
    url: str
    fields: dict
    s3_key: str
    file_url: str


class PresignedUrlResponse(BaseModel):
    """Response with presigned URL."""
    url: str
    expires_in_seconds: int


@router.post("/presign-upload", response_model=PresignedUploadResponse)
async def get_presigned_upload_url(
    request: PresignedUploadRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    s3_storage: S3Storage = Depends(get_s3_storage),
):
    """
    Get a presigned URL for direct upload to S3.
    
    The frontend should call this endpoint to get upload credentials,
    then upload directly to S3 without going through the backend.
    
    Args:
        filename: Original filename
        content_type: MIME type of the file
        conversation_id: Conversation ID for organizing files
    
    Returns:
        Presigned POST URL, form fields, S3 key, and final file URL
    """
    import uuid
    
    # Generate S3 key
    file_id = str(uuid.uuid4())
    ext = request.filename.rsplit(".", 1)[-1].lower() if "." in request.filename else ""
    s3_key = f"{current_user.user_id}/{request.conversation_id}/uploads/{file_id}.{ext}"
    
    try:
        presigned_data = s3_storage.generate_presigned_upload_url(
            s3_key=s3_key,
            content_type=request.content_type,
            expiration=timedelta(hours=1),
        )
        
        # Generate the final file URL
        # nosemgrep: tainted-url-host — bucket name and region are from server config, not user input
        file_url = f"https://{settings.s3_bucket_name}.s3.{settings.s3_region}.amazonaws.com/{s3_key}"
        
        return PresignedUploadResponse(
            url=presigned_data["url"],
            fields=presigned_data["fields"],
            s3_key=s3_key,
            file_url=file_url,
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate presigned upload URL: {str(e)}",
        )


@router.post("/presign", response_model=PresignedUrlResponse)
async def get_presigned_url(
    request: PresignedUrlRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    s3_storage: S3Storage = Depends(get_s3_storage),
):
    """
    Get a presigned URL for accessing an S3 object.
    
    The frontend should call this endpoint when it needs to display or download
    files from S3. This avoids storing presigned URLs that may expire.
    
    Args:
        s3_key: The S3 key of the object
        expiration_hours: How long the URL should be valid (default 1 hour, max 12 hours)
        for_download: Whether to add Content-Disposition header for download
    
    Returns:
        Presigned URL and expiration time in seconds
    """
    import logging
    logger = logging.getLogger(__name__)
    
    # Validate that the S3 key belongs to the current user
    # S3 key format: {user_id}/{conversation_id}/{category}/{filename}
    if not request.s3_key.startswith(current_user.user_id):
        logger.warning(
            f"Access denied: User {current_user.user_id} tried to access S3 key {request.s3_key}"
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this resource",
        )
    
    # Limit expiration to 12 hours max
    expiration_hours = min(request.expiration_hours or 1, 12)
    expiration = timedelta(hours=expiration_hours)
    
    try:
        presigned_url = s3_storage.generate_presigned_url(
            s3_key=request.s3_key,
            expiration=expiration,
            for_download=request.for_download or False,
        )
        
        return PresignedUrlResponse(
            url=presigned_url,
            expires_in_seconds=int(expiration.total_seconds()),
        )
    except Exception as e:
        logger.warning(f"Failed to generate presigned URL for {request.s3_key}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate presigned URL: {str(e)}",
        )


@router.get("/presign")
async def get_presigned_url_get(
    s3_key: str = Query(..., description="S3 key of the object"),
    expiration_hours: int = Query(1, description="URL validity in hours (max 12)"),
    for_download: bool = Query(False, description="Add download header"),
    current_user: AuthenticatedUser = Depends(get_current_user),
    s3_storage: S3Storage = Depends(get_s3_storage),
):
    """
    Get a presigned URL for accessing an S3 object (GET version).
    
    Same as POST /presign but accepts query parameters for easier use.
    """
    # Validate that the S3 key belongs to the current user
    if not s3_key.startswith(current_user.user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this resource",
        )
    
    # Limit expiration to 12 hours max
    expiration_hours = min(expiration_hours, 12)
    expiration = timedelta(hours=expiration_hours)
    
    try:
        presigned_url = s3_storage.generate_presigned_url(
            s3_key=s3_key,
            expiration=expiration,
            for_download=for_download,
        )
        
        return {
            "url": presigned_url,
            "expires_in_seconds": int(expiration.total_seconds()),
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate presigned URL: {str(e)}",
        )


class ExportPdfRequest(BaseModel):
    """Request to export markdown content as PDF."""
    content: str
    title: Optional[str] = None
    filename: Optional[str] = "document.pdf"


@router.post("/export-pdf")
async def export_pdf(
    request: ExportPdfRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Convert markdown content to PDF and return the file.

    Accepts raw markdown text and returns a downloadable PDF.
    Used by the frontend to export document previews as PDF.
    """
    from app.services.pdf_export import markdown_to_pdf

    try:
        pdf_bytes = markdown_to_pdf(
            content=request.content,
            title=request.title,
        )

        filename = request.filename or "document.pdf"
        if not filename.endswith(".pdf"):
            filename += ".pdf"

        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
            },
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e),
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"PDF export failed: {str(e)}",
        )
