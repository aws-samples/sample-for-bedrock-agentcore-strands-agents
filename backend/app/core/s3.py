import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import ClientError
from typing import Optional, BinaryIO
from datetime import timedelta
import uuid
import logging
from app.core.config import get_settings

logger = logging.getLogger(__name__)

# S3 client instance - recreated on each call to ensure correct region
_s3_client = None
_s3_client_region = None


def get_s3_client():
    """Get S3 client instance with correct region configuration."""
    global _s3_client, _s3_client_region
    settings = get_settings()
    
    # Use s3_region which is explicitly set for S3 operations
    # This avoids issues with system AWS_REGION env var overriding the setting
    region = settings.s3_region
    
    # Recreate client if region changed or not initialized
    if _s3_client is None or _s3_client_region != region:
        logger.info(f"Creating S3 client for region: {region}")
        # Use s3v4 signature for non-us-east-1 regions
        boto_config = BotoConfig(
            signature_version='s3v4',
            s3={'addressing_style': 'virtual'}
        )
        
        # Check if explicit credentials are provided (local development)
        # If not, let boto3 use IAM role credentials (AgentCore Runtime)
        if settings.aws_access_key_id and settings.aws_secret_access_key:
            _s3_client = boto3.client(
                "s3",
                aws_access_key_id=settings.aws_access_key_id,
                aws_secret_access_key=settings.aws_secret_access_key,
                region_name=region,
                config=boto_config,
            )
        else:
            # Use default credential chain (IAM role in AgentCore Runtime)
            _s3_client = boto3.client(
                "s3",
                region_name=region,
                config=boto_config,
            )
        _s3_client_region = region
    return _s3_client


class S3Storage:
    """S3 storage utilities for file operations."""
    
    # Supported file types and their MIME types
    SUPPORTED_TYPES = {
        # Documents
        "pdf": "application/pdf",
        "doc": "application/msword",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "xls": "application/vnd.ms-excel",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "ppt": "application/vnd.ms-powerpoint",
        "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "csv": "text/csv",
        "json": "application/json",
        "md": "text/markdown",
        # Images
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "gif": "image/gif",
        "webp": "image/webp",
        "svg": "image/svg+xml",
        # Videos
        "mp4": "video/mp4",
        "webm": "video/webm",
        "mov": "video/quicktime",
        "avi": "video/x-msvideo",
        # Web
        "html": "text/html",
        "css": "text/css",
        "js": "application/javascript",
    }
    
    MAX_FILE_SIZE = 200 * 1024 * 1024  # 200MB
    
    def __init__(self, client=None, bucket_name: str = None):
        settings = get_settings()
        self.client = client or get_s3_client()
        self.bucket_name = bucket_name or settings.s3_bucket_name
    
    def _generate_key(
        self,
        user_id: str,
        conversation_id: str,
        category: str,
        filename: str
    ) -> str:
        """Generate S3 key following the directory structure."""
        file_id = str(uuid.uuid4())
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        return f"{user_id}/{conversation_id}/{category}/{file_id}.{ext}"
    
    def _get_content_type(self, filename: str) -> Optional[str]:
        """Get content type from filename extension."""
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        return self.SUPPORTED_TYPES.get(ext)
    
    def is_supported_type(self, filename: str) -> bool:
        """Check if file type is supported."""
        return self._get_content_type(filename) is not None
    
    def get_supported_extensions(self) -> list[str]:
        """Get list of supported file extensions."""
        return list(self.SUPPORTED_TYPES.keys())
    
    async def upload_file(
        self,
        file_data: BinaryIO,
        filename: str,
        user_id: str,
        conversation_id: str,
        category: str = "uploads",
        content_type: Optional[str] = None,
    ) -> dict:
        """
        Upload a file to S3.
        
        Args:
            file_data: File-like object containing the data
            filename: Original filename
            user_id: User ID for directory structure
            conversation_id: Conversation ID for directory structure
            category: Category (uploads, outputs, web)
            content_type: Optional content type override
        
        Returns:
            dict with id, key, url, size, content_type
        """
        # Generate S3 key
        s3_key = self._generate_key(user_id, conversation_id, category, filename)
        
        # Determine content type
        if content_type is None:
            content_type = self._get_content_type(filename) or "application/octet-stream"
        
        # Read file data to get size
        file_data.seek(0, 2)  # Seek to end
        size = file_data.tell()
        file_data.seek(0)  # Seek back to start
        
        # Upload to S3
        self.client.upload_fileobj(
            file_data,
            self.bucket_name,
            s3_key,
            ExtraArgs={"ContentType": content_type}
        )
        
        # Generate URL using s3_region
        settings = get_settings()
        url = f"https://{self.bucket_name}.s3.{settings.s3_region}.amazonaws.com/{s3_key}"
        
        return {
            "id": s3_key.split("/")[-1].rsplit(".", 1)[0],  # Extract file ID from key
            "key": s3_key,
            "url": url,
            "size": size,
            "content_type": content_type,
        }
    
    async def upload_bytes(
        self,
        data: bytes,
        filename: str,
        user_id: str,
        conversation_id: str,
        category: str = "outputs",
        content_type: Optional[str] = None,
    ) -> dict:
        """Upload bytes data to S3."""
        from io import BytesIO
        file_data = BytesIO(data)
        return await self.upload_file(
            file_data, filename, user_id, conversation_id, category, content_type
        )
    async def upload_bytes_to_key(
        self,
        data: bytes,
        s3_key: str,
        content_type: str = "application/octet-stream",
    ) -> dict:
        """Upload bytes data to a specific S3 key (no key generation)."""
        from io import BytesIO
        file_data = BytesIO(data)
        size = len(data)

        self.client.upload_fileobj(
            file_data,
            self.bucket_name,
            s3_key,
            ExtraArgs={"ContentType": content_type},
        )

        settings = get_settings()
        url = f"https://{self.bucket_name}.s3.{settings.s3_region}.amazonaws.com/{s3_key}"

        return {"key": s3_key, "url": url, "size": size, "content_type": content_type}
    
    async def download_file(self, s3_key: str) -> bytes:
        """Download a file from S3."""
        from io import BytesIO
        buffer = BytesIO()
        self.client.download_fileobj(self.bucket_name, s3_key, buffer)
        buffer.seek(0)
        return buffer.read()
    
    async def delete_file(self, s3_key: str) -> bool:
        """Delete a file from S3."""
        try:
            self.client.delete_object(Bucket=self.bucket_name, Key=s3_key)
            return True
        except ClientError:
            return False
    
    async def delete_directory(self, prefix: str) -> int:
        """Delete all files under a prefix. Returns count of deleted files."""
        deleted_count = 0
        
        try:
            paginator = self.client.get_paginator("list_objects_v2")
            
            for page in paginator.paginate(Bucket=self.bucket_name, Prefix=prefix):
                if "Contents" not in page:
                    continue
                
                objects = [{"Key": obj["Key"]} for obj in page["Contents"]]
                if objects:
                    self.client.delete_objects(
                        Bucket=self.bucket_name,
                        Delete={"Objects": objects}
                    )
                    deleted_count += len(objects)
        except ClientError as e:
            # Ignore NoSuchBucket error - bucket may not exist yet
            error_code = e.response.get("Error", {}).get("Code", "")
            if error_code != "NoSuchBucket":
                raise
        
        return deleted_count
    
    async def list_files(
        self,
        user_id: str,
        conversation_id: Optional[str] = None,
        category: Optional[str] = None,
    ) -> list[dict]:
        """List files in S3 under the specified path."""
        prefix = user_id
        if conversation_id:
            prefix = f"{prefix}/{conversation_id}"
            if category:
                prefix = f"{prefix}/{category}"
        
        files = []
        paginator = self.client.get_paginator("list_objects_v2")
        
        for page in paginator.paginate(Bucket=self.bucket_name, Prefix=prefix):
            if "Contents" not in page:
                continue
            
            for obj in page["Contents"]:
                files.append({
                    "key": obj["Key"],
                    "size": obj["Size"],
                    "last_modified": obj["LastModified"].isoformat(),
                })
        
        return files
    
    def generate_presigned_url(
        self,
        s3_key: str,
        expiration: timedelta = timedelta(hours=1),
        for_download: bool = True,
    ) -> str:
        """Generate a presigned URL for file access."""
        params = {
            "Bucket": self.bucket_name,
            "Key": s3_key,
        }
        
        # Get file extension to determine content type
        filename = s3_key.split("/")[-1]
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        
        # Text-based file types that need UTF-8 charset
        text_extensions = {'txt', 'md', 'html', 'css', 'js', 'json', 'xml', 'csv', 'py', 'yaml', 'yml'}
        
        if for_download:
            # Add content disposition for download with UTF-8 encoded filename
            from urllib.parse import quote
            encoded_filename = quote(filename)
            params["ResponseContentDisposition"] = f"attachment; filename*=UTF-8''{encoded_filename}"
        else:
            # For preview, set content type with UTF-8 charset for text files
            if ext in text_extensions:
                content_type = self.SUPPORTED_TYPES.get(ext, 'text/plain')
                params["ResponseContentType"] = f"{content_type}; charset=utf-8"
        
        return self.client.generate_presigned_url(
            "get_object",
            Params=params,
            ExpiresIn=int(expiration.total_seconds()),
        )
    
    def generate_presigned_upload_url(
        self,
        s3_key: str,
        content_type: str,
        expiration: timedelta = timedelta(hours=1),
    ) -> dict:
        """Generate a presigned URL for direct upload."""
        return self.client.generate_presigned_post(
            self.bucket_name,
            s3_key,
            Fields={"Content-Type": content_type},
            Conditions=[
                {"Content-Type": content_type},
                ["content-length-range", 1, self.MAX_FILE_SIZE],
            ],
            ExpiresIn=int(expiration.total_seconds()),
        )
    
    async def file_exists(self, s3_key: str) -> bool:
        """Check if a file exists in S3."""
        try:
            self.client.head_object(Bucket=self.bucket_name, Key=s3_key)
            return True
        except ClientError:
            return False
    
    async def get_file_info(self, s3_key: str) -> Optional[dict]:
        """Get file metadata from S3."""
        try:
            response = self.client.head_object(Bucket=self.bucket_name, Key=s3_key)
            return {
                "key": s3_key,
                "size": response["ContentLength"],
                "content_type": response["ContentType"],
                "last_modified": response["LastModified"].isoformat(),
            }
        except ClientError:
            return None


def get_s3_storage() -> S3Storage:
    """Dependency to get S3 storage instance."""
    return S3Storage()
