"""Authentication service for Google OAuth and session management."""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
import httpx
import jwt
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import get_settings
from app.core.redis import SessionStorage
from app.models.user import User, get_super_admin_emails

settings = get_settings()


class GoogleOAuthService:
    """Service for handling Google OAuth authentication."""
    
    GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
    GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
    
    def __init__(self):
        self.client_id = settings.google_client_id
        self.client_secret = settings.google_client_secret
    
    async def exchange_code_for_tokens(self, code: str, redirect_uri: str) -> dict:
        """Exchange authorization code for access and refresh tokens."""
        async with httpx.AsyncClient() as client:
            response = await client.post(
                self.GOOGLE_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                }
            )
            
            if response.status_code != 200:
                raise ValueError(f"Failed to exchange code: {response.text}")
            
            return response.json()
    
    async def get_user_info(self, access_token: str) -> dict:
        """Get user information from Google using access token."""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                self.GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"}
            )
            
            if response.status_code != 200:
                raise ValueError(f"Failed to get user info: {response.text}")
            
            return response.json()


class GitHubOAuthService:
    """Service for handling GitHub OAuth authentication."""
    
    GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
    GITHUB_USERINFO_URL = "https://api.github.com/user"
    GITHUB_EMAIL_URL = "https://api.github.com/user/emails"
    
    def __init__(self):
        self.client_id = settings.github_client_id
        self.client_secret = settings.github_client_secret
    
    async def exchange_code_for_tokens(self, code: str, redirect_uri: str) -> dict:
        """Exchange authorization code for access token."""
        async with httpx.AsyncClient() as client:
            response = await client.post(
                self.GITHUB_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "redirect_uri": redirect_uri,
                },
                headers={"Accept": "application/json"}
            )
            
            if response.status_code != 200:
                raise ValueError(f"Failed to exchange code: {response.text}")
            
            return response.json()
    
    async def get_user_info(self, access_token: str) -> dict:
        """Get user information from GitHub using access token."""
        async with httpx.AsyncClient() as client:
            # Get basic user info
            response = await client.get(
                self.GITHUB_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"}
            )
            
            if response.status_code != 200:
                raise ValueError(f"Failed to get user info: {response.text}")
            
            user_info = response.json()
            
            # If email is not public, fetch from emails endpoint
            if not user_info.get("email"):
                email_response = await client.get(
                    self.GITHUB_EMAIL_URL,
                    headers={"Authorization": f"Bearer {access_token}"}
                )
                if email_response.status_code == 200:
                    emails = email_response.json()
                    primary = next((e for e in emails if e.get("primary")), None)
                    if primary:
                        user_info["email"] = primary["email"]
            
            return user_info


class CognitoOAuthService:
    """Service for handling Amazon Cognito OAuth authentication."""
    
    def __init__(self):
        self.user_pool_id = settings.cognito_user_pool_id
        self.client_id = settings.cognito_client_id
        self.client_secret = settings.cognito_client_secret
        self.domain = settings.cognito_domain
        self.region = settings.cognito_region
        self.token_url = f"https://{self.domain}.auth.{self.region}.amazoncognito.com/oauth2/token"
        self.userinfo_url = f"https://{self.domain}.auth.{self.region}.amazoncognito.com/oauth2/userInfo"
    
    async def exchange_code_for_tokens(self, code: str, redirect_uri: str) -> dict:
        """Exchange authorization code for tokens via Cognito Hosted UI."""
        import base64
        # Cognito requires Basic auth with client_id:client_secret
        credentials = base64.b64encode(f"{self.client_id}:{self.client_secret}".encode()).decode()
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                self.token_url,
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": redirect_uri,
                    "client_id": self.client_id,
                },
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Authorization": f"Basic {credentials}",
                }
            )
            
            if response.status_code != 200:
                raise ValueError(f"Failed to exchange code with Cognito: {response.text}")
            
            return response.json()
    
    async def get_user_info(self, access_token: str) -> dict:
        """Get user information from Cognito userInfo endpoint."""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                self.userinfo_url,
                headers={"Authorization": f"Bearer {access_token}"}
            )
            
            if response.status_code != 200:
                raise ValueError(f"Failed to get user info from Cognito: {response.text}")
            
            return response.json()


class JWTService:
    """Service for JWT token generation and validation."""
    
    def __init__(self):
        self.secret_key = settings.jwt_secret_key
        self.algorithm = settings.jwt_algorithm
        self.expiration_hours = settings.jwt_expiration_hours
    
    def create_access_token(self, user_id: str, session_id: str) -> str:
        """Create a JWT access token."""
        expire = datetime.now(timezone.utc) + timedelta(hours=self.expiration_hours)
        payload = {
            "sub": user_id,
            "session_id": session_id,
            "exp": expire,
            "iat": datetime.now(timezone.utc),
        }
        return jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
    
    def decode_token(self, token: str) -> Optional[dict]:
        """Decode and validate a JWT token."""
        try:
            payload = jwt.decode(
                token,
                self.secret_key,
                algorithms=[self.algorithm]
            )
            return payload
        except jwt.ExpiredSignatureError:
            return None
        except jwt.InvalidTokenError:
            return None


class AuthService:
    """Main authentication service combining OAuth, JWT, and session management."""
    
    def __init__(
        self,
        db: AsyncSession,
        session_storage: SessionStorage,
    ):
        self.db = db
        self.session_storage = session_storage
        self.google_oauth_service = GoogleOAuthService()
        self.github_oauth_service = GitHubOAuthService()
        self.cognito_oauth_service = CognitoOAuthService()
        self.jwt_service = JWTService()
    
    async def authenticate_with_google(self, code: str, redirect_uri: str) -> tuple[str, User]:
        """
        Authenticate user with Google OAuth code.
        Returns (access_token, user).
        """
        # Exchange code for tokens
        tokens = await self.google_oauth_service.exchange_code_for_tokens(code, redirect_uri)
        google_access_token = tokens.get("access_token")
        
        if not google_access_token:
            raise ValueError("No access token received from Google")
        
        # Get user info from Google
        user_info = await self.google_oauth_service.get_user_info(google_access_token)
        
        # Create or update user in database
        user = await self._get_or_create_user(user_info, provider="google")
        
        # Create session
        session_id = str(uuid.uuid4())
        session_data = {
            "user_id": user.id,
            "email": user.email,
            "name": user.name,
            "expires_at": (datetime.now(timezone.utc) + timedelta(hours=self.jwt_service.expiration_hours)).isoformat(),
        }
        await self.session_storage.create(session_id, session_data)
        
        # Create JWT token
        access_token = self.jwt_service.create_access_token(user.id, session_id)
        
        return access_token, user
    
    async def authenticate_with_github(self, code: str, redirect_uri: str) -> tuple[str, User]:
        """
        Authenticate user with GitHub OAuth code.
        Returns (access_token, user).
        """
        # Exchange code for tokens
        tokens = await self.github_oauth_service.exchange_code_for_tokens(code, redirect_uri)
        github_access_token = tokens.get("access_token")
        
        if not github_access_token:
            error = tokens.get("error_description", tokens.get("error", "Unknown error"))
            raise ValueError(f"No access token received from GitHub: {error}")
        
        # Get user info from GitHub
        user_info = await self.github_oauth_service.get_user_info(github_access_token)
        
        # Create or update user in database
        user = await self._get_or_create_user(user_info, provider="github")
        
        # Create session
        session_id = str(uuid.uuid4())
        session_data = {
            "user_id": user.id,
            "email": user.email,
            "name": user.name,
            "expires_at": (datetime.now(timezone.utc) + timedelta(hours=self.jwt_service.expiration_hours)).isoformat(),
        }
        await self.session_storage.create(session_id, session_data)
        
        # Create JWT token
        access_token = self.jwt_service.create_access_token(user.id, session_id)
        
        return access_token, user
    
    async def authenticate_with_cognito(self, code: str, redirect_uri: str) -> tuple[str, User]:
        """
        Authenticate user with Amazon Cognito OAuth code.
        Returns (access_token, user).
        """
        import logging
        logger = logging.getLogger(__name__)
        
        # Exchange code for tokens
        logger.info("Cognito: exchanging code for tokens...")
        tokens = await self.cognito_oauth_service.exchange_code_for_tokens(code, redirect_uri)
        cognito_access_token = tokens.get("access_token")
        
        if not cognito_access_token:
            raise ValueError("No access token received from Cognito")
        
        # Get user info from Cognito
        logger.info("Cognito: getting user info...")
        user_info = await self.cognito_oauth_service.get_user_info(cognito_access_token)
        logger.info(f"Cognito userInfo: {user_info}")
        
        # Create or update user in database
        user = await self._get_or_create_user(user_info, provider="cognito")
        logger.info(f"Cognito: user created/found: id={user.id}, email={user.email}")
        
        # Create session
        session_id = str(uuid.uuid4())
        session_data = {
            "user_id": user.id,
            "email": user.email,
            "name": user.name,
            "expires_at": (datetime.now(timezone.utc) + timedelta(hours=self.jwt_service.expiration_hours)).isoformat(),
        }
        await self.session_storage.create(session_id, session_data)
        
        # Create JWT token
        access_token = self.jwt_service.create_access_token(user.id, session_id)
        
        return access_token, user
    
    async def _get_or_create_user(self, user_info: dict, provider: str = "google") -> User:
        """Get existing user or create new one from OAuth user info."""
        if provider == "github":
            provider_id = str(user_info.get("id"))
            email = user_info.get("email") or f"{user_info.get('login')}@github.local"
            name = user_info.get("name") or user_info.get("login", email)
            picture = user_info.get("avatar_url", "")
        elif provider == "cognito":
            # Cognito userInfo returns: sub, email, email_verified, username, etc.
            provider_id = user_info.get("sub")
            email = user_info.get("email")
            name = user_info.get("name") or user_info.get("username") or email
            picture = user_info.get("picture", "")
        else:  # google
            provider_id = user_info.get("id")
            email = user_info.get("email")
            name = user_info.get("name", email)
            picture = user_info.get("picture", "")
        
        # Use provider-prefixed ID to avoid collisions
        user_id = f"{provider}_{provider_id}"
        
        # Try to find existing user by provider ID
        result = await self.db.execute(
            select(User).where(User.id == user_id)
        )
        user = result.scalar_one_or_none()
        
        # Also check if user exists with same email (for account linking)
        if not user and email:
            result = await self.db.execute(
                select(User).where(User.email == email)
            )
            existing_by_email = result.scalar_one_or_none()
            if existing_by_email:
                # Update existing user's ID to new provider format
                user = existing_by_email
        
        if user:
            # Update last login and any changed info
            user.last_login = datetime.now(timezone.utc)
            user.name = name
            user.picture = picture
            await self.db.flush()
        else:
            # Determine role and status for new user
            is_super_admin = email in get_super_admin_emails()
            role = 'super_admin' if is_super_admin else 'user'
            status = 'approved' if is_super_admin else 'pending'
            
            # Create new user
            user = User(
                id=user_id,
                email=email,
                name=name,
                picture=picture,
                role=role,
                status=status,
            )
            self.db.add(user)
            await self.db.flush()
        
        return user
    
    async def logout(self, session_id: str) -> bool:
        """Invalidate user session."""
        await self.session_storage.delete(session_id)
        return True
    
    async def validate_session(self, token: str) -> Optional[dict]:
        """Validate JWT token and check session is still active."""
        payload = self.jwt_service.decode_token(token)
        if not payload:
            return None
        
        session_id = payload.get("session_id")
        if not session_id:
            return None
        
        session_data = await self.session_storage.get(session_id)
        if not session_data:
            return None
        
        # Refresh session TTL
        await self.session_storage.refresh(session_id)
        
        return {
            "user_id": payload.get("sub"),
            "session_id": session_id,
            **session_data
        }
    
    async def get_user_by_id(self, user_id: str) -> Optional[User]:
        """Get user by ID."""
        result = await self.db.execute(
            select(User).where(User.id == user_id)
        )
        return result.scalar_one_or_none()
