"""Utility modules for the standalone browser."""

from .config import (
    WIDTH, HEIGHT, HSTEP, VSTEP, SCROLL_STEP,
    INPUT_WIDTH_PX, IFRAME_WIDTH_PX, IFRAME_HEIGHT_PX,
    REFRESH_RATE_SEC, BLOCK_ELEMENTS, INHERITED_PROPERTIES,
    USE_COMPOSITING, USE_GPU, USE_BROWSER_THREAD,
    FORCE_CROSS_ORIGIN_IFRAMES, SHOW_COMPOSITED_LAYER_BORDERS,
    OUTPUT_TRACE, parse_flags
)
from .measure import MeasureTime
from .helpers import dpx, absolute_bounds_for_obj

__all__ = [
    'WIDTH', 'HEIGHT', 'HSTEP', 'VSTEP', 'SCROLL_STEP',
    'INPUT_WIDTH_PX', 'IFRAME_WIDTH_PX', 'IFRAME_HEIGHT_PX',
    'REFRESH_RATE_SEC', 'BLOCK_ELEMENTS', 'INHERITED_PROPERTIES',
    'USE_COMPOSITING', 'USE_GPU', 'USE_BROWSER_THREAD',
    'FORCE_CROSS_ORIGIN_IFRAMES', 'SHOW_COMPOSITED_LAYER_BORDERS',
    'OUTPUT_TRACE', 'parse_flags', 'MeasureTime', 'dpx',
    'absolute_bounds_for_obj',
]
