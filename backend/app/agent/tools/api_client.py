"""HTTP client for agent tools to call backend API.

Agent tools should NOT connect to the database directly.
Instead, they call the backend API via HTTP with internal auth.
"""

import os
import httpx
import logging

logger = logging.getLogger(__name__)

# Backend API base URL: in AgentCore Runtime use the public API,
# in direct mode use localhost
_API_BASE_URL = os.getenv("BACKEND_API_URL", "https://api.zmead.com/api")
_INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY", "")

if not _INTERNAL_API_KEY:
    try:
        import boto3
        _INTERNAL_API_KEY = boto3.client("secretsmanager", region_name="us-west-2").get_secret_value(
            SecretId="zmead/internal-api-key"
        )["SecretString"]
    except Exception:
        _INTERNAL_API_KEY = ""


def get_api_client(user_id: str) -> "BackendAPIClient":
    """Get a backend API client for the given user."""
    return BackendAPIClient(user_id=user_id)


class BackendAPIClient:
    """Synchronous HTTP client for agent tools to call backend API."""

    def __init__(self, user_id: str):
        self.user_id = user_id
        self.base_url = _API_BASE_URL
        self.headers = {
            "X-Internal-Key": _INTERNAL_API_KEY,
            "X-User-Id": user_id,
            "Content-Type": "application/json",
        }

    def _request(self, method: str, path: str, **kwargs) -> dict:
        """Make an HTTP request to the backend API."""
        url = f"{self.base_url}{path}"
        try:
            with httpx.Client(timeout=30) as client:
                resp = client.request(method, url, headers=self.headers, **kwargs)
                resp.raise_for_status()
                return resp.json()
        except httpx.HTTPStatusError as e:
            logger.error(f"API error {e.response.status_code}: {e.response.text}")
            raise
        except Exception as e:
            logger.error(f"API request failed: {e}")
            raise

    def get(self, path: str, **kwargs) -> dict:
        return self._request("GET", path, **kwargs)

    def post(self, path: str, **kwargs) -> dict:
        return self._request("POST", path, **kwargs)

    def put(self, path: str, **kwargs) -> dict:
        return self._request("PUT", path, **kwargs)

    def delete(self, path: str, **kwargs) -> dict:
        return self._request("DELETE", path, **kwargs)
