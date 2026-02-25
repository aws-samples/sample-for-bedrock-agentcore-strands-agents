"""
Property-Based Tests for CompetitorMappingTool.

P17: Mapping result structure property
P18: Unknown product degradation property
"""

import json
import pytest
from hypothesis import given, strategies as st, settings

from app.agent.tools.competitor_mapping import CompetitorMappingTool


@pytest.fixture
def tool():
    return CompetitorMappingTool()


# Known products from the mapping data for P17
KNOWN_PRODUCTS = [
    ("ECS", "aliyun"),
    ("OSS", "aliyun"),
    ("RDS", "aliyun"),
    ("SLB", "aliyun"),
    ("MaxCompute", "aliyun"),
    ("Azure Virtual Machines", "azure"),
    ("Cosmos DB", "azure"),
    ("Azure Blob Storage", "azure"),
    ("Azure Functions", "azure"),
    ("Azure Kubernetes Service", "azure"),
    ("Compute Engine", "gcp"),
    ("BigQuery", "gcp"),
    ("Cloud Storage", "gcp"),
    ("Cloud Run", "gcp"),
    ("Cloud Spanner", "gcp"),
]


class TestP17MappingResultStructure:
    """
    P17: For any known competitor product, the mapping result must contain
    aws_product, comparison, and advantages fields.

    **Validates: Requirements 3.2**
    """

    @given(data=st.data())
    @settings(max_examples=30)
    def test_known_product_returns_required_fields(self, data):
        """Known products always return structured results with required fields."""
        tool = CompetitorMappingTool()
        product_name, provider = data.draw(st.sampled_from(KNOWN_PRODUCTS))

        result_json = tool.map_competitor(product_name=product_name, provider=provider)
        result = json.loads(result_json)

        assert "error" not in result, f"Unexpected error for {product_name}: {result}"
        assert "aws_product" in result, f"Missing aws_product for {product_name}"
        assert "comparison" in result, f"Missing comparison for {product_name}"
        assert "advantages" in result, f"Missing advantages for {product_name}"
        assert isinstance(result["aws_product"], str)
        assert len(result["aws_product"]) > 0
        assert isinstance(result["comparison"], str)
        assert len(result["comparison"]) > 0

    @given(data=st.data())
    @settings(max_examples=20)
    def test_known_product_exact_match(self, data):
        """Known products should return exact_match=True."""
        tool = CompetitorMappingTool()
        product_name, provider = data.draw(st.sampled_from(KNOWN_PRODUCTS))

        result_json = tool.map_competitor(product_name=product_name, provider=provider)
        result = json.loads(result_json)

        assert result.get("exact_match") is True, (
            f"{product_name} ({provider}) should be exact match"
        )


class TestP18UnknownProductDegradation:
    """
    P18: For any unknown/random product name, the tool must not raise exceptions
    and must return a result containing the closest AWS product and differences field.

    **Validates: Requirements 3.4**
    """

    @given(
        product_name=st.text(
            alphabet=st.characters(whitelist_categories=("L", "N", "Zs")),
            min_size=3,
            max_size=50,
        )
    )
    @settings(max_examples=30)
    def test_unknown_product_no_exception(self, product_name):
        """Random product names never cause unhandled exceptions."""
        tool = CompetitorMappingTool()
        result_json = tool.map_competitor(product_name=product_name)
        result = json.loads(result_json)

        # Must always return valid JSON with these fields
        assert "aws_product" in result or "error" in result
        if "error" not in result:
            assert "differences" in result, f"Missing differences for unknown '{product_name}'"

    @given(
        product_name=st.from_regex(r"[A-Z][a-z]{5,15}X{3,5}\d{2,4}", fullmatch=True)
    )
    @settings(max_examples=20)
    def test_fabricated_product_returns_degraded_result(self, product_name):
        """Fabricated product names return exact_match=False with differences."""
        tool = CompetitorMappingTool()
        result_json = tool.map_competitor(product_name=product_name)
        result = json.loads(result_json)

        assert "error" not in result, f"Unexpected error: {result}"
        assert result.get("exact_match") is False, (
            f"Fabricated product '{product_name}' should not be exact match"
        )
        assert "differences" in result
        assert isinstance(result["differences"], str)
        assert len(result["differences"]) > 0
