"""
Property-Based Tests for Architecture Diagram Tool.

Tests P3 (structured XML output) property using Hypothesis to verify
that generate_diagram produces valid draw.io XML across many random inputs.
"""

import json
import defusedxml.ElementTree as ET
from unittest.mock import MagicMock, patch

import pytest
from hypothesis import given, settings, strategies as st

from app.agent.tools.architecture_diagram import ArchitectureDiagramTool


# ---------------------------------------------------------------------------
# Strategies – smart generators constrained to realistic AWS input space
# ---------------------------------------------------------------------------

# Known AWS service types from aws_icons.json
AWS_SERVICE_TYPES = st.sampled_from([
    "EC2", "Lambda", "ECS", "EKS", "Fargate", "Batch", "Lightsail",
    "S3", "EBS", "EFS", "FSx", "Glacier",
    "RDS", "DynamoDB", "ElastiCache", "Redshift", "Aurora", "Neptune", "DocumentDB",
    "VPC", "CloudFront", "Route53", "APIGateway", "ELB", "ALB", "NLB",
    "IAM", "Cognito", "WAF", "Shield", "KMS", "SecretsManager", "GuardDuty",
    "SQS", "SNS", "EventBridge", "StepFunctions", "AppSync",
    "Kinesis", "Athena", "EMR", "Glue", "QuickSight",
    "CloudWatch", "CloudFormation", "CloudTrail", "SystemsManager",
    "ECR", "SageMaker", "Bedrock",
])

LAYOUT_TYPES = st.sampled_from(["horizontal", "vertical", "grouped"])

# Strategy for a single component dict
COMPONENT = st.fixed_dictionaries(
    {
        "id": st.from_regex(r"[a-z]{1,4}-[0-9]{1,3}", fullmatch=True),
        "type": AWS_SERVICE_TYPES,
        "label": st.text(min_size=1, max_size=30, alphabet=st.characters(
            whitelist_categories=("L", "N", "Zs"),
        )),
    },
    optional={
        "group": st.sampled_from(["VPC", "Subnet", "Public", "Private", "Backend"]),
    },
)

# Strategy for a list of components (1 to 15 components)
COMPONENT_LIST = st.lists(COMPONENT, min_size=1, max_size=15).map(
    # Ensure unique ids by appending index suffix
    lambda comps: [
        {**c, "id": f"{c['id']}-{i}"} for i, c in enumerate(comps)
    ]
)

# Optional title
TITLE = st.one_of(st.none(), st.text(min_size=1, max_size=50, alphabet=st.characters(
    whitelist_categories=("L", "N", "Zs"),
)))

# Fake S3 URL returned by the mock
FAKE_S3_URL = "https://test-bucket.s3.us-east-1.amazonaws.com/test-user/test-conv/diagrams/diagram_abc12345.drawio"


def _create_tool_with_mocked_s3() -> ArchitectureDiagramTool:
    """Create an ArchitectureDiagramTool with S3 upload mocked."""
    tool = ArchitectureDiagramTool.__new__(ArchitectureDiagramTool)
    tool.user_id = "test-user"
    tool.conversation_id = "test-conv"
    tool.s3 = MagicMock()
    tool._templates = {}
    tool._service_map = {}
    tool._categories = {}
    tool._styles = {}
    # Load real templates so XML generation works correctly
    tool._load_templates()
    # Mock only the S3 upload
    tool._upload_xml_to_s3 = MagicMock(return_value=FAKE_S3_URL)
    return tool


# ---------------------------------------------------------------------------
# P3: Structured XML Output Property
# **Validates: Requirements 2.1, 2.2**
#
# For any valid list of AWS components, generate_diagram returns JSON that:
# 1. Is valid JSON
# 2. Contains "xml", "s3_url", and "component_count" fields
# 3. The "xml" field is parseable by xml.etree.ElementTree
# 4. The "xml" contains an mxGraphModel root element
# 5. The "component_count" matches the input component list length
# 6. The "s3_url" is a non-empty string
# ---------------------------------------------------------------------------


class TestP3StructuredXMLOutput:
    """P3: Structured XML output property – validates Requirements 2.1, 2.2."""

    @given(
        components=COMPONENT_LIST,
        layout=LAYOUT_TYPES,
        title=TITLE,
    )
    @settings(max_examples=50, deadline=None)
    def test_generate_diagram_returns_valid_structured_json(
        self, components, layout, title,
    ):
        """
        **Validates: Requirements 2.1, 2.2**

        For any valid list of AWS components with any layout and optional title,
        generate_diagram must return valid JSON containing xml, s3_url, and
        component_count fields.
        """
        tool = _create_tool_with_mocked_s3()

        result_str = tool.generate_diagram(
            components=components,
            layout=layout,
            title=title,
        )

        # Must be valid JSON
        result = json.loads(result_str)

        # Must NOT be an error response
        assert "error" not in result, f"Unexpected error: {result.get('error')}"

        # Top-level required fields
        assert "xml" in result, "Missing 'xml' field"
        assert "s3_url" in result, "Missing 's3_url' field"
        assert "component_count" in result, "Missing 'component_count' field"

    @given(
        components=COMPONENT_LIST,
        layout=LAYOUT_TYPES,
        title=TITLE,
    )
    @settings(max_examples=50, deadline=None)
    def test_xml_is_parseable(self, components, layout, title):
        """
        **Validates: Requirements 2.1, 2.2**

        The xml field in the result must be parseable by xml.etree.ElementTree
        and must have an mxGraphModel root element, confirming draw.io
        compatible XML output.
        """
        tool = _create_tool_with_mocked_s3()

        result_str = tool.generate_diagram(
            components=components,
            layout=layout,
            title=title,
        )
        result = json.loads(result_str)
        xml_content = result["xml"]

        # Must be parseable XML
        root = ET.fromstring(xml_content)

        # Root element must be mxGraphModel (draw.io format)
        assert root.tag == "mxGraphModel", (
            f"Expected root tag 'mxGraphModel', got '{root.tag}'"
        )

        # Must contain a <root> child element
        root_cell = root.find("root")
        assert root_cell is not None, "Missing <root> element inside mxGraphModel"

        # Must contain at least the two required base cells (id=0 and id=1)
        cells = root_cell.findall("mxCell")
        assert len(cells) >= 2, (
            f"Expected at least 2 base mxCell elements, got {len(cells)}"
        )

    @given(
        components=COMPONENT_LIST,
        layout=LAYOUT_TYPES,
    )
    @settings(max_examples=50, deadline=None)
    def test_component_count_matches_input(self, components, layout):
        """
        **Validates: Requirements 2.1, 2.2**

        The component_count in the result must exactly match the number of
        components provided in the input list.
        """
        tool = _create_tool_with_mocked_s3()

        result_str = tool.generate_diagram(
            components=components,
            layout=layout,
        )
        result = json.loads(result_str)

        assert result["component_count"] == len(components), (
            f"component_count={result['component_count']} != "
            f"input length={len(components)}"
        )

    @given(
        components=COMPONENT_LIST,
        layout=LAYOUT_TYPES,
    )
    @settings(max_examples=50, deadline=None)
    def test_s3_url_is_present(self, components, layout):
        """
        **Validates: Requirements 2.1, 2.2**

        The s3_url field must be a non-empty string, confirming the XML
        was uploaded to S3 storage.
        """
        tool = _create_tool_with_mocked_s3()

        result_str = tool.generate_diagram(
            components=components,
            layout=layout,
        )
        result = json.loads(result_str)

        assert isinstance(result["s3_url"], str), "s3_url must be a string"
        assert len(result["s3_url"]) > 0, "s3_url must not be empty"
        assert "s3" in result["s3_url"].lower(), "s3_url should reference S3"


# ---------------------------------------------------------------------------
# P4: Incremental Modification Preserves Other Components
# **Validates: Requirements 2.4**
#
# When a single component is updated or removed via modify_diagram,
# all OTHER components in the diagram must retain their original
# id and style attributes unchanged.
# ---------------------------------------------------------------------------

# Strategy: pick a random action (update or remove) for one component
MODIFICATION_ACTION = st.sampled_from(["update", "remove"])

# Strategy for update properties – change label or type
UPDATE_PROPERTIES = st.fixed_dictionaries(
    {},
    optional={
        "label": st.text(min_size=1, max_size=20, alphabet=st.characters(
            whitelist_categories=("L", "N", "Zs"),
        )),
        "type": AWS_SERVICE_TYPES,
    },
).filter(lambda d: len(d) > 0)  # at least one property to update


def _extract_vertex_cells(xml_str: str) -> dict:
    """Parse XML and return a dict of {cell_id: {value, style}} for all vertex cells.

    Skips the two base cells (id=0, id=1), group/container cells (connectable=0),
    and title cells (non-AWS text cells).
    """
    root = ET.fromstring(xml_str)
    root_cell = root.find("root")
    cells = {}
    for cell in root_cell.findall("mxCell"):
        cell_id = cell.get("id", "")
        # Skip base cells
        if cell_id in ("0", "1"):
            continue
        # Only vertex cells (components)
        if cell.get("vertex") != "1":
            continue
        # Skip group containers
        if cell.get("connectable") == "0":
            continue
        # Skip title cells (no AWS style pattern)
        style = cell.get("style", "")
        if "fontSize=18" in style and "fontStyle=1" in style:
            continue
        cells[cell_id] = {
            "value": cell.get("value", ""),
            "style": style,
        }
    return cells


class TestP4IncrementalModification:
    """P4: Incremental modification preserves other components – validates Requirements 2.4."""

    @given(
        components=st.lists(COMPONENT, min_size=2, max_size=10).map(
            lambda comps: [{**c, "id": f"{c['id']}-{i}"} for i, c in enumerate(comps)]
        ),
        layout=LAYOUT_TYPES,
        action=MODIFICATION_ACTION,
        update_props=UPDATE_PROPERTIES,
    )
    @settings(max_examples=50, deadline=None)
    def test_update_or_remove_preserves_other_components(
        self, components, layout, action, update_props,
    ):
        """
        **Validates: Requirements 2.4**

        Generate a diagram with multiple components, then apply a single
        update or remove modification to one randomly chosen component.
        Verify that all OTHER components retain their original cell id
        and style attributes unchanged.
        """
        tool = _create_tool_with_mocked_s3()

        # Step 1: Generate the original diagram
        gen_result_str = tool.generate_diagram(
            components=components,
            layout=layout,
        )
        gen_result = json.loads(gen_result_str)
        assert "error" not in gen_result, f"generate_diagram error: {gen_result.get('error')}"
        original_xml = gen_result["xml"]

        # Extract original vertex cells
        original_cells = _extract_vertex_cells(original_xml)
        assert len(original_cells) >= 2, (
            f"Expected at least 2 vertex cells, got {len(original_cells)}"
        )

        # Step 2: Pick one component to modify (by its label/value in the XML)
        # We pick the first component's label as the target
        target_component = components[0]
        target_label = tool._get_service_label(
            target_component.get("type", ""),
            target_component.get("label"),
        )

        # Find the target cell id in original XML
        target_cell_id = None
        for cid, info in original_cells.items():
            if info["value"] == target_label:
                target_cell_id = cid
                break

        # If we can't find the target by exact label match (e.g. duplicate labels),
        # skip this example gracefully
        if target_cell_id is None:
            return

        # Step 3: Build modification
        if action == "update":
            modification = {
                "action": "update",
                "component_id": target_label,
                "properties": update_props,
            }
        else:  # remove
            modification = {
                "action": "remove",
                "component_id": target_label,
            }

        # Step 4: Apply modification
        mod_result_str = tool.modify_diagram(
            existing_xml=original_xml,
            modifications=[modification],
        )
        mod_result = json.loads(mod_result_str)
        assert "error" not in mod_result, f"modify_diagram error: {mod_result.get('error')}"
        modified_xml = mod_result["xml"]

        # Step 5: Extract modified vertex cells
        modified_cells = _extract_vertex_cells(modified_xml)

        # Step 6: Verify all OTHER components are unchanged
        for cell_id, original_info in original_cells.items():
            if cell_id == target_cell_id:
                continue  # skip the modified component

            assert cell_id in modified_cells, (
                f"Cell id={cell_id} (value='{original_info['value']}') "
                f"disappeared after {action} on '{target_label}'"
            )
            modified_info = modified_cells[cell_id]

            assert modified_info["value"] == original_info["value"], (
                f"Cell id={cell_id}: value changed from "
                f"'{original_info['value']}' to '{modified_info['value']}' "
                f"after {action} on '{target_label}'"
            )
            assert modified_info["style"] == original_info["style"], (
                f"Cell id={cell_id}: style changed after "
                f"{action} on '{target_label}'"
            )

    @given(
        components=st.lists(COMPONENT, min_size=3, max_size=8).map(
            lambda comps: [{**c, "id": f"{c['id']}-{i}"} for i, c in enumerate(comps)]
        ),
        layout=LAYOUT_TYPES,
    )
    @settings(max_examples=50, deadline=None)
    def test_remove_reduces_component_count(
        self, components, layout,
    ):
        """
        **Validates: Requirements 2.4**

        After removing one component, the number of vertex cells in the
        modified XML should be exactly one less than the original (assuming
        the target was found and removed).
        """
        tool = _create_tool_with_mocked_s3()

        # Generate original diagram
        gen_result_str = tool.generate_diagram(
            components=components,
            layout=layout,
        )
        gen_result = json.loads(gen_result_str)
        assert "error" not in gen_result
        original_xml = gen_result["xml"]

        original_cells = _extract_vertex_cells(original_xml)

        # Pick the first component's label as target
        target_component = components[0]
        target_label = tool._get_service_label(
            target_component.get("type", ""),
            target_component.get("label"),
        )

        # Verify target exists
        target_found = any(
            info["value"] == target_label for info in original_cells.values()
        )
        if not target_found:
            return

        # Count how many cells have this exact label (could be duplicates)
        matching_count = sum(
            1 for info in original_cells.values()
            if info["value"] == target_label
        )

        # Apply remove
        mod_result_str = tool.modify_diagram(
            existing_xml=original_xml,
            modifications=[{
                "action": "remove",
                "component_id": target_label,
            }],
        )
        mod_result = json.loads(mod_result_str)
        assert "error" not in mod_result

        modified_cells = _extract_vertex_cells(mod_result["xml"])

        # The remove operation finds the FIRST matching cell, so exactly
        # one cell should be removed
        assert len(modified_cells) == len(original_cells) - 1, (
            f"Expected {len(original_cells) - 1} cells after remove, "
            f"got {len(modified_cells)}"
        )
