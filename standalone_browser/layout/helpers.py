"""
Layout helper functions.
"""

from ..graphics.fonts import get_font


def dpx(css_px, zoom):
    """Convert CSS pixels to device pixels based on zoom level."""
    return css_px * zoom


def font(style, zoom):
    """Get a font from a style dictionary."""
    weight = style["font-weight"]
    variant = style["font-style"]
    size = None
    try:
        size = float(style["font-size"][:-2]) * 0.75
    except:
        size = 16
    font_size = dpx(size, zoom)
    return get_font(font_size, weight, variant)
