"""
Accessibility tree for screen readers and assistive technology.
"""

import skia
from ..dom.nodes import Text
from ..graphics.compositing import absolute_bounds_for_obj


def is_focusable(node):
    """Check if a node is focusable."""
    if isinstance(node, Text):
        return False
    if get_tabindex(node) < 0:
        return False
    return "tabindex" in node.attributes or node.tag in [
        "input",
        "button",
        "a",
    ]


def get_tabindex(node):
    """Get the tabindex of a node."""
    tabindex = int(node.attributes.get("tabindex", "9999999"))
    return 9999999 if tabindex == 0 else tabindex


def speak_text(text):
    """Speak text via screen reader (placeholder implementation)."""
    print("SPEAK:", text)


class AccessibilityNode:
    """A node in the accessibility tree."""

    def __init__(self, node, parent=None):
        self.node = node
        self.parent = parent
        self.children = []
        self.text = ""
        self.bounds = self.compute_bounds()

        if isinstance(node, Text):
            if is_focusable(node.parent):
                self.role = "focusable text"
            else:
                self.role = "StaticText"
        else:
            if "role" in node.attributes:
                self.role = node.attributes["role"]
            elif node.tag == "a":
                self.role = "link"
            elif node.tag == "input":
                self.role = "textbox"
            elif node.tag == "button":
                self.role = "button"
            elif node.tag == "html":
                self.role = "document"
            elif node.tag == "img":
                self.role = "image"
            elif node.tag == "iframe":
                self.role = "iframe"
            elif is_focusable(node):
                self.role = "focusable"
            else:
                self.role = "none"

    def compute_bounds(self):
        """Compute the bounding boxes for this node."""
        if self.node.layout_object:
            return [absolute_bounds_for_obj(self.node.layout_object)]
        if isinstance(self.node, Text):
            return []
        inline = self.node.parent
        bounds = []
        while not inline.layout_object:
            inline = inline.parent
        for line in inline.layout_object.children:
            line_bounds = skia.Rect.MakeEmpty()
            for child in line.children:
                if child.node.parent == self.node:
                    line_bounds.join(
                        skia.Rect.MakeXYWH(
                            child.x, child.y, child.width, child.height
                        )
                    )
            bounds.append(line_bounds)
        return bounds

    def build(self):
        """Build the accessibility tree rooted at this node."""
        for child_node in self.node.children:
            self.build_internal(child_node)

        if self.role == "StaticText":
            self.text = repr(self.node.text)
        elif self.role == "focusable text":
            self.text = "Focusable text: " + self.node.text
        elif self.role == "focusable":
            self.text = "Focusable element"
        elif self.role == "textbox":
            if "value" in self.node.attributes:
                value = self.node.attributes["value"]
            elif (
                self.node.tag != "input"
                and self.node.children
                and isinstance(self.node.children[0], Text)
            ):
                value = self.node.children[0].text
            else:
                value = ""
            self.text = "Input box: " + value
        elif self.role == "button":
            self.text = "Button"
        elif self.role == "link":
            self.text = "Link"
        elif self.role == "alert":
            self.text = "Alert"
        elif self.role == "document":
            self.text = "Document"
        elif self.role == "image":
            if "alt" in self.node.attributes:
                self.text = "Image: " + self.node.attributes["alt"]
            else:
                self.text = "Image"
        elif self.role == "iframe":
            self.text = "Child document"

        if self.node.is_focused:
            self.text += " is focused"

    def build_internal(self, child_node):
        """Build a child accessibility node."""
        from ..dom.nodes import Element

        # Check if this is an iframe with loaded content
        if (
            isinstance(child_node, Element)
            and child_node.tag == "iframe"
            and hasattr(child_node, "frame")
            and child_node.frame
            and child_node.frame.loaded
        ):
            child = FrameAccessibilityNode(child_node, self)
        else:
            child = AccessibilityNode(child_node, self)
        if child.role != "none":
            self.children.append(child)
            child.build()
        else:
            for grandchild_node in child_node.children:
                self.build_internal(grandchild_node)

    def contains_point(self, x, y):
        """Check if this node contains a point."""
        for bound in self.bounds:
            if bound.contains(x, y):
                return True
        return False

    def hit_test(self, x, y):
        """Find the deepest accessibility node containing a point."""
        node = None
        if self.contains_point(x, y):
            node = self
        for child in self.children:
            res = child.hit_test(x, y)
            if res:
                node = res
        return node

    def __repr__(self):
        return "AccessibilityNode(node={} role={} text={} bounds={}".format(
            str(self.node), self.role, self.text, self.bounds
        )


class FrameAccessibilityNode(AccessibilityNode):
    """Accessibility node for iframes."""

    def __init__(self, node, parent=None):
        super().__init__(node, parent)
        self.scroll = self.node.frame.scroll if self.node.frame else 0
        self.zoom = (
            self.node.layout_object.zoom if self.node.layout_object else 1
        )

    def build(self):
        """Build accessibility tree for iframe content."""
        self.build_internal(self.node.frame.nodes)

    def hit_test(self, x, y):
        """Hit test with iframe coordinate transformation."""
        bounds = self.bounds[0]
        if not bounds.contains(x, y):
            return None

        # Import dpx locally to avoid circular dependency
        def dpx(css_px, zoom):
            return css_px * zoom

        new_x = x - bounds.left() - dpx(1, self.zoom)
        new_y = y - bounds.top() - dpx(1, self.zoom) + self.scroll
        node = self
        for child in self.children:
            res = child.hit_test(new_x, new_y)
            if res:
                node = res
        return node

    def map_to_parent(self, rect):
        """Map rect from iframe coordinates to parent coordinates."""
        bounds = self.bounds[0]
        rect.offset(bounds.left(), bounds.top() - self.scroll)
        rect.intersect(bounds)

    def __repr__(self):
        return "FrameAccessibilityNode(node={} role={} text={}".format(
            str(self.node), self.role, self.text
        )
