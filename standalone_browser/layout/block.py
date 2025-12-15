"""
Block layout for block-level elements.
"""

import skia
from .helpers import dpx, font
from .inline import LineLayout, TextLayout
from .embedded import InputLayout, ImageLayout, IframeLayout
from ..dom.nodes import Text
from ..utils.config import BLOCK_ELEMENTS, INPUT_WIDTH_PX
from ..graphics.commands import DrawRRect


class BlockLayout:
    """Layout object for block-level elements."""

    def __init__(self, node, parent, previous, frame):
        self.node = node
        node.layout_object = self
        self.parent = parent
        self.previous = previous
        self.children = []
        self.x = None
        self.y = None
        self.width = None
        self.height = None
        self.frame = frame
        self.force_inline = False  # Flag to force inline layout for inline elements in block context

    def layout(self):
        """Compute the layout for this block."""
        self.zoom = self.parent.zoom

        # Get padding values from style
        padding_left = self.get_padding("padding-left")
        padding_right = self.get_padding("padding-right")
        padding_top = self.get_padding("padding-top")
        padding_bottom = self.get_padding("padding-bottom")

        # Handle shorthand padding property
        padding = self.get_padding("padding")
        if padding > 0:
            if padding_left == 0:
                padding_left = padding
            if padding_right == 0:
                padding_right = padding
            if padding_top == 0:
                padding_top = padding
            if padding_bottom == 0:
                padding_bottom = padding

        self.width = self.parent.width - padding_left - padding_right
        self.x = self.parent.x + padding_left

        if self.previous:
            self.y = self.previous.y + self.previous.height + padding_top
        else:
            self.y = self.parent.y + padding_top

        mode = self.layout_mode()
        if mode == "block":
            previous = None
            # Collect inline elements to be laid out together on the same line
            inline_buffer = []

            def flush_inline_buffer():
                nonlocal previous
                if not inline_buffer:
                    return
                # Create an anonymous inline container for consecutive inline elements
                # We'll create a single BlockLayout that processes all inline elements
                from ..dom.nodes import Element

                anon_element = Element("anonymous-inline", {}, self.node)
                anon_element.style = (
                    self.node.style.copy()
                    if hasattr(self.node, "style")
                    else {}
                )
                anon_element.is_focused = False
                anon_element.children = inline_buffer.copy()
                # Set parent references for the inline children
                for child in anon_element.children:
                    child.parent = anon_element

                next = BlockLayout(anon_element, self, previous, self.frame)
                next.force_inline = True  # Force inline layout
                self.children.append(next)
                previous = next
                inline_buffer.clear()

            for child in self.node.children:
                # Skip non-visual elements
                if hasattr(child, "tag") and child.tag in [
                    "style",
                    "script",
                    "head",
                    "link",
                    "meta",
                    "title",
                ]:
                    continue

                # Check if this is an inline element in block context
                if hasattr(child, "tag") and child.tag in [
                    "button",
                    "input",
                    "img",
                    "a",
                    "span",
                    "br",
                ]:
                    inline_buffer.append(child)
                elif isinstance(child, Text):
                    inline_buffer.append(child)
                else:
                    # Flush any pending inline elements before block element
                    flush_inline_buffer()
                    next = BlockLayout(child, self, previous, self.frame)
                    self.children.append(next)
                    previous = next

            # Flush remaining inline elements
            flush_inline_buffer()
        else:
            self.new_line()
            self.recurse(self.node)

        for child in self.children:
            child.layout()

        self.height = (
            sum([child.height for child in self.children]) + padding_bottom
        )

    def parse_px_value(self, value):
        """Parse a single px value like '10px' to float."""
        if isinstance(value, str):
            value = value.strip()
            if value.endswith("px"):
                try:
                    return float(value[:-2])
                except ValueError:
                    return 0
        return 0

    def get_padding(self, prop):
        """Get padding value in pixels from style.

        Handles shorthand padding values:
        - padding: 10px (all sides)
        - padding: 10px 20px (top/bottom, left/right)
        - padding: 10px 20px 30px (top, left/right, bottom)
        - padding: 10px 20px 30px 40px (top, right, bottom, left)
        """
        if not hasattr(self.node, "style"):
            return 0

        # First check for specific property (padding-left, padding-top, etc.)
        value = self.node.style.get(prop, "")
        if value and isinstance(value, str):
            # Handle simple single value
            value = value.strip()
            if value.endswith("px") and " " not in value:
                return dpx(self.parse_px_value(value), self.zoom)

        # If prop is "padding", we need to parse shorthand
        if prop == "padding":
            shorthand = self.node.style.get("padding", "")
            if shorthand and isinstance(shorthand, str):
                parts = shorthand.split()
                if len(parts) == 1:
                    # All sides same
                    return dpx(self.parse_px_value(parts[0]), self.zoom)
            # For shorthand, return 0 and let specific props handle it
            return 0

        # Handle shorthand padding for specific sides
        shorthand = self.node.style.get("padding", "")
        if shorthand and isinstance(shorthand, str):
            parts = shorthand.split()
            if len(parts) == 1:
                # All sides same
                return dpx(self.parse_px_value(parts[0]), self.zoom)
            elif len(parts) == 2:
                # top/bottom, left/right
                if prop in ["padding-top", "padding-bottom"]:
                    return dpx(self.parse_px_value(parts[0]), self.zoom)
                elif prop in ["padding-left", "padding-right"]:
                    return dpx(self.parse_px_value(parts[1]), self.zoom)
            elif len(parts) == 3:
                # top, left/right, bottom
                if prop == "padding-top":
                    return dpx(self.parse_px_value(parts[0]), self.zoom)
                elif prop in ["padding-left", "padding-right"]:
                    return dpx(self.parse_px_value(parts[1]), self.zoom)
                elif prop == "padding-bottom":
                    return dpx(self.parse_px_value(parts[2]), self.zoom)
            elif len(parts) == 4:
                # top, right, bottom, left
                if prop == "padding-top":
                    return dpx(self.parse_px_value(parts[0]), self.zoom)
                elif prop == "padding-right":
                    return dpx(self.parse_px_value(parts[1]), self.zoom)
                elif prop == "padding-bottom":
                    return dpx(self.parse_px_value(parts[2]), self.zoom)
                elif prop == "padding-left":
                    return dpx(self.parse_px_value(parts[3]), self.zoom)

        return 0

    def layout_mode(self):
        """Determine if this block should use inline or block layout."""
        # Force inline layout if flag is set
        if self.force_inline:
            return "inline"
        if isinstance(self.node, Text):
            return "inline"
        elif self.node.children:
            for child in self.node.children:
                if isinstance(child, Text):
                    continue
                if child.tag in BLOCK_ELEMENTS:
                    return "block"
            return "inline"
        elif self.node.tag in ["input", "img", "iframe", "button"]:
            return "inline"
        else:
            return "block"

    def recurse(self, node):
        """Recursively process inline content."""
        if isinstance(node, Text):
            for word in node.text.split():
                self.word(node, word)
        else:
            # Skip non-visual elements
            if node.tag in [
                "style",
                "script",
                "head",
                "link",
                "meta",
                "title",
            ]:
                return
            if node.tag == "br":
                self.new_line()
            elif node.tag == "input" or node.tag == "button":
                self.input(node)
            elif node.tag == "img":
                self.image(node)
            elif node.tag == "iframe" and "src" in node.attributes:
                self.iframe(node)
            else:
                for child in node.children:
                    self.recurse(child)

    def new_line(self):
        """Create a new line."""
        self.cursor_x = self.x
        last_line = self.children[-1] if self.children else None
        new_line = LineLayout(self.node, self, last_line)
        self.children.append(new_line)

    def add_inline_child(self, node, w, child_class, frame, word=None):
        """Add an inline child (word, input, image, iframe)."""
        if self.cursor_x + w > self.x + self.width:
            self.new_line()
        line = self.children[-1]
        previous_word = line.children[-1] if line.children else None
        if word:
            child = child_class(node, word, line, previous_word)
        else:
            child = child_class(node, line, previous_word, frame)
        line.children.append(child)
        self.cursor_x += w + font(node.style, self.zoom).measureText(" ")

    def word(self, node, word):
        """Add a word to the current line."""
        node_font = font(node.style, self.zoom)
        w = node_font.measureText(word)
        self.add_inline_child(node, w, TextLayout, self.frame, word)

    def input(self, node):
        """Add an input or button element to the current line."""
        if node.tag == "button":
            # Button width based on text content
            node_font = font(node.style, self.zoom)
            # Get button text
            if len(node.children) == 1 and isinstance(node.children[0], Text):
                text = node.children[0].text
            else:
                text = ""
            # Add padding for button
            padding = dpx(16, self.zoom)  # 8px padding on each side
            w = node_font.measureText(text) + padding
        else:
            # Input field - use fixed width
            w = dpx(INPUT_WIDTH_PX, self.zoom)
        self.add_inline_child(node, w, InputLayout, self.frame)

    def image(self, node):
        """Add an image to the current line."""
        if "width" in node.attributes:
            w = dpx(int(node.attributes["width"]), self.zoom)
        else:
            w = dpx(node.image.width(), self.zoom)
        self.add_inline_child(node, w, ImageLayout, self.frame)

    def iframe(self, node):
        """Add an iframe to the current line."""
        if "width" in node.attributes:
            w = dpx(int(node.attributes["width"]), self.zoom)
        else:
            w = 300 + dpx(2, self.zoom)  # IFRAME_WIDTH_PX
        self.add_inline_child(node, w, IframeLayout, self.frame)

    def should_paint(self):
        """Check if this block should be painted."""
        return isinstance(self.node, Text) or (
            self.node.tag not in ["input", "button", "img", "iframe"]
        )

    def self_rect(self):
        """Get the rectangle for this block."""
        return skia.Rect.MakeLTRB(
            self.x, self.y, self.x + self.width, self.y + self.height
        )

    def paint(self):
        """Generate paint commands for this block."""
        cmds = []
        bgcolor = self.node.style.get("background-color", "transparent")
        if bgcolor != "transparent":
            radius = dpx(
                float(self.node.style.get("border-radius", "0px")[:-2]),
                self.zoom,
            )
            cmds.append(DrawRRect(self.self_rect(), radius, bgcolor))
        return cmds

    def paint_effects(self, cmds):
        """Apply visual effects to this block."""
        from ..graphics.rendering import paint_visual_effects
        from ..css.style import paint_outline

        cmds = paint_visual_effects(self.node, cmds, self.self_rect())
        paint_outline(self.node, cmds, self.self_rect(), self.zoom)
        return cmds

    def __repr__(self):
        return "BlockLayout(x={}, y={}, width={}, height={}, node={})".format(
            self.x, self.y, self.width, self.height, self.node
        )
