"""
Property-Based Tests for AWS Pricing Tool.

Tests P1 (structured output) and P2 (error handling) properties
using Hypothesis to verify correctness across many inputs.
"""

import json
from unittest.mock import MagicMock, patch, PropertyMock

import pytest
from botocore.exceptions import BotoCoreError, ClientError
from hypothesis import given, settings, strategies as st

from app.agent.tools.aws_pricing import AWSPricingTool


# ---------------------------------------------------------------------------
# Strategies – smart generators that constrain to the realistic input space
# ---------------------------------------------------------------------------

# Known AWS service codes that the Pricing API accepts
AWS_SERVICE_CODES = st.sampled_from([
    "AmazonEC2",
    "AmazonS3",
    "AmazonRDS",
    "AWSLambda",
    "AmazonDynamoDB",
    "AmazonCloudFront",
    "AmazonElastiCache",
    "AmazonRedshift",
    "AmazonSageMaker",
    "AmazonEKS",
    "AmazonECS",
    "AmazonRoute53",
    "AmazonSNS",
    "AmazonSQS",
    "AmazonKinesis",
])

# Valid AWS region codes
AWS_REGIONS = st.sampled_from([
    "us-east-1",
    "us-west-2",
    "eu-west-1",
    "ap-southeast-1",
    "ap-northeast-1",
])

# Strategy for generating realistic Pricing API PriceList items
PRICE_DIMENSION = st.fixed_dictionaries({
    "description": st.text(min_size=1, max_size=100),
    "unit": st.sampled_from(["Hrs", "GB", "GB-Mo", "Requests", "Count"]),
    "pricePerUnit": st.fixed_dictionaries({
        "USD": st.from_regex(r"[0-9]{1,3}\.[0-9]{4,10}", fullmatch=True),
    }),
})

PRICE_LIST_ITEM = st.builds(
    lambda usagetype, instance_type, product_family, dims: json.dumps({
        "product": {
            "attributes": {
                "usagetype": usagetype,
                "instanceType": instance_type,
                "productFamily": product_family,
            }
        },
        "terms": {
            "OnDemand": {
                "term_1": {
                    "priceDimensions": {
                        f"dim_{i}": d for i, d in enumerate(dims)
                    }
                }
            }
        },
    }),
    usagetype=st.text(min_size=1, max_size=50),
    instance_type=st.sampled_from(["t3.micro", "m5.large", "r6g.xlarge", ""]),
    product_family=st.sampled_from(["Compute Instance", "Storage", "Data Transfer"]),
    dims=st.lists(PRICE_DIMENSION, min_size=1, max_size=3),
)

# Optional filter dictionaries
FILTER_DICT = st.one_of(
    st.none(),
    st.fixed_dictionaries({
        "instanceType": st.sampled_from(["t3.micro", "m5.large", "r6g.xlarge"]),
    }),
    st.fixed_dictionaries({
        "storageClass": st.sampled_from(["Standard", "IntelligentTiering"]),
    }),
)


def _make_mock_pricing_client(price_list_items: list) -> MagicMock:
    """Create a mock boto3 pricing client that returns the given PriceList."""
    mock_client = MagicMock()
    mock_client.get_products.return_value = {
        "PriceList": price_list_items,
        "NextToken": None,
    }
    return mock_client


# ---------------------------------------------------------------------------
# P1: Structured Output Property
# **Validates: Requirements 1.1, 1.4**
#
# For any valid service_code and region, query_price returns JSON that
# MUST contain "service", "region", and "dimensions" fields.
# Each dimension MUST contain "name", "unit", and "price" fields.
# ---------------------------------------------------------------------------


class TestP1StructuredOutput:
    """P1: Structured output property – validates Requirements 1.1, 1.4."""

    @given(
        service_code=AWS_SERVICE_CODES,
        region=AWS_REGIONS,
        price_items=st.lists(PRICE_LIST_ITEM, min_size=1, max_size=5),
        filters=FILTER_DICT,
    )
    @settings(max_examples=50, deadline=None)
    def test_query_price_returns_structured_json(
        self, service_code, region, price_items, filters
    ):
        """
        **Validates: Requirements 1.1, 1.4**

        For any valid service_code and region with a successful API response,
        the returned JSON must contain service, region, and dimensions fields.
        Each dimension must have name, unit, and price.
        """
        tool = AWSPricingTool(region="us-east-1")
        tool._pricing_client = _make_mock_pricing_client(price_items)

        result_str = tool.query_price(
            service_code=service_code,
            region=region,
            filters=filters,
        )

        # Must be valid JSON
        result = json.loads(result_str)

        # Top-level required fields
        assert "service" in result, "Missing 'service' field"
        assert "region" in result, "Missing 'region' field"
        assert "dimensions" in result, "Missing 'dimensions' field"

        # service and region must echo back the inputs
        assert result["service"] == service_code
        assert result["region"] == region

        # dimensions must be a list
        assert isinstance(result["dimensions"], list)

        # Each dimension must have the required sub-fields
        for dim in result["dimensions"]:
            assert isinstance(dim, dict), f"Dimension is not a dict: {dim}"
            assert "name" in dim, f"Dimension missing 'name': {dim}"
            assert "unit" in dim, f"Dimension missing 'unit': {dim}"
            assert "price" in dim, f"Dimension missing 'price': {dim}"
            # All values must be strings
            assert isinstance(dim["name"], str)
            assert isinstance(dim["unit"], str)
            assert isinstance(dim["price"], str)

    @given(
        service_code=AWS_SERVICE_CODES,
        region=AWS_REGIONS,
    )
    @settings(max_examples=30, deadline=None)
    def test_empty_price_list_returns_valid_structure(
        self, service_code, region
    ):
        """
        **Validates: Requirements 1.1, 1.4**

        Even when the API returns an empty PriceList, the output must
        still contain the required top-level fields with an empty
        dimensions list.
        """
        tool = AWSPricingTool(region="us-east-1")
        tool._pricing_client = _make_mock_pricing_client([])

        result_str = tool.query_price(
            service_code=service_code,
            region=region,
        )

        result = json.loads(result_str)

        assert "service" in result
        assert "region" in result
        assert "dimensions" in result
        assert result["service"] == service_code
        assert result["region"] == region
        assert result["dimensions"] == []


# ---------------------------------------------------------------------------
# P2: Error Handling Property
# **Validates: Requirements 1.3**
#
# For any invalid input or API error, query_price returns JSON containing
# an "error" field and a "suggestion" field, and never raises an uncaught
# exception.
# ---------------------------------------------------------------------------

# Strategy: random strings that are unlikely to be valid AWS service codes
RANDOM_SERVICE_CODES = st.text(
    alphabet=st.characters(whitelist_categories=("L", "N", "P", "S")),
    min_size=1,
    max_size=100,
)


def _make_client_error(code: str = "ValidationException", message: str = "Invalid service code") -> ClientError:
    """Create a botocore ClientError with the given code and message."""
    return ClientError(
        error_response={"Error": {"Code": code, "Message": message}},
        operation_name="GetProducts",
    )


# Strategies for generating realistic AWS API errors
CLIENT_ERROR_CODES = st.sampled_from([
    "ValidationException",
    "InvalidParameterException",
    "NotFoundException",
    "ExpiredNextTokenException",
    "InternalErrorException",
    "ThrottlingException",
    "AccessDeniedException",
])

CLIENT_ERROR_MESSAGES = st.text(min_size=1, max_size=200)


class TestP2ErrorHandling:
    """P2: Error handling property – validates Requirements 1.3."""

    @given(
        service_code=RANDOM_SERVICE_CODES,
        region=AWS_REGIONS,
        error_code=CLIENT_ERROR_CODES,
        error_message=CLIENT_ERROR_MESSAGES,
    )
    @settings(max_examples=50, deadline=None)
    def test_client_error_returns_error_json(
        self, service_code, region, error_code, error_message
    ):
        """
        **Validates: Requirements 1.3**

        When the AWS Pricing API raises a ClientError for any service_code,
        query_price must return JSON with "error" and "suggestion" fields
        and must NOT raise an uncaught exception.
        """
        tool = AWSPricingTool(region="us-east-1")
        mock_client = MagicMock()
        mock_client.get_products.side_effect = ClientError(
            error_response={"Error": {"Code": error_code, "Message": error_message}},
            operation_name="GetProducts",
        )
        tool._pricing_client = mock_client

        # Must not raise any exception
        result_str = tool.query_price(
            service_code=service_code,
            region=region,
        )

        # Must be valid JSON
        result = json.loads(result_str)

        # Must contain error and suggestion fields
        assert "error" in result, "Missing 'error' field in error response"
        assert "suggestion" in result, "Missing 'suggestion' field in error response"

        # error must be a non-empty string
        assert isinstance(result["error"], str)
        assert len(result["error"]) > 0

        # suggestion must be a non-empty string
        assert isinstance(result["suggestion"], str)
        assert len(result["suggestion"]) > 0

        # Must NOT contain the success fields
        assert "dimensions" not in result, "Error response should not contain 'dimensions'"

    @given(
        service_code=RANDOM_SERVICE_CODES,
        region=AWS_REGIONS,
    )
    @settings(max_examples=50, deadline=None)
    def test_botocore_error_returns_error_json(
        self, service_code, region
    ):
        """
        **Validates: Requirements 1.3**

        When the AWS Pricing API raises a BotoCoreError (e.g. connection
        timeout), query_price must return JSON with "error" and "suggestion"
        fields and must NOT raise an uncaught exception.
        """
        tool = AWSPricingTool(region="us-east-1")
        mock_client = MagicMock()
        mock_client.get_products.side_effect = BotoCoreError()
        tool._pricing_client = mock_client

        # Must not raise any exception
        result_str = tool.query_price(
            service_code=service_code,
            region=region,
        )

        # Must be valid JSON
        result = json.loads(result_str)

        # Must contain error and suggestion fields
        assert "error" in result, "Missing 'error' field in error response"
        assert "suggestion" in result, "Missing 'suggestion' field in error response"

        # error must be a non-empty string
        assert isinstance(result["error"], str)
        assert len(result["error"]) > 0

        # suggestion must be a non-empty string
        assert isinstance(result["suggestion"], str)
        assert len(result["suggestion"]) > 0

    @given(
        service_code=RANDOM_SERVICE_CODES,
        region=AWS_REGIONS,
    )
    @settings(max_examples=50, deadline=None)
    def test_unexpected_exception_returns_error_json(
        self, service_code, region
    ):
        """
        **Validates: Requirements 1.3**

        When the AWS Pricing API raises an unexpected exception (e.g.
        RuntimeError, ValueError), query_price must still return JSON
        with "error" and "suggestion" fields and must NOT raise an
        uncaught exception.
        """
        tool = AWSPricingTool(region="us-east-1")
        mock_client = MagicMock()
        mock_client.get_products.side_effect = RuntimeError("Unexpected internal failure")
        tool._pricing_client = mock_client

        # Must not raise any exception
        result_str = tool.query_price(
            service_code=service_code,
            region=region,
        )

        # Must be valid JSON
        result = json.loads(result_str)

        # Must contain error and suggestion fields
        assert "error" in result, "Missing 'error' field in error response"
        assert "suggestion" in result, "Missing 'suggestion' field in error response"

        # error must be a non-empty string
        assert isinstance(result["error"], str)
        assert len(result["error"]) > 0
