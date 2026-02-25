"""
AWS Pricing Tool for Zmead AI Agent.
Queries AWS Pricing API for real-time product pricing information.
"""

import json
import logging
from typing import Optional

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from strands import tool

logger = logging.getLogger(__name__)


class AWSPricingTool:
    """
    Tool for querying AWS product pricing via the AWS Pricing API.

    The Pricing API is only available in us-east-1 and ap-south-1.
    This tool always uses us-east-1 for the API client.
    """

    def __init__(self, region: str = "us-east-1"):
        """
        Initialize the AWS Pricing tool.

        Args:
            region: Default region for price queries (not the API endpoint region).
                    The Pricing API client is always fixed to us-east-1.
        """
        self.region = region
        self._pricing_client = None
        logger.info(
            f"AWSPricingTool initialized with default query region={region}"
        )

    @property
    def pricing_client(self):
        """Lazy initialization of the AWS Pricing API client (always us-east-1)."""
        if self._pricing_client is None:
            self._pricing_client = boto3.client(
                "pricing", region_name="us-east-1"
            )
        return self._pricing_client

    @tool
    def query_price(
        self,
        service_code: str,
        region: Optional[str] = None,
        filters: Optional[dict] = None,
    ) -> str:
        """
        Query real-time AWS product pricing.

        Use this tool to look up current prices for any AWS service.
        You can filter by instance type, storage type, and other dimensions.

        Args:
            service_code: AWS service code (e.g. "AmazonEC2", "AmazonS3",
                          "AmazonRDS", "AWSLambda", "AmazonDynamoDB")
            region: AWS region to query prices for (e.g. "us-east-1",
                    "ap-southeast-1"). Defaults to us-east-1.
            filters: Optional filtering conditions as key-value pairs.
                     Keys are attribute names (e.g. "instanceType",
                     "storageClass", "volumeType", "databaseEngine").
                     Values are the desired attribute values
                     (e.g. "t3.micro", "Standard", "gp3", "MySQL").

        Returns:
            JSON string with pricing information:
            {
                "service": "<service_code>",
                "region": "<region>",
                "dimensions": [
                    {"name": "<dimension>", "unit": "<unit>", "price": "<price>"}
                ]
            }
            On error:
            {"error": "<message>", "suggestion": "Please retry later"}
        """
        query_region = region or self.region or "us-east-1"

        try:
            logger.info(
                f"Querying price for service={service_code}, "
                f"region={query_region}, filters={filters}"
            )

            # Build filter list for the Pricing API
            api_filters = self._build_filters(
                service_code, query_region, filters
            )

            # Call AWS Pricing API GetProducts
            response = self.pricing_client.get_products(
                ServiceCode=service_code,
                Filters=api_filters,
                MaxResults=20,
            )

            # Parse the price list from the response
            dimensions = self._parse_price_list(response.get("PriceList", []))

            result = {
                "service": service_code,
                "region": query_region,
                "dimensions": dimensions,
            }

            logger.info(
                f"Price query completed: {len(dimensions)} dimension(s) found"
            )
            return json.dumps(result, ensure_ascii=False)

        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code", "Unknown")
            error_msg = e.response.get("Error", {}).get("Message", str(e))
            logger.error(
                f"AWS Pricing API ClientError: {error_code} - {error_msg}"
            )
            return json.dumps(
                {
                    "error": f"AWS Pricing API error ({error_code}): {error_msg}",
                    "suggestion": "Please retry later or check the service code and filters.",
                },
                ensure_ascii=False,
            )

        except BotoCoreError as e:
            logger.error(f"AWS BotoCoreError: {e}", exc_info=True)
            return json.dumps(
                {
                    "error": f"AWS connection error: {str(e)}",
                    "suggestion": "Please retry later. The AWS Pricing API may be temporarily unavailable.",
                },
                ensure_ascii=False,
            )

        except Exception as e:
            logger.error(f"Unexpected error in query_price: {e}", exc_info=True)
            return json.dumps(
                {
                    "error": f"Unexpected error: {str(e)}",
                    "suggestion": "Please retry later or try a different query.",
                },
                ensure_ascii=False,
            )

    def _build_filters(
        self,
        service_code: str,
        region: str,
        filters: Optional[dict] = None,
    ) -> list:
        """
        Build the Filters parameter for the Pricing API GetProducts call.

        Args:
            service_code: AWS service code
            region: Target AWS region for pricing
            filters: User-provided filter key-value pairs

        Returns:
            List of filter dicts for the Pricing API
        """
        api_filters = [
            {
                "Type": "TERM_MATCH",
                "Field": "regionCode",
                "Value": region,
            },
        ]

        if filters:
            for field_name, value in filters.items():
                api_filters.append(
                    {
                        "Type": "TERM_MATCH",
                        "Field": field_name,
                        "Value": str(value),
                    }
                )

        return api_filters

    def _parse_price_list(self, price_list: list) -> list:
        """
        Parse the PriceList from the Pricing API response and extract
        structured price dimensions.

        Each item in price_list is a JSON string containing product
        attributes and pricing terms.

        Args:
            price_list: List of JSON strings from GetProducts response

        Returns:
            List of dimension dicts: [{"name": str, "unit": str, "price": str}]
        """
        dimensions = []

        for price_item_str in price_list:
            try:
                if isinstance(price_item_str, str):
                    price_item = json.loads(price_item_str)
                else:
                    price_item = price_item_str

                # Extract product description for the dimension name
                product = price_item.get("product", {})
                attributes = product.get("attributes", {})
                dimension_name = (
                    attributes.get("usagetype", "")
                    or attributes.get("instanceType", "")
                    or attributes.get("group", "")
                    or attributes.get("productFamily", "Unknown")
                )

                # Extract pricing from OnDemand terms
                terms = price_item.get("terms", {})
                on_demand = terms.get("OnDemand", {})

                for _term_key, term_value in on_demand.items():
                    price_dimensions = term_value.get("priceDimensions", {})
                    for _dim_key, dim_value in price_dimensions.items():
                        unit = dim_value.get("unit", "Unknown")
                        price_per_unit = dim_value.get("pricePerUnit", {})
                        usd_price = price_per_unit.get("USD", "0.0000000000")

                        description = dim_value.get("description", dimension_name)

                        dimensions.append(
                            {
                                "name": description or dimension_name,
                                "unit": unit,
                                "price": usd_price,
                            }
                        )

            except (json.JSONDecodeError, KeyError, TypeError) as e:
                logger.warning(f"Failed to parse price item: {e}")
                continue

        return dimensions
