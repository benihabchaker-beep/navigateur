"""
Inline layout for text and line layout.
"""

import skia
from .helpers import font
from ..graphics.fonts import linespace
from ..graphics.commands import DrawText, DrawLine


class LineLayout:
    """Layout object for a line of inline content."""
    
    def __init__(self, node, parent, previous):
        self.node = node
        self.parent = parent
        self.previous = previous
        self.children = []
        self.x = None
        self.y = None
        self.width = None
        self.height = None

    def layout(self):
        """Compute the layout for this line."""
        self.zoom = self.parent.zoom
        self.width = self.parent.width
        self.x = self.parent.x

        if self.previous:
            self.y = self.previous.y + self.previous.height
        else:
            self.y = self.parent.y

        for word in self.children:
            word.layout()

        if not self.children:
            self.height = 0
            return

        max_ascent = max([-child.ascent 
                          for child in self.children])
        baseline = self.y + max_ascent

        for child in self.children:
            if isinstance(child, TextLayout):
                child.y = baseline + child.ascent / 1.25
            else:
                child.y = baseline + child.ascent
        max_descent = max([child.descent
                           for child in self.children])
        self.height = max_ascent + max_descent

    def paint(self):
        """Generate paint commands (lines don't paint themselves)."""
        return []

    def paint_effects(self, cmds):
        """Apply visual effects (outline) to this line."""
        from ..css.style import parse_outline, paint_outline
        
        outline_rect = skia.Rect.MakeEmpty()
        outline_node = None
        for child in self.children:
            outline_str = child.node.parent.style.get("outline")
            if parse_outline(outline_str):
                outline_rect.join(child.self_rect())
                outline_node = child.node.parent

        if outline_node:
            paint_outline(
                outline_node, cmds, outline_rect, self.zoom)

        return cmds

    def __repr__(self):
        return "LineLayout(x={}, y={}, width={}, height={})".format(
            self.x, self.y, self.width, self.height)


class TextLayout:
    """Layout object for a single word of text."""
    
    def __init__(self, node, word, parent, previous):
        self.node = node
        self.word = word
        self.parent = parent
        self.previous = previous
        self.children = []
        self.x = None
        self.y = None
        self.width = None
        self.height = None
        self.font = None
        self.zoom = None

    def layout(self):
        """Compute the layout for this word."""
        self.zoom = self.parent.zoom
        self.font = font(self.node.style, self.zoom)

        # Do not set self.y - parent sets it!
        self.width = self.font.measureText(self.word)

        if self.previous:
            space = self.previous.font.measureText(" ")
            self.x = self.previous.x + space + self.previous.width
        else:
            self.x = self.parent.x

        self.height = linespace(self.font)

        self.ascent = self.font.getMetrics().fAscent * 1.25
        self.descent = self.font.getMetrics().fDescent * 1.25

    def self_rect(self):
        """Get the rectangle for this word."""
        return skia.Rect.MakeLTRB(
            self.x, self.y, self.x + self.width,
            self.y + self.height)

    def paint(self):
        """Generate paint commands for this word."""
        color = self.node.style["color"]
        return [DrawText(self.x, self.y, self.word, self.font, color)]

    def paint_effects(self, cmds):
        """Apply visual effects (no effects for text)."""
        return cmds

    def __repr__(self):
        return "TextLayout(x={}, y={}, width={}, height={}, word={})".format(
            self.x, self.y, self.width, self.height, self.word)
