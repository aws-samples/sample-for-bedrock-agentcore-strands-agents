"""
Presigned URL endpoints for direct S3 uploads from frontend.
"""

import logging
import uuid
from datetime import datetime
from typing import Optional

import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import ClientError
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.auth import get_current_user, AuthenticatedUser

settings = get_settings()
logger = logging.getLogger(__name__)

# S3 client with s3v4 signature for non-us-east-1 regions
_s3_client = None


def _get_s3_client():
    """Get S3 client with proper region and signature configuration."""
    global _s3_client
    if _s3_client is None:
        boto_config = BotoConfig(
            signature_version='s3v4',
            s3={'addressing_style': 'virtual'}
        )
        
        # Check if explicit credentials are provided (local development)
        # If not, let boto3 use IAM role credentials (AgentCore Runtime / ECS)
        if settings.aws_access_key_id and settings.aws_secret_access_key:
            _s3_client = boto3.client(
                "s3",
                aws_access_key_id=settings.aws_access_key_id,
                aws_secret_access_key=settings.aws_secret_access_key,
                region_name=settings.s3_region,
                config=boto_config,
            )
        else:
            # Use default credential chain (IAM role)
            _s3_client = boto3.client(
                "s3",
                region_name=settings.s3_region,
                config=boto_config,
            )
    return _s3_client

router = APIRouter(prefix="/api/presigned-url", tags=["presigned-url"])


class PresignedUrlRequest(BaseModel):
    """Request for presigned URL."""
    filename: str
    content_type: str
    folder: Optional[str] = "uploads"  # Subfolder in bucket


class PresignedUrlResponse(BaseModel):
    """Response with presigned URL."""
    upload_url: str
    file_url: str
    file_key: str
    expires_in: int


@router.post("", response_model=PresignedUrlResponse)
async def generate_presigned_url(
    request: PresignedUrlRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Generate a presigned URL for direct file upload to S3.

    This allows the frontend to upload files directly to S3 without
    going through the backend, improving performance and reducing
    backend load.

    Args:
        request: Presigned URL request with filename and content type
        current_user: Current authenticated user

    Returns:
        PresignedUrlResponse with upload URL and file URL
    """
    try:
        user_id = current_user.user_id

        # Generate unique file key
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        unique_id = str(uuid.uuid4())[:8]
        file_extension = request.filename.rsplit(".", 1)[-1] if "." in request.filename else "bin"

        # Construct S3 key: folder/user_id/timestamp_uniqueid.ext
        file_key = f"{request.folder}/{user_id}/{timestamp}_{unique_id}.{file_extension}"

        logger.info(
            f"Generating presigned URL for user={user_id}, "
            f"filename={request.filename}, key={file_key}"
        )

        # Get S3 client with proper region and s3v4 signature
        s3_client = _get_s3_client()

        # Generate presigned URL for PUT operation
        presigned_url = s3_client.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": settings.s3_bucket_name,
                "Key": file_key,
                "ContentType": request.content_type,
            },
            ExpiresIn=3600,  # 1 hour
        )

        # Construct the file URL (for later access)
        # nosemgrep: tainted-url-host — bucket name and region are from server config, not user input
        file_url = f"https://{settings.s3_bucket_name}.s3.{settings.s3_region}.amazonaws.com/{file_key}"

        logger.info(f"Generated presigned URL for key={file_key}, expires_in=3600s")

        return PresignedUrlResponse(
            upload_url=presigned_url,
            file_url=file_url,
            file_key=file_key,
            expires_in=3600,
        )

    except ClientError as e:
        logger.error(f"AWS error generating presigned URL: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to generate presigned URL: {str(e)}"
        )
    except Exception as e:
        logger.error(f"Error generating presigned URL: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )


@router.post("/batch", response_model=list[PresignedUrlResponse])
async def generate_batch_presigned_urls(
    requests: list[PresignedUrlRequest],
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Generate multiple presigned URLs for batch file uploads.

    Args:
        requests: List of presigned URL requests
        current_user: Current authenticated user

    Returns:
        List of PresignedUrlResponse objects
    """
    results = []

    for request in requests:
        try:
            response = await generate_presigned_url(request, current_user)
            results.append(response)
        except Exception as e:
            logger.error(f"Failed to generate presigned URL for {request.filename}: {e}")
            # Continue with other files even if one fails
            continue

    if not results:
        raise HTTPException(
            status_code=500,
            detail="Failed to generate any presigned URLs"
        )

    return results
