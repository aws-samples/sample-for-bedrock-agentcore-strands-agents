"""
Competitor Mapping Tool for Zmead AI Agent.
Maps competitor cloud products (Alibaba Cloud, Azure, GCP) to AWS equivalents.
"""

import json
import logging
import os
from difflib import get_close_matches
from typing import Optional

from strands import tool

logger = logging.getLogger(__name__)


class CompetitorMappingTool:
    """
    Tool for mapping competitor cloud products to their AWS equivalents.

    Provides product name mapping, feature comparison summaries,
    AWS differentiation advantages, and key differences for
    Alibaba Cloud, Azure, and GCP products.
    """

    def __init__(self):
        """Initialize the Competitor Mapping Tool and load mapping data."""
        self.mapping_data = self._load_mapping_data()
        # Build a flattened lookup index for fast searching:
        # { (provider, normalized_product_name): original_product_name }
        self._product_index: dict[tuple[str, str], str] = {}
        # All product names across all providers for fuzzy matching
        self._all_product_names: list[str] = []
        # Map from product name to (provider, original_key) for reverse lookup
        self._name_to_provider: dict[str, tuple[str, str]] = {}
        self._build_index()
        logger.info(
            f"CompetitorMappingTool initialized with "
            f"{len(self._all_product_names)} products across "
            f"{len(self.mapping_data.get('mappings', {}))} providers"
        )

    def _load_mapping_data(self) -> dict:
        """
        Load competitor mapping data from the JSON file.

        Returns:
            Dictionary containing the full mapping data structure.
        """
        data_path = os.path.join(
            os.path.dirname(__file__),
            "..",
            "data",
            "competitor_mapping.json",
        )
        data_path = os.path.normpath(data_path)

        try:
            with open(data_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            logger.info(f"Loaded competitor mapping data from {data_path}")
            return data
        except FileNotFoundError:
            logger.error(f"Competitor mapping data file not found: {data_path}")
            return {"version": "0", "mappings": {}}
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse competitor mapping JSON: {e}")
            return {"version": "0", "mappings": {}}

    def _build_index(self) -> None:
        """
        Build a flattened search index from the mapping data for fast lookups.

        Creates:
        - _product_index: maps (provider, normalized_name) -> original product key
        - _all_product_names: list of all product names for fuzzy matching
        - _name_to_provider: maps product_name -> (provider, original_key)
        """
        mappings = self.mapping_data.get("mappings", {})

        for provider, provider_data in mappings.items():
            products = provider_data.get("products", {})
            for product_key, _product_info in products.items():
                normalized = product_key.strip().lower()
                self._product_index[(provider, normalized)] = product_key
                self._all_product_names.append(product_key)
                self._name_to_provider[product_key] = (provider, product_key)
                # Also index by normalized name for cross-reference
                self._name_to_provider[normalized] = (provider, product_key)

    def _find_product(
        self, product_name: str, provider: Optional[str] = None
    ) -> Optional[tuple[str, str, dict]]:
        """
        Find a product in the mapping data by name and optional provider.

        Performs exact match first (case-insensitive), then tries partial
        substring matching.

        Args:
            product_name: The competitor product name to look up.
            provider: Optional provider key (aliyun/azure/gcp) to narrow search.

        Returns:
            Tuple of (provider_key, product_key, product_data) if found,
            or None if not found.
        """
        normalized_name = product_name.strip().lower()
        mappings = self.mapping_data.get("mappings", {})

        providers_to_search = (
            [provider] if provider and provider in mappings else list(mappings.keys())
        )

        # 1. Exact match (case-insensitive)
        for prov in providers_to_search:
            if (prov, normalized_name) in self._product_index:
                original_key = self._product_index[(prov, normalized_name)]
                product_data = mappings[prov]["products"][original_key]
                return (prov, original_key, product_data)

        # 2. Substring / partial match
        for prov in providers_to_search:
            products = mappings[prov].get("products", {})
            for product_key in products:
                key_lower = product_key.lower()
                # Check if the search term is contained in the product key
                # or the product key is contained in the search term
                if normalized_name in key_lower or key_lower in normalized_name:
                    return (prov, product_key, products[product_key])

        return None

    def _find_closest_product(
        self, product_name: str, provider: Optional[str] = None
    ) -> Optional[tuple[str, str, dict, float]]:
        """
        Find the closest matching product using fuzzy matching.

        Uses difflib.get_close_matches for fuzzy string matching against
        all known product names.

        Args:
            product_name: The product name to find a close match for.
            provider: Optional provider to narrow the search scope.

        Returns:
            Tuple of (provider_key, product_key, product_data, similarity_score)
            if a close match is found, or None if no reasonable match exists.
        """
        mappings = self.mapping_data.get("mappings", {})

        # Build candidate list based on provider filter
        if provider and provider in mappings:
            candidates = list(mappings[provider].get("products", {}).keys())
        else:
            candidates = self._all_product_names

        if not candidates:
            return None

        # Use difflib for fuzzy matching
        close_matches = get_close_matches(
            product_name, candidates, n=1, cutoff=0.3
        )

        if not close_matches:
            # Try matching against lowercase versions
            lower_candidates = [c.lower() for c in candidates]
            lower_matches = get_close_matches(
                product_name.lower(), lower_candidates, n=1, cutoff=0.3
            )
            if lower_matches:
                # Find the original-case version
                idx = lower_candidates.index(lower_matches[0])
                close_matches = [candidates[idx]]

        if not close_matches:
            return None

        matched_name = close_matches[0]

        # Look up the matched product
        if provider and provider in mappings:
            products = mappings[provider].get("products", {})
            if matched_name in products:
                return (provider, matched_name, products[matched_name], 0.0)
        else:
            # Find which provider has this product
            for prov, prov_data in mappings.items():
                products = prov_data.get("products", {})
                if matched_name in products:
                    return (prov, matched_name, products[matched_name], 0.0)

        return None

    @tool
    def map_competitor(
        self, product_name: str, provider: Optional[str] = None
    ) -> str:
        """
        Look up the AWS equivalent for a competitor cloud product.

        Use this tool when you need to find the AWS product that corresponds
        to a competitor's cloud product (Alibaba Cloud, Azure, or GCP).
        Returns the AWS product name, feature comparison, advantages,
        and key differences.

        Args:
            product_name: The competitor product name to look up
                          (e.g. "ECS", "Cosmos DB", "BigQuery", "Cloud Run").
            provider: Optional cloud provider to narrow the search.
                      One of "aliyun", "azure", "gcp".
                      If not specified, searches all providers.

        Returns:
            JSON string with mapping result:
            {
                "aws_product": "<AWS product name>",
                "comparison": "<feature comparison summary>",
                "advantages": "<AWS differentiation advantages>",
                "differences": "<key differences>",
                "provider": "<source provider>",
                "competitor_product": "<original product name>",
                "exact_match": true/false
            }
            If no exact match, returns the closest product with
            exact_match=false and additional context in differences.
        """
        try:
            logger.info(
                f"Mapping competitor product: '{product_name}', "
                f"provider={provider}"
            )

            # Normalize provider input
            if provider:
                provider = provider.strip().lower()
                # Support common aliases
                provider_aliases = {
                    "alibaba": "aliyun",
                    "alibaba cloud": "aliyun",
                    "阿里云": "aliyun",
                    "microsoft": "azure",
                    "microsoft azure": "azure",
                    "google": "gcp",
                    "google cloud": "gcp",
                }
                provider = provider_aliases.get(provider, provider)

            # Try exact / substring match first
            result = self._find_product(product_name, provider)

            if result:
                prov, product_key, product_data = result
                mappings = self.mapping_data.get("mappings", {})
                provider_display = mappings[prov].get("display_name", prov)

                response = {
                    "aws_product": product_data["aws_product"],
                    "comparison": product_data["comparison"],
                    "advantages": product_data["advantages"],
                    "differences": product_data["differences"],
                    "provider": provider_display,
                    "competitor_product": product_key,
                    "exact_match": True,
                }

                logger.info(
                    f"Exact match found: {product_key} -> "
                    f"{product_data['aws_product']}"
                )
                return json.dumps(response, ensure_ascii=False)

            # No exact match — try fuzzy matching
            closest = self._find_closest_product(product_name, provider)

            if closest:
                prov, product_key, product_data, _score = closest
                mappings = self.mapping_data.get("mappings", {})
                provider_display = mappings[prov].get("display_name", prov)

                response = {
                    "aws_product": product_data["aws_product"],
                    "comparison": product_data["comparison"],
                    "advantages": product_data["advantages"],
                    "differences": (
                        f"Note: '{product_name}' was not found in the mapping "
                        f"database. The closest match is '{product_key}' from "
                        f"{provider_display}. "
                        f"{product_data['differences']}"
                    ),
                    "provider": provider_display,
                    "competitor_product": product_key,
                    "exact_match": False,
                }

                logger.info(
                    f"Fuzzy match found: '{product_name}' -> "
                    f"'{product_key}' ({provider_display})"
                )
                return json.dumps(response, ensure_ascii=False)

            # No match at all
            response = {
                "aws_product": "No direct mapping found",
                "comparison": (
                    f"The product '{product_name}' could not be matched to "
                    f"any known competitor product in the mapping database."
                ),
                "advantages": (
                    "AWS offers a comprehensive suite of 200+ services. "
                    "Please describe the product's functionality so I can "
                    "recommend the most suitable AWS service."
                ),
                "differences": (
                    f"'{product_name}' is not in the current mapping database "
                    f"which covers major products from Alibaba Cloud, Azure, "
                    f"and GCP. The product may be a niche or recently launched "
                    f"service."
                ),
                "provider": provider or "unknown",
                "competitor_product": product_name,
                "exact_match": False,
            }

            logger.info(
                f"No match found for '{product_name}'"
            )
            return json.dumps(response, ensure_ascii=False)

        except Exception as e:
            logger.error(
                f"Error in map_competitor: {e}", exc_info=True
            )
            return json.dumps(
                {
                    "error": f"Failed to map competitor product: {str(e)}",
                    "suggestion": "Please try again with a different product name.",
                },
                ensure_ascii=False,
            )
