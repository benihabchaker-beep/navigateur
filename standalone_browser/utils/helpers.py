"""Helper utilities for the browser."""

import skia


def dpx(css_px: float, zoom: float) -> float:
    """
    Convert CSS pixels to device pixels accounting for zoom.
    
    Args:
        css_px: Size in CSS pixels
        zoom: Current zoom level
        
    Returns:
        Size in device pixels
    """
    return css_px * zoom


def absolute_bounds_for_obj(obj):
    """
    Get absolute bounds for a layout object.
    
    Args:
        obj: Layout object
        
    Returns:
        Skia Rect with absolute bounds
    """
    from ..graphics.effects import map_translation, parse_transform
    
    rect = skia.Rect.MakeXYWH(
        obj.x, obj.y, obj.width, obj.height)
    cur = obj.node
    while cur:
        rect = map_translation(rect,
            parse_transform(
                cur.style.get("transform", "")))
        cur = cur.parent
    return rect
