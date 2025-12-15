"""CSS style computation and cascading."""

from typing import Dict, Tuple, List, Any, Optional
import importlib.resources
from .parser import CSSParser
from ..dom import Element
from ..utils import INHERITED_PROPERTIES


# Load default stylesheet
# Always load directly from file to avoid caching issues
import os

css_path = os.path.join(
    os.path.dirname(__file__), "..", "assets", "default.css"
)
with open(css_path, "r") as f:
    DEFAULT_STYLE_SHEET = CSSParser(f.read()).parse()


def cascade_priority(rule: Tuple) -> int:
    """
    Calculate the priority for CSS rule cascading.

    Args:
        rule: Tuple of (media, selector, body)

    Returns:
        Priority value for sorting
    """
    media, selector, body = rule
    return selector.priority


def style(node: Any, rules: List[Tuple], frame: Any):
    """
    Compute and apply CSS styles to a DOM node and its descendants.

    Args:
        node: DOM node to style
        rules: List of CSS rules sorted by priority
        frame: Frame object for media query evaluation
    """
    old_style = node.style if hasattr(node, "style") else None

    node.style = {}

    # Mark visited links
    if (
        isinstance(node, Element)
        and node.tag == "a"
        and "href" in node.attributes
    ):
        href = node.attributes["href"]
        # Fragment-only links are never visited (they navigate within same page)
        if href.startswith("#"):
            node.visited = False
        else:
            # Resolve relative URLs
            url = frame.url.resolve(href)
            url_str = str(url).split("#")[0]  # Remove fragment
            node.visited = url_str in frame.tab.browser.visited_links

    # Inherit properties from parent
    for property, default_value in INHERITED_PROPERTIES.items():
        if node.parent:
            node.style[property] = node.parent.style[property]
        else:
            node.style[property] = default_value

    # Apply matching rules
    for media, selector, body in rules:
        # Check media query
        if media:
            if (media == "dark") != frame.tab.dark_mode:
                continue

        if not selector.matches(node):
            continue

        for property, value in body.items():
            node.style[property] = value

    # Apply inline styles
    if isinstance(node, Element) and "style" in node.attributes:
        pairs = CSSParser(node.attributes["style"]).body()
        for property, value in pairs.items():
            node.style[property] = value

    # Handle percentage font-sizes
    if node.style["font-size"].endswith("%"):
        if node.parent:
            parent_font_size = node.parent.style["font-size"]
        else:
            parent_font_size = INHERITED_PROPERTIES["font-size"]
        node_pct = float(node.style["font-size"][:-1]) / 100
        parent_px = float(parent_font_size[:-2])
        node.style["font-size"] = str(node_pct * parent_px) + "px"

    # Handle animations if style changed
    if old_style:
        from ..graphics.animations import diff_styles, NumericAnimation

        transitions = diff_styles(old_style, node.style)
        for property, (
            old_value,
            new_value,
            num_frames,
        ) in transitions.items():
            if property == "opacity":
                frame.set_needs_render()
                animation = NumericAnimation(old_value, new_value, num_frames)
                node.animations[property] = animation
                node.style[property] = animation.animate()

    # Recursively style children
    for child in node.children:
        style(child, rules, frame)


def parse_outline(outline_str: Optional[str]) -> Optional[Tuple[int, str]]:
    """
    Parse CSS outline property.

    Args:
        outline_str: CSS outline value (e.g., "1px solid black")

    Returns:
        Tuple of (thickness, color) or None
    """
    if not outline_str:
        return None
    values = outline_str.split(" ")
    if len(values) != 3:
        return None
    if values[1] != "solid":
        return None
    return int(values[0][:-2]), values[2]


def parse_transform(transform_str: str) -> Optional[Tuple[float, float]]:
    """
    Parse CSS transform property.

    Args:
        transform_str: CSS transform value (e.g., "translate(10px, 20px)")

    Returns:
        Tuple of (x, y) translation or None
    """
    if transform_str.find("translate(") < 0:
        return None
    left_paren = transform_str.find("(")
    right_paren = transform_str.find(")")
    (x_px, y_px) = transform_str[left_paren + 1 : right_paren].split(",")
    return (float(x_px[:-2]), float(y_px[:-2]))


def parse_transition(value: str) -> Optional[Tuple[str, int]]:
    """
    Parse CSS transition property.

    Args:
        value: CSS transition value (e.g., "opacity 1s")

    Returns:
        Tuple of (property, num_frames) or None
    """
    properties = value.split(",")
    if len(properties) < 1:
        return None

    property_and_duration = properties[0].split(" ")
    if len(property_and_duration) != 2:
        return None

    property = property_and_duration[0]
    duration = property_and_duration[1]

    from ..utils import REFRESH_RATE_SEC

    if duration.endswith("s"):
        duration = float(duration[:-1])
    else:
        duration = 0

    frames = int(duration / REFRESH_RATE_SEC)
    return property, frames


# NOTE: is_focusable and get_tabindex are now in accessibility/tree.py
# Import from there via css/__init__.py for backwards compatibility


def parse_outline(outline_str):
    """Parse CSS outline property."""
    if not outline_str:
        return None
    values = outline_str.split(" ")
    if len(values) != 3:
        return None
    if values[1] != "solid":
        return None
    return int(values[0][:-2]), values[2]


def paint_outline(node, cmds, rect, zoom):
    """Paint outline for a node if it has one."""
    from ..graphics.commands import DrawOutline

    outline = parse_outline(node.style.get("outline"))
    if not outline:
        return
    thickness, color = outline

    # Import dpx locally to avoid circular dependency
    def dpx(css_px, zoom):
        return css_px * zoom

    cmds.append(DrawOutline(rect, color, dpx(thickness, zoom)))
