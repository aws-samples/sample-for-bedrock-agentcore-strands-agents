from pydantic import BaseModel
from typing import Optional


class GoogleAuthRequest(BaseModel):
    code: str
    redirect_uri: str


class GitHubAuthRequest(BaseModel):
    code: str
    redirect_uri: str


class CognitoAuthRequest(BaseModel):
    code: str
    redirect_uri: str


class UserResponse(BaseModel):
    id: str
    email: str
    name: str
    picture: str
    role: str
    status: str


class AuthResponse(BaseModel):
    access_token: str
    user: UserResponse


class LogoutRequest(BaseModel):
    session_id: str


# Admin schemas
class UserListResponse(BaseModel):
    id: str
    email: str
    name: str
    picture: Optional[str]
    role: str
    status: str
    created_at: str
    last_login: Optional[str]


class UserStatusUpdateRequest(BaseModel):
    status: str  # 'approved' or 'rejected'


class UserRoleUpdateRequest(BaseModel):
    role: str  # 'user', 'admin', or 'super_admin'
