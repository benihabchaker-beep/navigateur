"""
Embedded layout for input, image, and iframe elements.
"""

import skia
from .helpers import dpx, font
from ..graphics.fonts import linespace
from ..graphics.commands import DrawRRect, DrawText, DrawLine, DrawImage
from ..graphics.effects import Transform, Blend
from ..dom.nodes import Text


class EmbedLayout:
    """Base class for embedded elements (input, img, iframe)."""

    def __init__(self, node, parent, previous, frame):
        self.node = node
        self.frame = frame
        node.layout_object = self
        self.children = []
        self.parent = parent
        self.previous = previous
        self.x = None
        self.y = None
        self.width = None
        self.height = None
        self.font = None

    def layout(self):
        """Base layout for embedded elements."""
        self.zoom = self.parent.zoom
        self.font = font(self.node.style, self.zoom)
        if self.previous:
            space = self.previous.font.measureText(" ")
            self.x = self.previous.x + space + self.previous.width
        else:
            self.x = self.parent.x

    def should_paint(self):
        """Embedded elements should be painted."""
        return True


class InputLayout(EmbedLayout):
    """Layout for input and button elements."""

    def __init__(self, node, parent, previous, frame):
        super().__init__(node, parent, previous, frame)

    def layout(self):
        """Compute layout for input element."""
        super().layout()

        from ..utils.config import INPUT_WIDTH_PX

        if self.node.tag == "button":
            # Button width based on text content
            if len(self.node.children) == 1 and isinstance(
                self.node.children[0], Text
            ):
                text = self.node.children[0].text
            else:
                text = ""
            # Add padding for button
            padding = dpx(16, self.zoom)  # 8px padding on each side
            self.width = self.font.measureText(text) + padding
        else:
            # Input field - use fixed width
            self.width = dpx(INPUT_WIDTH_PX, self.zoom)

        self.height = linespace(self.font)

        self.ascent = -self.height
        self.descent = 0

    def self_rect(self):
        """Get the rectangle for this input."""
        return skia.Rect.MakeLTRB(
            self.x, self.y, self.x + self.width, self.y + self.height
        )

    def paint(self):
        """Generate paint commands for this input."""
        cmds = []

        bgcolor = self.node.style.get("background-color", "transparent")
        if bgcolor != "transparent":
            radius = dpx(
                float(self.node.style.get("border-radius", "0px")[:-2]),
                self.zoom,
            )
            cmds.append(DrawRRect(self.self_rect(), radius, bgcolor))

        if self.node.tag == "input":
            text = self.node.attributes.get("value", "")
        elif self.node.tag == "button":
            if len(self.node.children) == 1 and isinstance(
                self.node.children[0], Text
            ):
                text = self.node.children[0].text
            else:
                print("Ignoring HTML contents inside button")
                text = ""

        color = self.node.style["color"]
        # Center text for buttons
        if self.node.tag == "button":
            text_width = self.font.measureText(text)
            text_x = self.x + (self.width - text_width) / 2
        else:
            text_x = self.x
        cmds.append(DrawText(text_x, self.y, text, self.font, color))

        if self.node.is_focused and self.node.tag == "input":
            cx = self.x + self.font.measureText(text)
            cmds.append(
                DrawLine(cx, self.y, cx, self.y + self.height, color, 1)
            )

        return cmds

    def paint_effects(self, cmds):
        """Apply visual effects to this input."""
        from ..graphics.rendering import paint_visual_effects
        from ..css.style import paint_outline

        cmds = paint_visual_effects(self.node, cmds, self.self_rect())
        paint_outline(self.node, cmds, self.self_rect(), self.zoom)
        return cmds

    def __repr__(self):
        return "InputLayout(x={}, y={}, width={}, height={})".format(
            self.x, self.y, self.width, self.height
        )


class ImageLayout(EmbedLayout):
    """Layout for image elements."""

    def __init__(self, node, parent, previous, frame):
        super().__init__(node, parent, previous, frame)

    def layout(self):
        """Compute layout for image element."""
        super().layout()

        width_attr = self.node.attributes.get("width")
        height_attr = self.node.attributes.get("height")
        image_width = self.node.image.width()
        image_height = self.node.image.height()
        aspect_ratio = image_width / image_height

        if width_attr and height_attr:
            self.width = dpx(int(width_attr), self.zoom)
            self.img_height = dpx(int(height_attr), self.zoom)
        elif width_attr:
            self.width = dpx(int(width_attr), self.zoom)
            self.img_height = self.width / aspect_ratio
        elif height_attr:
            self.img_height = dpx(int(height_attr), self.zoom)
            self.width = self.img_height * aspect_ratio
        else:
            self.width = dpx(image_width, self.zoom)
            self.img_height = dpx(image_height, self.zoom)

        self.height = max(self.img_height, linespace(self.font))

        self.ascent = -self.height
        self.descent = 0

    def self_rect(self):
        """Get the rectangle for this image."""
        return skia.Rect.MakeLTRB(
            self.x, self.y, self.x + self.width, self.y + self.height
        )

    def paint(self):
        """Generate paint commands for this image."""
        cmds = []
        rect = skia.Rect.MakeLTRB(
            self.x,
            self.y + self.height - self.img_height,
            self.x + self.width,
            self.y + self.height,
        )
        quality = self.node.style.get("image-rendering", "auto")
        cmds.append(DrawImage(self.node.image, rect, quality))
        return cmds

    def paint_effects(self, cmds):
        """Apply visual effects to this image (none)."""
        return cmds

    def __repr__(self):
        return (
            "ImageLayout(src={}, x={}, y={}, width={}," + "height={})"
        ).format(
            self.node.attributes["src"],
            self.x,
            self.y,
            self.width,
            self.height,
        )


IFRAME_WIDTH_PX = 300
IFRAME_HEIGHT_PX = 150


class IframeLayout(EmbedLayout):
    """Layout for iframe elements."""

    def __init__(self, node, parent, previous, parent_frame):
        super().__init__(node, parent, previous, parent_frame)

    def layout(self):
        """Compute layout for iframe element."""
        super().layout()

        width_attr = self.node.attributes.get("width")
        height_attr = self.node.attributes.get("height")

        if width_attr:
            self.width = dpx(int(width_attr) + 2, self.zoom)
        else:
            self.width = dpx(IFRAME_WIDTH_PX + 2, self.zoom)

        if height_attr:
            self.height = dpx(int(height_attr) + 2, self.zoom)
        else:
            self.height = dpx(IFRAME_HEIGHT_PX + 2, self.zoom)

        if self.node.frame and self.node.frame.loaded:
            self.node.frame.frame_height = self.height - dpx(2, self.zoom)
            self.node.frame.frame_width = self.width - dpx(2, self.zoom)

        self.ascent = -self.height
        self.descent = 0

    def self_rect(self):
        """Get the rectangle for this iframe."""
        return skia.Rect.MakeLTRB(
            self.x, self.y, self.x + self.width, self.y + self.height
        )

    def paint(self):
        """Generate paint commands for this iframe."""
        cmds = []

        rect = skia.Rect.MakeLTRB(
            self.x, self.y, self.x + self.width, self.y + self.height
        )
        bgcolor = self.node.style.get("background-color", "transparent")
        if bgcolor != "transparent":
            radius = dpx(
                float(self.node.style.get("border-radius", "0px")[:-2]),
                self.zoom,
            )
            cmds.append(DrawRRect(rect, radius, bgcolor))
        return cmds

    def paint_effects(self, cmds):
        """Apply visual effects to this iframe."""
        from ..graphics.rendering import paint_visual_effects
        from ..css.style import paint_outline

        rect = skia.Rect.MakeLTRB(
            self.x, self.y, self.x + self.width, self.y + self.height
        )
        diff = dpx(1, self.zoom)
        offset = (self.x + diff, self.y + diff)
        cmds = [Transform(offset, rect, self.node, cmds)]
        inner_rect = skia.Rect.MakeLTRB(
            self.x + diff,
            self.y + diff,
            self.x + self.width - diff,
            self.y + self.height - diff,
        )
        internal_cmds = cmds
        internal_cmds.append(
            Blend(
                1.0,
                "destination-in",
                None,
                [DrawRRect(inner_rect, 0, "white")],
            )
        )
        cmds = [Blend(1.0, "source-over", self.node, internal_cmds)]
        paint_outline(self.node, cmds, rect, self.zoom)
        cmds = paint_visual_effects(self.node, cmds, rect)
        return cmds

    def __repr__(self):
        return "IframeLayout(src={}, x={}, y={}, width={}, height={})".format(
            self.node.attributes["src"],
            self.x,
            self.y,
            self.width,
            self.height,
        )
