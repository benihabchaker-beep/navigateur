"""
Document layout - the root layout node.
"""

import skia
from .block import BlockLayout
from .helpers import dpx
from ..utils.config import HSTEP, VSTEP
from ..graphics.effects import Transform


class DocumentLayout:
    """Root layout object for a document."""
    
    def __init__(self, node, frame):
        self.node = node
        self.frame = frame
        node.layout_object = self
        self.parent = None
        self.previous = None
        self.children = []

    def layout(self, width, zoom):
        """Lay out the document."""
        self.zoom = zoom
        child = BlockLayout(self.node, self, None, self.frame)
        self.children.append(child)

        self.width = width - 2 * dpx(HSTEP, self.zoom)
        self.x = dpx(HSTEP, self.zoom)
        self.y = dpx(VSTEP, self.zoom)
        child.layout()
        self.height = child.height

    def paint(self):
        """Paint the document (returns empty list, children do the painting)."""
        return []

    def paint_effects(self, cmds):
        """Apply visual effects for iframe scrolling."""
        if self.frame != self.frame.tab.root_frame and self.frame.scroll != 0:
            rect = skia.Rect.MakeLTRB(
                self.x, self.y,
                self.x + self.width, self.y + self.height)
            cmds = [Transform((0, - self.frame.scroll), rect, self.node, cmds)]
        return cmds

    def __repr__(self):
        return "DocumentLayout()"
