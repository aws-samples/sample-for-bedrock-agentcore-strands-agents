"""
Property-Based Tests for ContentReviewTool.

P5: Sensitive information detection property
P6: Clean content pass-through property
"""

import json
import string

import pytest
from hypothesis import given, strategies as st, settings, assume

from app.agent.tools.content_review import ContentReviewTool


@pytest.fixture
def tool():
    return ContentReviewTool()


# Strategies for generating sensitive patterns
def aws_account_id_strategy():
    """Generate valid 12-digit AWS account IDs."""
    return st.from_regex(r'[1-9]\d{11}', fullmatch=True)


def aws_access_key_strategy():
    """Generate valid AWS access key IDs."""
    prefix = st.sampled_from(["AKIA", "ASIA", "AROA"])
    suffix = st.text(
        alphabet=string.ascii_uppercase + string.digits,
        min_size=16, max_size=16,
    )
    return st.tuples(prefix, suffix).map(lambda t: t[0] + t[1])


def internal_link_strategy():
    """Generate internal URLs."""
    return st.sampled_from([
        "http://app.internal/dashboard",
        "https://wiki.corp/page",
        "http://service.local:8080/api",
        "http://localhost:3000/test",
        "http://10.0.1.5/admin",
        "http://192.168.1.100/config",
        "http://172.16.0.1/status",
        "https://code.amazon.com/packages",
    ])


def sensitive_pattern_strategy():
    """Generate one of the sensitive pattern types."""
    return st.one_of(
        aws_account_id_strategy().map(lambda v: ("aws_account_id", v)),
        aws_access_key_strategy().map(lambda v: ("aws_access_key", v)),
        internal_link_strategy().map(lambda v: ("internal_link", v)),
    )


# Strategy for clean text (no sensitive patterns)
def clean_word_strategy():
    """Generate words that won't trigger any detection patterns."""
    return st.from_regex(r'[a-z]{2,8}', fullmatch=True)


def clean_text_strategy():
    """Generate text guaranteed to not contain sensitive patterns."""
    return st.lists(
        clean_word_strategy(), min_size=3, max_size=20
    ).map(lambda words: " ".join(words))


class TestP5SensitiveInfoDetection:
    """
    P5: When sensitive patterns are injected into random text,
    all injected patterns must be detected.

    **Validates: Requirements 4.1, 4.2**
    """

    @given(
        base_text=clean_text_strategy(),
        patterns=st.lists(sensitive_pattern_strategy(), min_size=1, max_size=5),
    )
    @settings(max_examples=30)
    def test_injected_patterns_detected(self, base_text, patterns):
        """All injected sensitive patterns are detected in the review."""
        tool = ContentReviewTool()

        # Inject patterns into the text
        words = base_text.split()
        content_parts = []
        injected_types = set()

        for i, (ptype, value) in enumerate(patterns):
            # Insert pattern between words
            insert_pos = min(i, len(words))
            content_parts.append(" ".join(words[:insert_pos]))
            content_parts.append(f" {value} ")
            words = words[insert_pos:]
            injected_types.add(ptype)

        content_parts.append(" ".join(words))
        content = " ".join(content_parts)

        result_json = tool.review_content(content=content, content_type="text")
        result = json.loads(result_json)

        assert result["passed"] is False, (
            f"Should fail with injected patterns: {injected_types}"
        )
        assert len(result["issues"]) > 0, "Should detect at least one issue"

        detected_types = {issue["type"] for issue in result["issues"]}
        for ptype in injected_types:
            assert ptype in detected_types, (
                f"Pattern type '{ptype}' was injected but not detected. "
                f"Detected: {detected_types}"
            )

    @given(
        account_id=aws_account_id_strategy(),
        content_type=st.sampled_from(["text", "markdown", "html"]),
    )
    @settings(max_examples=20)
    def test_account_id_detected_all_formats(self, account_id, content_type):
        """AWS account IDs are detected across all content formats."""
        tool = ContentReviewTool()

        if content_type == "html":
            content = f"<p>Account: {account_id}</p>"
        elif content_type == "markdown":
            content = f"## Config\nAccount ID: {account_id}\n"
        else:
            content = f"The account is {account_id} for this project."

        result_json = tool.review_content(content=content, content_type=content_type)
        result = json.loads(result_json)

        assert result["passed"] is False
        types = {i["type"] for i in result["issues"]}
        assert "aws_account_id" in types


class TestP6CleanContentPass:
    """
    P6: Content without any sensitive patterns must pass review.

    **Validates: Requirements 4.3**
    """

    @given(text=clean_text_strategy())
    @settings(max_examples=30)
    def test_clean_text_passes(self, text):
        """Clean lowercase text always passes review."""
        tool = ContentReviewTool()

        result_json = tool.review_content(content=text, content_type="text")
        result = json.loads(result_json)

        assert result["passed"] is True, (
            f"Clean text should pass but got issues: {result.get('issues')}"
        )
        assert len(result["issues"]) == 0

    @given(
        text=clean_text_strategy(),
        content_type=st.sampled_from(["text", "markdown", "html"]),
    )
    @settings(max_examples=20)
    def test_clean_content_passes_all_formats(self, text, content_type):
        """Clean content passes review regardless of format."""
        tool = ContentReviewTool()

        if content_type == "html":
            content = f"<div><p>{text}</p></div>"
        elif content_type == "markdown":
            content = f"# Title\n\n{text}\n"
        else:
            content = text

        result_json = tool.review_content(content=content, content_type=content_type)
        result = json.loads(result_json)

        assert result["passed"] is True, (
            f"Clean {content_type} should pass: {result.get('issues')}"
        )
