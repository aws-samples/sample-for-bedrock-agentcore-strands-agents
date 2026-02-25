"""
Content Review Tool for Zmead AI Agent.
Scans content for sensitive information before publishing.
"""

import json
import logging
import re
from typing import Optional

from strands import tool

logger = logging.getLogger(__name__)


class ContentReviewTool:
    """
    Tool for scanning content for sensitive information.

    Detects AWS account IDs, API keys, internal links,
    customer names, and project codenames using regex + pattern matching.
    Supports text, markdown, and HTML content formats.
    """

    # AWS Account ID: 12-digit number (standalone, not part of longer number)
    _ACCOUNT_ID_PATTERN = re.compile(r'(?<!\d)\d{12}(?!\d)')

    # AWS Access Key ID: starts with AKIA, ASIA, or AROA followed by 16 alphanumeric chars
    _ACCESS_KEY_PATTERN = re.compile(r'\b(AKIA|ASIA|AROA)[A-Z0-9]{16}\b')

    # AWS Secret Access Key: 40-char base64-like string
    _SECRET_KEY_PATTERN = re.compile(r'(?<![A-Za-z0-9/+=])[A-Za-z0-9/+=]{40}(?![A-Za-z0-9/+=])')

    # Internal links: common internal domain patterns
    _INTERNAL_LINK_PATTERNS = [
        re.compile(r'https?://[a-zA-Z0-9._-]+\.internal\b[^\s]*'),
        re.compile(r'https?://[a-zA-Z0-9._-]+\.corp\b[^\s]*'),
        re.compile(r'https?://[a-zA-Z0-9._-]+\.local\b[^\s]*'),
        re.compile(r'https?://localhost[:\d]*[^\s]*'),
        re.compile(r'https?://10\.\d{1,3}\.\d{1,3}\.\d{1,3}[^\s]*'),
        re.compile(r'https?://172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}[^\s]*'),
        re.compile(r'https?://192\.168\.\d{1,3}\.\d{1,3}[^\s]*'),
        re.compile(r'https?://[a-zA-Z0-9._-]+\.amazon\.com\b[^\s]*'),
        re.compile(r'https?://[a-zA-Z0-9._-]+\.a]2z\.com\b[^\s]*'),
    ]

    # Generic API key patterns (Bearer tokens, long hex strings)
    _GENERIC_KEY_PATTERNS = [
        re.compile(r'\b(sk-[a-zA-Z0-9]{20,})\b'),  # OpenAI-style keys
        re.compile(r'\b(ghp_[a-zA-Z0-9]{36})\b'),   # GitHub PAT
        re.compile(r'\b(xox[bprs]-[a-zA-Z0-9-]+)\b'),  # Slack tokens
    ]

    def __init__(self, custom_patterns: Optional[dict] = None):
        """
        Initialize the Content Review Tool.

        Args:
            custom_patterns: Optional dict with 'customer_names' and
                           'project_codenames' lists for custom detection.
        """
        self._customer_names: list[str] = []
        self._project_codenames: list[str] = []

        if custom_patterns:
            self._customer_names = custom_patterns.get("customer_names", [])
            self._project_codenames = custom_patterns.get("project_codenames", [])

        logger.info("ContentReviewTool initialized")

    def _strip_html_tags(self, content: str) -> str:
        """Strip HTML tags for text extraction while preserving content."""
        return re.sub(r'<[^>]+>', ' ', content)

    def _get_line_col(self, content: str, match_start: int) -> tuple[int, int]:
        """Get line number and column for a match position."""
        line = content[:match_start].count('\n') + 1
        last_newline = content.rfind('\n', 0, match_start)
        col = match_start - last_newline if last_newline >= 0 else match_start + 1
        return line, col

    def _scan(self, content: str, content_type: str = "text") -> list[dict]:
        """
        Scan content for sensitive information.

        Returns list of issues found.
        """
        issues = []
        scan_text = content

        if content_type == "html":
            scan_text = self._strip_html_tags(content)

        # 1. AWS Account IDs
        for match in self._ACCOUNT_ID_PATTERN.finditer(scan_text):
            line, col = self._get_line_col(scan_text, match.start())
            issues.append({
                "location": f"line {line}, col {col}",
                "type": "aws_account_id",
                "matched": match.group(),
                "suggestion": f"Replace with placeholder: [AWS_ACCOUNT_ID]",
            })

        # 2. AWS Access Keys
        for match in self._ACCESS_KEY_PATTERN.finditer(scan_text):
            line, col = self._get_line_col(scan_text, match.start())
            issues.append({
                "location": f"line {line}, col {col}",
                "type": "aws_access_key",
                "matched": match.group()[:8] + "****",
                "suggestion": "Remove or replace with [AWS_ACCESS_KEY]",
            })

        # 3. Internal links
        for pattern in self._INTERNAL_LINK_PATTERNS:
            for match in pattern.finditer(scan_text):
                line, col = self._get_line_col(scan_text, match.start())
                issues.append({
                    "location": f"line {line}, col {col}",
                    "type": "internal_link",
                    "matched": match.group(),
                    "suggestion": "Remove internal URL or replace with public equivalent",
                })

        # 4. Generic API keys
        for pattern in self._GENERIC_KEY_PATTERNS:
            for match in pattern.finditer(scan_text):
                line, col = self._get_line_col(scan_text, match.start())
                issues.append({
                    "location": f"line {line}, col {col}",
                    "type": "api_key",
                    "matched": match.group()[:10] + "****",
                    "suggestion": "Remove API key or replace with [API_KEY]",
                })

        # 5. Customer names (if configured)
        for name in self._customer_names:
            pattern = re.compile(re.escape(name), re.IGNORECASE)
            for match in pattern.finditer(scan_text):
                line, col = self._get_line_col(scan_text, match.start())
                issues.append({
                    "location": f"line {line}, col {col}",
                    "type": "customer_name",
                    "matched": match.group(),
                    "suggestion": f"Replace with [CUSTOMER_NAME]",
                })

        # 6. Project codenames (if configured)
        for codename in self._project_codenames:
            pattern = re.compile(re.escape(codename), re.IGNORECASE)
            for match in pattern.finditer(scan_text):
                line, col = self._get_line_col(scan_text, match.start())
                issues.append({
                    "location": f"line {line}, col {col}",
                    "type": "project_codename",
                    "matched": match.group(),
                    "suggestion": f"Replace with [PROJECT_CODENAME]",
                })

        return issues

    @tool
    def review_content(
        self, content: str, content_type: str = "text"
    ) -> str:
        """
        Scan content for sensitive information before publishing.

        Use this tool to check content for AWS account IDs, API keys,
        internal links, customer names, and project codenames before
        making content publicly available.

        Args:
            content: The content to review for sensitive information.
            content_type: Format of the content - "text", "markdown", or "html".

        Returns:
            JSON string with review result:
            {
                "passed": true/false,
                "issues": [
                    {
                        "location": "line X, col Y",
                        "type": "aws_account_id|aws_access_key|internal_link|...",
                        "matched": "<redacted match>",
                        "suggestion": "<remediation suggestion>"
                    }
                ]
            }
        """
        try:
            if content_type not in ("text", "markdown", "html"):
                return json.dumps({
                    "passed": False,
                    "issues": [{
                        "location": "N/A",
                        "type": "invalid_content_type",
                        "matched": content_type,
                        "suggestion": "Use 'text', 'markdown', or 'html'",
                    }],
                }, ensure_ascii=False)

            issues = self._scan(content, content_type)

            result = {
                "passed": len(issues) == 0,
                "issues": issues,
            }

            if issues:
                logger.info(
                    f"Content review found {len(issues)} issue(s)"
                )
            else:
                logger.info("Content review passed - no issues found")

            return json.dumps(result, ensure_ascii=False)

        except Exception as e:
            logger.error(f"Error in review_content: {e}", exc_info=True)
            return json.dumps({
                "passed": False,
                "issues": [{
                    "location": "N/A",
                    "type": "review_error",
                    "matched": str(e),
                    "suggestion": "Review failed due to an internal error. Please try again.",
                }],
            }, ensure_ascii=False)
