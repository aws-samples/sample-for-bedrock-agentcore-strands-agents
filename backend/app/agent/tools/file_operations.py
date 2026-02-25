"""
File Operations Tool for Zmead AI Agent.
Provides S3 file management capabilities.
"""

import logging
import re
import uuid
import base64
from typing import Dict, Any, List, Optional
from strands import tool
import boto3
from botocore.config import Config as BotoConfig

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class FileOperationsTool:
    """
    Tool for file operations using S3 storage.
    
    Supports creating, reading, and listing files with proper
    S3 directory structure: user_id/conversation_id/category/
    """
    
    def __init__(
        self,
        user_id: str,
        conversation_id: str,
    ):
        """
        Initialize the File Operations tool.
        
        Args:
            user_id: User identifier for directory structure
            conversation_id: Conversation identifier for directory structure
        """
        self.user_id = user_id
        self.conversation_id = conversation_id
        self._s3_client = None
    
    @property
    def s3_client(self):
        """Lazy initialization of S3 client."""
        if self._s3_client is None:
            # Use s3v4 signature for non-us-east-1 regions
            boto_config = BotoConfig(
                signature_version='s3v4',
                s3={'addressing_style': 'virtual'}
            )
            
            # Check if explicit credentials are provided (local development)
            # If not, let boto3 use IAM role credentials (AgentCore Runtime)
            if settings.aws_access_key_id and settings.aws_secret_access_key:
                self._s3_client = boto3.client(
                    "s3",
                    aws_access_key_id=settings.aws_access_key_id,
                    aws_secret_access_key=settings.aws_secret_access_key,
                    region_name=settings.s3_region,
                    config=boto_config,
                )
            else:
                # Use default credential chain (IAM role in AgentCore Runtime)
                self._s3_client = boto3.client(
                    "s3",
                    region_name=settings.s3_region,
                    config=boto_config,
                )
        return self._s3_client
    
    def _is_binary_content_type(self, content_type: str) -> bool:
        """Check if a content type represents binary data."""
        text_types = {
            'text/', 'application/json', 'application/javascript',
            'application/xml', 'image/svg+xml', 'application/x-python',
        }
        return not any(content_type.startswith(t) for t in text_types)

    def _is_valid_base64(self, s: str) -> bool:
        """Check if a string is valid base64-encoded data."""
        # Must be non-empty, only base64 chars, and reasonable length
        if not s or len(s) < 16:
            return False
        # Strip whitespace for validation
        cleaned = s.strip()
        # Base64 pattern: alphanumeric + /+ with optional = padding
        if not re.match(r'^[A-Za-z0-9+/\n\r\s]+=*$', cleaned):
            return False
        # Length must be multiple of 4 (after stripping whitespace)
        stripped = re.sub(r'\s', '', cleaned)
        if len(stripped) % 4 != 0:
            return False
        # Try actual decode
        try:
            base64.b64decode(cleaned, validate=True)
            return True
        except Exception:
            return False

    @tool(name="create_file")
    def create_file(
        self,
        content: str,
        filename: str,
        content_type: Optional[str] = None,
        is_base64: Optional[bool] = None,
    ) -> str:
        """
        Create a file and save it to S3.
        
        Use this tool to create documents, spreadsheets, code files,
        or any other text-based content. The file will be saved to
        the user's storage and made available in their Library.
        
        For binary files (xlsx, pdf, images, etc.), pass the content
        as base64-encoded string and set is_base64=True.
        
        IMPORTANT: This tool returns only a brief success message with the download link.
        The file content is NOT echoed back to save context space.
        
        Args:
            content: The file content (text or base64-encoded binary)
            filename: Name for the file (e.g., "report.md", "data.csv", "report.xlsx")
            content_type: Optional MIME type (auto-detected if not provided)
            is_base64: Set to True if content is base64-encoded binary data
        
        Returns:
            A brief success message with download link (content not included).
        """
        try:
            # Auto-detect content type if not provided
            if not content_type:
                content_type = self._detect_content_type(filename)

            # Determine if content is base64-encoded binary
            should_decode_base64 = False
            if is_base64 is True:
                # Explicitly marked as base64
                should_decode_base64 = True
            elif is_base64 is None and self._is_binary_content_type(content_type):
                # Binary file type — check if content looks like base64
                should_decode_base64 = self._is_valid_base64(content)

            # Convert content to bytes
            if isinstance(content, str):
                if should_decode_base64:
                    try:
                        content_bytes = base64.b64decode(content)
                        logger.info(f"Decoded base64 content for {filename} ({len(content_bytes)} bytes)")
                    except Exception as e:
                        logger.warning(f"Base64 decode failed for {filename}: {e}, treating as text")
                        content_bytes = content.encode("utf-8")
                else:
                    content_bytes = content.encode("utf-8")
            elif isinstance(content, bytes):
                content_bytes = content
            else:
                content_bytes = str(content).encode("utf-8")
            
            # Add charset for text-based content types
            if content_type.startswith('text/') or content_type in ['application/json', 'application/javascript']:
                if 'charset' not in content_type:
                    content_type = f"{content_type}; charset=utf-8"
            
            # Generate file ID and S3 key
            file_id = str(uuid.uuid4())[:8]
            s3_key = f"{self.user_id}/{self.conversation_id}/outputs/{filename}"
            bucket_name = settings.s3_bucket_name
            
            # Upload to S3 with proper content type including charset
            self.s3_client.put_object(
                Bucket=bucket_name,
                Key=s3_key,
                Body=content_bytes,
                ContentType=content_type,
            )
            
            # Generate URL
            file_url = f"https://{bucket_name}.s3.{settings.s3_region}.amazonaws.com/{s3_key}"
            
            logger.info(f"Created file: {filename} for user={self.user_id}")
            
            # Return Markdown formatted response with clickable link
            return (
                f"✅ **File created successfully!**\n\n"
                f"📄 **Filename**: {filename}\n"
                f"📦 **Size**: {len(content_bytes)} bytes\n"
                f"🔗 **Download link**: [{filename}]({file_url})\n\n"
                f"Click the link above to download the file."
            )
            
        except Exception as e:
            logger.error(f"Create file error: {e}", exc_info=True)
            return f"Error creating file '{filename}': {str(e)}"
    
    @tool(name="read_file")
    def read_file(
        self,
        file_url: str,
    ) -> str:
        """
        Read a file from S3.
        
        Use this tool to read the contents of a file that was
        previously uploaded or created. Provide the file URL
        or S3 key.
        
        Args:
            file_url: The URL or S3 key of the file to read
        
        Returns:
            A string containing the file content or error message.
        """
        try:
            # Extract S3 key from URL if needed
            s3_key = self._extract_s3_key(file_url)
            bucket_name = settings.s3_bucket_name
            
            # Get file from S3
            response = self.s3_client.get_object(
                Bucket=bucket_name,
                Key=s3_key,
            )
            
            content_bytes = response["Body"].read()
            content_type = response.get("ContentType", "application/octet-stream")
            
            # Try to decode as text, otherwise return base64
            if content_type.startswith("text/") or content_type in [
                "application/json",
                "application/javascript",
                "application/xml",
            ]:
                try:
                    content = content_bytes.decode("utf-8")
                    return (
                        f"File content ({content_type}, {len(content_bytes)} bytes):\n\n"
                        f"{content}"
                    )
                except UnicodeDecodeError:
                    content = base64.b64encode(content_bytes).decode("ascii")
                    return (
                        f"File content (binary, base64 encoded, {len(content_bytes)} bytes):\n\n"
                        f"{content}"
                    )
            else:
                content = base64.b64encode(content_bytes).decode("ascii")
                return (
                    f"File content ({content_type}, binary, base64 encoded, {len(content_bytes)} bytes):\n\n"
                    f"{content}"
                )
            
        except self.s3_client.exceptions.NoSuchKey:
            return f"Error: File not found at {file_url}"
        except Exception as e:
            logger.error(f"Read file error: {e}", exc_info=True)
            return f"Error reading file '{file_url}': {str(e)}"
    
    @tool(name="list_files")
    def list_files(
        self,
        category: Optional[str] = None,
    ) -> str:
        """
        List files in the current conversation's storage.
        
        Use this tool to see what files are available in the
        current conversation. You can filter by category.
        
        Args:
            category: Optional category filter ("uploads", "outputs", "web")
        
        Returns:
            A string listing all files with their details.
        """
        try:
            bucket_name = settings.s3_bucket_name
            
            # Build prefix
            if category:
                prefix = f"{self.user_id}/{self.conversation_id}/{category}/"
            else:
                prefix = f"{self.user_id}/{self.conversation_id}/"
            
            # List objects
            response = self.s3_client.list_objects_v2(
                Bucket=bucket_name,
                Prefix=prefix,
            )
            
            # Format file list
            files = []
            for obj in response.get("Contents", []):
                key = obj.get("Key", "")
                filename = key.split("/")[-1] if key else ""
                
                if filename:  # Skip directory markers
                    size = obj.get("Size", 0)
                    last_modified = obj.get("LastModified", "")
                    file_category = self._extract_category(key)
                    files.append(f"- {filename} ({file_category}, {size} bytes)")
            
            if not files:
                return f"No files found in conversation {self.conversation_id}" + (f" (category: {category})" if category else "")
            
            output = f"Files in conversation {self.conversation_id}"
            if category:
                output += f" (category: {category})"
            output += f":\n\n" + "\n".join(files)
            output += f"\n\nTotal: {len(files)} files"
            
            return output
            
        except Exception as e:
            logger.error(f"List files error: {e}", exc_info=True)
            return f"Error listing files: {str(e)}"
    
    def _extract_s3_key(self, file_url: str) -> str:
        """Extract S3 key from URL or return as-is if already a key."""
        if file_url.startswith("https://") or file_url.startswith("http://"):
            from urllib.parse import urlparse
            parsed = urlparse(file_url)
            return parsed.path.lstrip("/")
        return file_url
    
    def _extract_category(self, s3_key: str) -> str:
        """Extract category from S3 key."""
        parts = s3_key.split("/")
        if len(parts) >= 3:
            return parts[2]
        return "unknown"
    
    def _detect_content_type(self, filename: str) -> str:
        """Detect content type from filename."""
        ext = filename.lower().split(".")[-1] if "." in filename else ""
        content_types = {
            "txt": "text/plain",
            "md": "text/markdown",
            "html": "text/html",
            "css": "text/css",
            "js": "application/javascript",
            "json": "application/json",
            "xml": "application/xml",
            "csv": "text/csv",
            "pdf": "application/pdf",
            "png": "image/png",
            "jpg": "image/jpeg",
            "jpeg": "image/jpeg",
            "gif": "image/gif",
            "svg": "image/svg+xml",
            "mp4": "video/mp4",
            "mp3": "audio/mpeg",
            "zip": "application/zip",
            "py": "text/x-python",
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "xls": "application/vnd.ms-excel",
            "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "doc": "application/msword",
            "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            "ppt": "application/vnd.ms-powerpoint",
        }
        return content_types.get(ext, "application/octet-stream")
