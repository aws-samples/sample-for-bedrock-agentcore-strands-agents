from pydantic import BaseModel
from typing import List


class UploadResponse(BaseModel):
    """Response for a single file upload."""
    id: str
    filename: str
    content_type: str
    size: int
    url: str


class MultiUploadResponse(BaseModel):
    """Response for multiple file uploads."""
    files: List[UploadResponse]
    failed: List[dict] = []  # List of {filename, error} for failed uploads


class FileValidationError(BaseModel):
    """Error details for file validation failures."""
    filename: str
    error: str
