"""
Composited layer management for GPU-accelerated rendering.
"""

import skia
from ..utils.config import USE_GPU, SHOW_COMPOSITED_LAYER_BORDERS
from .commands import DrawOutline
from .effects import map_translation, parse_transform


def add_parent_pointers(nodes, parent=None):
    """Add parent pointers to display items.
    
    Args:
        nodes: List of display items
        parent: Parent display item
    """
    for node in nodes:
        node.parent = parent
        add_parent_pointers(node.children, node)


def local_to_absolute(display_item, rect):
    """Convert a rectangle from local to absolute coordinates."""
    while display_item.parent:
        rect = display_item.parent.map(rect)
        display_item = display_item.parent
    return rect


def absolute_to_local(display_item, rect):
    """Convert a rectangle from absolute to local coordinates."""
    parent_chain = []
    while display_item.parent:
        parent_chain.append(display_item.parent)
        display_item = display_item.parent
    for parent in reversed(parent_chain):
        rect = parent.unmap(rect)
    return rect


def absolute_bounds_for_obj(obj):
    """Get absolute bounds for a layout object."""
    rect = skia.Rect.MakeXYWH(
        obj.x, obj.y, obj.width, obj.height)
    cur = obj.node
    while cur:
        rect = map_translation(rect,
            parse_transform(
                cur.style.get("transform", "")))
        cur = cur.parent
    return rect


class CompositedLayer:
    """A composited layer for GPU-accelerated rendering."""
    
    def __init__(self, skia_context, display_item):
        self.skia_context = skia_context
        self.surface = None
        self.display_items = [display_item]
        self.parent = display_item.parent

    def can_merge(self, display_item):
        """Check if a display item can be merged into this layer."""
        return display_item.parent == \
            self.display_items[0].parent

    def add(self, display_item):
        """Add a display item to this layer."""
        assert self.can_merge(display_item)
        self.display_items.append(display_item)

    def composited_bounds(self):
        """Get the bounds of this layer in composited coordinates."""
        rect = skia.Rect.MakeEmpty()
        for item in self.display_items:
            rect.join(absolute_to_local(
                item, local_to_absolute(item, item.rect)))
        rect.outset(1, 1)
        return rect

    def absolute_bounds(self):
        """Get the bounds of this layer in absolute coordinates."""
        rect = skia.Rect.MakeEmpty()
        for item in self.display_items:
            rect.join(local_to_absolute(item, item.rect))
        return rect

    def raster(self):
        """Rasterize this layer to a surface."""
        bounds = self.composited_bounds()
        if bounds.isEmpty(): 
            return
        irect = bounds.roundOut()

        if not self.surface:
            if USE_GPU:
                self.surface = skia.Surface.MakeRenderTarget(
                    self.skia_context, skia.Budgeted.kNo,
                    skia.ImageInfo.MakeN32Premul(
                        irect.width(), irect.height()))
                if not self.surface:
                    self.surface = skia.Surface.MakeRaster(
                        skia.ImageInfo.Make(
                            irect.width(), irect.height(),
                            ct=skia.kRGBA_8888_ColorType,
                            at=skia.kUnpremul_AlphaType
                        )
                    )
                assert self.surface
            else:
                self.surface = skia.Surface.MakeRaster(
                    skia.ImageInfo.Make(
                        irect.width(), irect.height(),
                        ct=skia.kRGBA_8888_ColorType,
                        at=skia.kUnpremul_AlphaType
                    )
                )

        canvas = self.surface.getCanvas()

        canvas.clear(skia.ColorTRANSPARENT)
        canvas.save()
        canvas.translate(-bounds.left(), -bounds.top())
        for item in self.display_items:
            item.execute(canvas)
        canvas.restore()

        if SHOW_COMPOSITED_LAYER_BORDERS:
            border_rect = skia.Rect.MakeXYWH(
                1, 1, irect.width() - 2, irect.height() - 2)
            DrawOutline(border_rect, "red", 1).execute(canvas)

    def __repr__(self):
        return ("layer: composited_bounds={} " +
            "absolute_bounds={} first_chunk={}").format(
            self.composited_bounds(), self.absolute_bounds(),
            self.display_items if len(self.display_items) > 0 else 'None')
