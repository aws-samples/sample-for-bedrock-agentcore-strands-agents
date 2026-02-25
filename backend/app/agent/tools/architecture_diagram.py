"""
Architecture Diagram Tool for Zmead AI Agent.
Generates draw.io compatible XML architecture diagrams with AWS icons.
"""

import json
import logging
import os
import uuid
import defusedxml.ElementTree as ET
from xml.etree.ElementTree import Element, SubElement
from typing import Dict, List, Optional

from strands import tool

from app.core.config import get_settings
from app.core.s3 import S3Storage

logger = logging.getLogger(__name__)
settings = get_settings()

# Default style for unknown service types
DEFAULT_COMPONENT_STYLE = (
    "outlineConnect=0;fontColor=#232F3E;gradientColor=none;fillColor=#232F3E;"
    "strokeColor=none;dashed=0;verticalLabelPosition=bottom;verticalAlign=top;"
    "align=center;html=1;fontSize=12;fontStyle=0;aspect=fixed;pointerEvents=1;"
    "shape=mxgraph.aws4.resourceIcon;resIcon=mxgraph.aws4.cloud;"
)

# Path to template data files
_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    "data",
    "drawio_templates",
)


class ArchitectureDiagramTool:
    """
    AWS Architecture Diagram generation tool - pure XML generation.

    Generates draw.io compatible mxGraphModel XML from structured
    component and connection descriptions, uploads to S3.
    """

    def __init__(self, user_id: str, conversation_id: str):
        """
        Initialize the Architecture Diagram tool.

        Args:
            user_id: User identifier for S3 storage path.
            conversation_id: Conversation identifier for S3 storage path.
        """
        self.user_id = user_id
        self.conversation_id = conversation_id
        self.s3 = S3Storage()
        self._templates: Dict = {}
        self._service_map: Dict[str, dict] = {}
        self._categories: Dict[str, dict] = {}
        self._styles: Dict = {}
        self._load_templates()
        logger.info("ArchitectureDiagramTool initialized")

    # ------------------------------------------------------------------
    # Template loading
    # ------------------------------------------------------------------

    def _load_templates(self) -> None:
        """Load built-in draw.io templates, AWS icon mappings, and styles.

        Reads JSON data from ``backend/app/agent/data/drawio_templates/``.
        Populates ``self._service_map`` (type → service info),
        ``self._categories``, and ``self._styles``.
        """
        try:
            # Load AWS icons mapping
            icons_path = os.path.join(_DATA_DIR, "aws_icons.json")
            with open(icons_path, "r", encoding="utf-8") as f:
                icons_data = json.load(f)

            # Build fast lookup: service type (case-insensitive) → service dict
            for svc in icons_data.get("services", []):
                self._service_map[svc["type"].lower()] = svc

            self._categories = icons_data.get("categories", {})

            # Load connection / layout styles
            styles_path = os.path.join(_DATA_DIR, "styles.json")
            with open(styles_path, "r", encoding="utf-8") as f:
                self._styles = json.load(f)

            # Load base XML template
            base_path = os.path.join(_DATA_DIR, "base_template.xml")
            with open(base_path, "r", encoding="utf-8") as f:
                self._templates["base"] = f.read()

            logger.info(
                "Loaded %d AWS service icons, %d categories",
                len(self._service_map),
                len(self._categories),
            )
        except Exception as exc:
            logger.error("Failed to load diagram templates: %s", exc, exc_info=True)

    # ------------------------------------------------------------------
    # Style helpers
    # ------------------------------------------------------------------

    def _get_service_style(self, service_type: str) -> str:
        """Return the draw.io style string for *service_type*.

        Falls back to the special-icons table, then to a generic cloud icon.
        """
        key = service_type.lower()
        svc = self._service_map.get(key)
        if svc:
            return svc["style"]

        # Check special icons (Internet, User, AWSCloud, …)
        special = self._styles.get("special_icons", {})
        if service_type in special:
            return special[service_type]["style"]

        return DEFAULT_COMPONENT_STYLE

    def _get_service_label(self, service_type: str, custom_label: str = None) -> str:
        """Return a display label for the component."""
        if custom_label:
            return custom_label
        key = service_type.lower()
        svc = self._service_map.get(key)
        if svc:
            return svc["label"]
        special = self._styles.get("special_icons", {})
        if service_type in special:
            return special[service_type]["label"]
        return service_type

    def _get_connection_style(self, style_name: str = "default") -> str:
        """Return a connection style string."""
        conn_styles = self._styles.get("connection_styles", {})
        return conn_styles.get(style_name, conn_styles.get("default", ""))

    def _get_group_style(self, group_type: str) -> str:
        """Return a group/container style string."""
        group_styles = self._styles.get("group_styles", {})
        style = group_styles.get(group_type.lower())
        if style:
            return style
        # Try category-level group style
        for cat_name, cat_info in self._categories.items():
            if cat_name.lower() == group_type.lower():
                return cat_info.get("group_style", group_styles.get("generic", ""))
        return group_styles.get("generic", "")

    # ------------------------------------------------------------------
    # Layout algorithms
    # ------------------------------------------------------------------

    def _compute_layout(
        self,
        components: List[dict],
        layout: str = "horizontal",
    ) -> Dict[str, dict]:
        """Compute (x, y, w, h) positions for each component.

        Supports three layout modes:
        * ``horizontal`` – left-to-right row(s)
        * ``vertical``   – top-to-bottom column(s)
        * ``grouped``    – components grouped by their ``group`` field

        Returns a mapping ``{component_id: {x, y, w, h}}``.
        """
        layout_cfg = self._styles.get("layout", {})
        cw = layout_cfg.get("component_width", 60)
        ch = layout_cfg.get("component_height", 60)
        h_gap = layout_cfg.get("horizontal_gap", 120)
        v_gap = layout_cfg.get("vertical_gap", 100)
        group_pad = layout_cfg.get("group_padding", 40)
        title_h = layout_cfg.get("title_height", 30)

        positions: Dict[str, dict] = {}

        if layout == "grouped":
            positions = self._layout_grouped(
                components, cw, ch, h_gap, v_gap, group_pad, title_h,
            )
        elif layout == "vertical":
            start_x = 200
            start_y = 80 + title_h
            for idx, comp in enumerate(components):
                cid = comp.get("id", f"c{idx}")
                positions[cid] = {
                    "x": start_x,
                    "y": start_y + idx * (ch + v_gap),
                    "w": cw,
                    "h": ch,
                }
        else:
            # horizontal (default)
            start_x = 80
            start_y = 80 + title_h
            max_per_row = 8
            for idx, comp in enumerate(components):
                cid = comp.get("id", f"c{idx}")
                row = idx // max_per_row
                col = idx % max_per_row
                positions[cid] = {
                    "x": start_x + col * (cw + h_gap),
                    "y": start_y + row * (ch + v_gap),
                    "w": cw,
                    "h": ch,
                }

        return positions

    def _layout_grouped(
        self,
        components: List[dict],
        cw: int,
        ch: int,
        h_gap: int,
        v_gap: int,
        group_pad: int,
        title_h: int,
    ) -> Dict[str, dict]:
        """Lay out components grouped by their ``group`` field."""
        from collections import OrderedDict

        groups: OrderedDict[str, List[dict]] = OrderedDict()
        for comp in components:
            g = comp.get("group", "__default__")
            groups.setdefault(g, []).append(comp)

        positions: Dict[str, dict] = {}
        group_x_offset = 80
        start_y = 80 + title_h

        for _group_name, members in groups.items():
            for idx, comp in enumerate(members):
                cid = comp.get("id", f"c{idx}")
                positions[cid] = {
                    "x": group_x_offset + group_pad,
                    "y": start_y + group_pad + idx * (ch + v_gap),
                    "w": cw,
                    "h": ch,
                }
            # Advance x for next group
            group_x_offset += cw + h_gap + 2 * group_pad

        return positions

    # ------------------------------------------------------------------
    # XML generation helpers
    # ------------------------------------------------------------------

    def _build_xml(
        self,
        components: List[dict],
        connections: Optional[List[dict]],
        layout: str,
        title: Optional[str],
    ) -> str:
        """Build a complete draw.io mxGraphModel XML string."""
        positions = self._compute_layout(components, layout)

        # Cell ID counter – 0 and 1 are reserved by draw.io
        next_id = 2

        # Collect group containers that need to be created
        group_cells: Dict[str, int] = {}  # group_name → cell_id
        if layout == "grouped":
            groups_seen: Dict[str, List[dict]] = {}
            for comp in components:
                g = comp.get("group")
                if g:
                    groups_seen.setdefault(g, []).append(comp)

            for g_name, members in groups_seen.items():
                group_cells[g_name] = next_id
                next_id += 1

        # Map component id → cell id
        comp_cell_map: Dict[str, int] = {}
        for comp in components:
            comp_cell_map[comp.get("id", "")] = next_id
            next_id += 1

        # Build XML tree
        root_el = Element("mxGraphModel")
        root_el.set("dx", "1422")
        root_el.set("dy", "762")
        root_el.set("grid", "1")
        root_el.set("gridSize", "10")
        root_el.set("guides", "1")
        root_el.set("tooltips", "1")
        root_el.set("connect", "1")
        root_el.set("arrows", "1")
        root_el.set("fold", "1")
        root_el.set("page", "1")
        root_el.set("pageScale", "1")
        root_el.set("pageWidth", "1169")
        root_el.set("pageHeight", "827")
        root_el.set("math", "0")
        root_el.set("shadow", "0")

        root_cell = SubElement(root_el, "root")

        # Required root cells
        cell0 = SubElement(root_cell, "mxCell")
        cell0.set("id", "0")
        cell1 = SubElement(root_cell, "mxCell")
        cell1.set("id", "1")
        cell1.set("parent", "0")

        # Optional title
        if title:
            title_cell = SubElement(root_cell, "mxCell")
            title_cell.set("id", str(next_id))
            next_id += 1
            title_cell.set("value", title)
            title_cell.set(
                "style",
                "text;html=1;align=center;verticalAlign=middle;resizable=0;"
                "points=[];autosize=1;strokeColor=none;fillColor=none;"
                "fontSize=18;fontStyle=1;fontColor=#232F3E;",
            )
            title_cell.set("vertex", "1")
            title_cell.set("parent", "1")
            geo = SubElement(title_cell, "mxGeometry")
            geo.set("x", "80")
            geo.set("y", "20")
            geo.set("width", "400")
            geo.set("height", "40")
            geo.set("as", "geometry")

        # Group containers
        for g_name, g_cell_id in group_cells.items():
            self._add_group_cell(
                root_cell, g_cell_id, g_name, components, positions,
            )

        # Component cells
        for comp in components:
            cid = comp.get("id", "")
            cell_id = comp_cell_map[cid]
            pos = positions.get(cid, {"x": 100, "y": 100, "w": 60, "h": 60})
            stype = comp.get("type", "")
            label = self._get_service_label(stype, comp.get("label"))
            style = self._get_service_style(stype)

            parent_id = "1"
            group = comp.get("group")
            if group and group in group_cells:
                parent_id = str(group_cells[group])

            cell = SubElement(root_cell, "mxCell")
            cell.set("id", str(cell_id))
            cell.set("value", label)
            cell.set("style", style)
            cell.set("vertex", "1")
            cell.set("parent", parent_id)
            geo = SubElement(cell, "mxGeometry")
            geo.set("x", str(pos["x"]))
            geo.set("y", str(pos["y"]))
            geo.set("width", str(pos["w"]))
            geo.set("height", str(pos["h"]))
            geo.set("as", "geometry")

        # Connection cells
        if connections:
            for conn in connections:
                src = conn.get("source", "")
                tgt = conn.get("target", "")
                src_cell = comp_cell_map.get(src)
                tgt_cell = comp_cell_map.get(tgt)
                if src_cell is None or tgt_cell is None:
                    logger.warning(
                        "Skipping connection %s→%s: component not found", src, tgt,
                    )
                    continue

                conn_style_name = conn.get("style", "default")
                conn_style = self._get_connection_style(conn_style_name)

                edge = SubElement(root_cell, "mxCell")
                edge.set("id", str(next_id))
                next_id += 1
                edge.set("value", conn.get("label", ""))
                edge.set("style", conn_style)
                edge.set("edge", "1")
                edge.set("source", str(src_cell))
                edge.set("target", str(tgt_cell))
                edge.set("parent", "1")
                geo = SubElement(edge, "mxGeometry")
                geo.set("relative", "1")
                geo.set("as", "geometry")

        xml_str = ET.tostring(root_el, encoding="unicode", xml_declaration=False)
        return xml_str

    def _add_group_cell(
        self,
        root_cell: Element,
        cell_id: int,
        group_name: str,
        components: List[dict],
        positions: Dict[str, dict],
    ) -> None:
        """Add a group/container cell that wraps its member components."""
        layout_cfg = self._styles.get("layout", {})
        group_pad = layout_cfg.get("group_padding", 40)

        # Compute bounding box of members
        min_x = float("inf")
        min_y = float("inf")
        max_x = float("-inf")
        max_y = float("-inf")
        for comp in components:
            if comp.get("group") != group_name:
                continue
            cid = comp.get("id", "")
            pos = positions.get(cid)
            if not pos:
                continue
            min_x = min(min_x, pos["x"])
            min_y = min(min_y, pos["y"])
            max_x = max(max_x, pos["x"] + pos["w"])
            max_y = max(max_y, pos["y"] + pos["h"])

        if min_x == float("inf"):
            return

        gx = min_x - group_pad
        gy = min_y - group_pad - 20  # extra space for label
        gw = (max_x - min_x) + 2 * group_pad
        gh = (max_y - min_y) + 2 * group_pad + 20

        style = self._get_group_style(group_name)

        cell = SubElement(root_cell, "mxCell")
        cell.set("id", str(cell_id))
        cell.set("value", group_name)
        cell.set("style", style)
        cell.set("vertex", "1")
        cell.set("connectable", "0")
        cell.set("parent", "1")
        geo = SubElement(cell, "mxGeometry")
        geo.set("x", str(int(gx)))
        geo.set("y", str(int(gy)))
        geo.set("width", str(int(gw)))
        geo.set("height", str(int(gh)))
        geo.set("as", "geometry")

    # ------------------------------------------------------------------
    # S3 upload helper
    # ------------------------------------------------------------------

    def _upload_xml_to_s3(
        self, xml_content: str, diagram_name: Optional[str] = None,
    ) -> str:
        """Upload XML content to S3 and return the public URL.

        Path: ``{user_id}/{conversation_id}/diagrams/{name}.drawio``

        Args:
            xml_content: The draw.io XML string.
            diagram_name: Business-meaningful name for the file
                (e.g. "ecommerce-3tier-architecture"). Sanitised to
                filesystem-safe characters. Falls back to a UUID slug
                when not provided.
        """
        import re

        file_id = str(uuid.uuid4())[:8]
        if diagram_name:
            # Sanitise: lowercase, replace non-alnum with hyphens, trim
            safe = re.sub(r"[^a-z0-9]+", "-", diagram_name.lower()).strip("-")
            safe = safe[:80]  # cap length
            filename = f"{safe}_{file_id}.drawio"
        else:
            filename = f"diagram_{file_id}.drawio"
        s3_key = (
            f"{self.user_id}/{self.conversation_id}/diagrams/{filename}"
        )
        bucket = settings.s3_bucket_name

        self.s3.client.put_object(
            Bucket=bucket,
            Key=s3_key,
            Body=xml_content.encode("utf-8"),
            ContentType="application/xml",
        )

        url = (
            f"https://{bucket}.s3.{settings.s3_region}.amazonaws.com/{s3_key}"
        )
        logger.info("Uploaded diagram XML to %s", url)
        return url

    # ------------------------------------------------------------------
    # Tool methods
    # ------------------------------------------------------------------

    @tool(name="generate_diagram")
    def generate_diagram(
        self,
        components: list[dict],
        connections: list[dict] = None,
        layout: str = "horizontal",
        title: str = None,
        diagram_name: str = None,
    ) -> str:
        """Generate an AWS architecture diagram as draw.io XML.

        This tool creates a draw.io compatible XML file from a structured
        list of AWS components and their connections, then uploads it to S3.
        If you need SVG/PNG rendering, use the execute_code tool separately.

        Args:
            components: Architecture component list. Each component dict has:
                - id: Unique identifier (e.g. "vpc-1")
                - type: AWS service type (e.g. "EC2", "S3", "Lambda", "VPC").
                        Use list_aws_icons to see available types.
                - label: Display name (optional, defaults to AWS service name)
                - group: Optional grouping key (e.g. "VPC", "Subnet")
            connections: Connection list (optional). Each connection dict has:
                - source: Source component id
                - target: Target component id
                - label: Connection label (optional, e.g. "HTTPS", "port 3306")
                - style: Connection style (optional: "default", "dashed",
                         "bold", "data_flow", "network", "security",
                         "bidirectional")
            layout: Layout algorithm ("horizontal", "vertical", or "grouped").
                    Default is "horizontal".
            title: Optional diagram title displayed at the top.
            diagram_name: A short, descriptive name for the diagram file
                based on the user's business scenario (e.g.
                "ecommerce-3tier-architecture", "video-streaming-pipeline",
                "saas-multi-tenant-infra"). The agent MUST generate this
                from the conversation context. Do NOT use generic names
                like "diagram" or "architecture".

        Returns:
            JSON string with xml (draw.io XML content), s3_url (download link),
            and component_count.
        """
        try:
            if not components:
                return json.dumps({
                    "error": "components list is required and cannot be empty",
                })

            # Validate component structure
            for idx, comp in enumerate(components):
                if "id" not in comp:
                    comp["id"] = f"c{idx}"
                if "type" not in comp:
                    comp["type"] = "Generic"

            if layout not in ("horizontal", "vertical", "grouped"):
                layout = "horizontal"

            xml_content = self._build_xml(components, connections, layout, title)
            s3_url = self._upload_xml_to_s3(xml_content, diagram_name=diagram_name)

            result = {
                "xml": xml_content,
                "s3_url": s3_url,
                "component_count": len(components),
            }
            logger.info(
                "Generated diagram with %d components, layout=%s",
                len(components),
                layout,
            )
            return json.dumps(result)

        except Exception as exc:
            logger.error("generate_diagram error: %s", exc, exc_info=True)
            return json.dumps({"error": f"Failed to generate diagram: {str(exc)}"})

    @tool(name="modify_diagram")
    def modify_diagram(
        self,
        existing_xml: str,
        modifications: list[dict],
        diagram_name: str = None,
    ) -> str:
        """Incrementally modify an existing draw.io architecture diagram XML.

        Parses the existing XML, applies each modification in order, and
        preserves all elements not targeted by the modifications.

        Args:
            existing_xml: The existing draw.io mxGraphModel XML string.
            modifications: List of modification operations. Each dict has:
                - action: "add" | "remove" | "update" | "move"
                - component: Component dict (required for "add"; same schema
                             as generate_diagram components)
                - component_id: Target component id (for "remove", "update",
                                "move")
                - connection: Connection dict (for "add" with a connection)
                - properties: Dict of properties to update (for "update",
                              e.g. {"label": "New Name", "type": "Lambda"})
                - position: Dict with x, y (for "move")
            diagram_name: A short, descriptive name for the updated diagram
                file based on the user's business scenario. The agent MUST
                generate this from the conversation context.

        Returns:
            JSON string with xml (modified XML), s3_url, and changes_applied
            (list of change descriptions).
        """
        try:
            if not existing_xml or not existing_xml.strip():
                return json.dumps({"error": "existing_xml is required"})
            if not modifications:
                return json.dumps({"error": "modifications list is required"})

            # Parse existing XML
            root = ET.fromstring(existing_xml)
            root_cell = root.find(".//root")
            if root_cell is None:
                return json.dumps({
                    "error": "Invalid draw.io XML: missing <root> element",
                })

            changes_applied: List[str] = []

            # Build lookup: value/id → mxCell element
            all_cells = list(root_cell.findall("mxCell"))

            # Find the highest existing cell id for new cells
            max_id = 1
            for cell in all_cells:
                try:
                    cid = int(cell.get("id", "0"))
                    if cid > max_id:
                        max_id = cid
                except ValueError:
                    pass
            next_id = max_id + 1

            for mod in modifications:
                action = mod.get("action", "").lower()

                if action == "add":
                    next_id = self._mod_add(
                        root_cell, mod, next_id, changes_applied,
                    )

                elif action == "remove":
                    self._mod_remove(root_cell, mod, changes_applied)

                elif action == "update":
                    self._mod_update(root_cell, mod, changes_applied)

                elif action == "move":
                    self._mod_move(root_cell, mod, changes_applied)

                else:
                    changes_applied.append(f"Skipped unknown action: {action}")

            xml_content = ET.tostring(root, encoding="unicode", xml_declaration=False)
            s3_url = self._upload_xml_to_s3(xml_content, diagram_name=diagram_name)

            result = {
                "xml": xml_content,
                "s3_url": s3_url,
                "changes_applied": changes_applied,
            }
            logger.info("Modified diagram: %s", changes_applied)
            return json.dumps(result)

        except ET.ParseError as exc:
            logger.error("XML parse error: %s", exc)
            return json.dumps({"error": f"Invalid XML: {str(exc)}"})
        except Exception as exc:
            logger.error("modify_diagram error: %s", exc, exc_info=True)
            return json.dumps({"error": f"Failed to modify diagram: {str(exc)}"})

    # ------------------------------------------------------------------
    # Modification helpers
    # ------------------------------------------------------------------

    def _find_cell_by_component_id(
        self, root_cell: Element, component_id: str,
    ) -> Optional[Element]:
        """Find an mxCell whose ``value`` matches *component_id* or whose
        label contains it.  We also check a custom ``data-component-id``
        attribute that ``generate_diagram`` does not set, so the primary
        strategy is matching by ``value`` (the displayed label) or by
        iterating cells and comparing the id attribute pattern.

        Because draw.io cells use numeric ids, we store the logical
        component id in the cell ``value`` (label).  For a more robust
        lookup we scan all vertex cells.
        """
        # Strategy 1: exact value match
        for cell in root_cell.findall("mxCell"):
            if cell.get("value") == component_id:
                return cell

        # Strategy 2: check if value contains the component_id
        for cell in root_cell.findall("mxCell"):
            val = cell.get("value", "")
            if val and component_id in val and cell.get("vertex") == "1":
                return cell

        # Strategy 3: match by service label from our mapping
        key = component_id.lower()
        svc = self._service_map.get(key)
        if svc:
            label = svc["label"]
            for cell in root_cell.findall("mxCell"):
                if cell.get("value") == label:
                    return cell

        return None

    def _mod_add(
        self,
        root_cell: Element,
        mod: dict,
        next_id: int,
        changes: List[str],
    ) -> int:
        """Handle an ``add`` modification – add a component or connection."""
        comp = mod.get("component")
        conn = mod.get("connection")

        if comp:
            cid = comp.get("id", f"added_{next_id}")
            stype = comp.get("type", "Generic")
            label = self._get_service_label(stype, comp.get("label"))
            style = self._get_service_style(stype)

            cell = SubElement(root_cell, "mxCell")
            cell.set("id", str(next_id))
            next_id += 1
            cell.set("value", label)
            cell.set("style", style)
            cell.set("vertex", "1")
            cell.set("parent", "1")

            # Position: use provided or default offset
            x = comp.get("x", 400)
            y = comp.get("y", 300)
            geo = SubElement(cell, "mxGeometry")
            geo.set("x", str(x))
            geo.set("y", str(y))
            geo.set("width", "60")
            geo.set("height", "60")
            geo.set("as", "geometry")

            changes.append(f"Added component '{label}' (id={cid})")

        if conn:
            src_label = conn.get("source", "")
            tgt_label = conn.get("target", "")
            src_cell = self._find_cell_by_component_id(root_cell, src_label)
            tgt_cell = self._find_cell_by_component_id(root_cell, tgt_label)

            if src_cell is not None and tgt_cell is not None:
                conn_style = self._get_connection_style(
                    conn.get("style", "default"),
                )
                edge = SubElement(root_cell, "mxCell")
                edge.set("id", str(next_id))
                next_id += 1
                edge.set("value", conn.get("label", ""))
                edge.set("style", conn_style)
                edge.set("edge", "1")
                edge.set("source", src_cell.get("id", ""))
                edge.set("target", tgt_cell.get("id", ""))
                edge.set("parent", "1")
                geo = SubElement(edge, "mxGeometry")
                geo.set("relative", "1")
                geo.set("as", "geometry")
                changes.append(
                    f"Added connection '{src_label}' → '{tgt_label}'",
                )
            else:
                changes.append(
                    f"Could not add connection: source or target not found "
                    f"({src_label} → {tgt_label})",
                )

        return next_id

    def _mod_remove(
        self,
        root_cell: Element,
        mod: dict,
        changes: List[str],
    ) -> None:
        """Handle a ``remove`` modification."""
        comp_id = mod.get("component_id", "")
        cell = self._find_cell_by_component_id(root_cell, comp_id)
        if cell is not None:
            cell_id = cell.get("id")
            root_cell.remove(cell)
            # Also remove any edges connected to this cell
            edges_to_remove = []
            for edge in root_cell.findall("mxCell"):
                if edge.get("edge") == "1":
                    if (edge.get("source") == cell_id
                            or edge.get("target") == cell_id):
                        edges_to_remove.append(edge)
            for edge in edges_to_remove:
                root_cell.remove(edge)
            changes.append(
                f"Removed component '{comp_id}' and "
                f"{len(edges_to_remove)} connected edge(s)",
            )
        else:
            changes.append(f"Component '{comp_id}' not found for removal")

    def _mod_update(
        self,
        root_cell: Element,
        mod: dict,
        changes: List[str],
    ) -> None:
        """Handle an ``update`` modification – change properties."""
        comp_id = mod.get("component_id", "")
        props = mod.get("properties", {})
        cell = self._find_cell_by_component_id(root_cell, comp_id)
        if cell is None:
            changes.append(f"Component '{comp_id}' not found for update")
            return

        updated_fields = []
        if "label" in props:
            cell.set("value", props["label"])
            updated_fields.append("label")
        if "type" in props:
            new_style = self._get_service_style(props["type"])
            cell.set("style", new_style)
            # Also update label if not explicitly provided
            if "label" not in props:
                cell.set("value", self._get_service_label(props["type"]))
            updated_fields.append("type/style")
        if "style" in props:
            cell.set("style", props["style"])
            updated_fields.append("custom style")

        changes.append(
            f"Updated component '{comp_id}': {', '.join(updated_fields)}",
        )

    def _mod_move(
        self,
        root_cell: Element,
        mod: dict,
        changes: List[str],
    ) -> None:
        """Handle a ``move`` modification – reposition a component."""
        comp_id = mod.get("component_id", "")
        position = mod.get("position", {})
        cell = self._find_cell_by_component_id(root_cell, comp_id)
        if cell is None:
            changes.append(f"Component '{comp_id}' not found for move")
            return

        geo = cell.find("mxGeometry")
        if geo is None:
            geo = SubElement(cell, "mxGeometry")
            geo.set("as", "geometry")

        if "x" in position:
            geo.set("x", str(position["x"]))
        if "y" in position:
            geo.set("y", str(position["y"]))

        changes.append(
            f"Moved component '{comp_id}' to "
            f"({position.get('x', '?')}, {position.get('y', '?')})",
        )

    # ------------------------------------------------------------------
    # list_aws_icons tool
    # ------------------------------------------------------------------

    @tool(name="list_aws_icons")
    def list_aws_icons(self, category: str = None) -> str:
        """List available AWS architecture icon types for diagram generation.

        Use this tool to discover which AWS service types can be used in
        the ``components`` list of ``generate_diagram``.

        Args:
            category: Optional category filter (e.g. "Compute", "Storage",
                      "Database", "Network", "Security",
                      "Application Integration", "Analytics", "Management",
                      "Containers", "Machine Learning").
                      If omitted, returns all available icons.

        Returns:
            JSON string with a list of available icon types grouped by
            category, plus a list of special (non-AWS-service) icons.
        """
        try:
            result: Dict[str, list] = {}

            for svc_type, svc_info in self._service_map.items():
                cat = svc_info.get("category", "Other")
                if category and cat.lower() != category.lower():
                    continue
                result.setdefault(cat, []).append({
                    "type": svc_info["type"],
                    "label": svc_info["label"],
                })

            # Sort each category list by type
            for cat in result:
                result[cat].sort(key=lambda x: x["type"])

            # Include special icons
            special = self._styles.get("special_icons", {})
            special_list = [
                {"type": k, "label": v.get("label", k)}
                for k, v in special.items()
            ]

            output = {
                "categories": list(self._categories.keys()),
                "services": result,
                "special_icons": special_list,
                "total_count": sum(len(v) for v in result.values()),
            }
            return json.dumps(output)

        except Exception as exc:
            logger.error("list_aws_icons error: %s", exc, exc_info=True)
            return json.dumps({"error": f"Failed to list icons: {str(exc)}"})
