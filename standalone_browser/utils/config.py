"""
Configuration and constants for the standalone web browser.
"""

# Display Constants
WIDTH = 800
HEIGHT = 600
HSTEP = 13
VSTEP = 18
SCROLL_STEP = 100

# Layout Constants
INPUT_WIDTH_PX = 200
IFRAME_WIDTH_PX = 300
IFRAME_HEIGHT_PX = 150

# Timing
REFRESH_RATE_SEC = 0.033  # ~30fps

# Block-level HTML elements
BLOCK_ELEMENTS = [
    "html", "body", "article", "section", "nav", "aside",
    "h1", "h2", "h3", "h4", "h5", "h6", "hgroup", "header",
    "footer", "address", "p", "hr", "pre", "blockquote",
    "ol", "ul", "menu", "li", "dl", "dt", "dd", "figure",
    "figcaption", "main", "div", "table", "form", "fieldset",
    "legend", "details", "summary"
]

# Inherited CSS properties
INHERITED_PROPERTIES = {
    "font-size": "16px",
    "font-style": "normal",
    "font-weight": "normal",
    "color": "black",
}

# Feature Flags
SHOW_COMPOSITED_LAYER_BORDERS = False
USE_COMPOSITING = True
USE_GPU = True
USE_BROWSER_THREAD = True
FORCE_CROSS_ORIGIN_IFRAMES = False
ASSERT_LAYOUT_CLEAN = False
PRINT_INVALIDATION_DEPENDENCIES = False
OUTPUT_TRACE = False

def parse_flags():
    """Parse command-line flags to configure browser behavior."""
    import argparse
    import sys
    
    global SHOW_COMPOSITED_LAYER_BORDERS, USE_COMPOSITING, USE_GPU, \
        USE_BROWSER_THREAD, FORCE_CROSS_ORIGIN_IFRAMES, ASSERT_LAYOUT_CLEAN, \
        PRINT_INVALIDATION_DEPENDENCIES, OUTPUT_TRACE

    parser = argparse.ArgumentParser(description='Standalone Web Browser')
    parser.add_argument("url", type=str, help="URL to load")
    parser.add_argument('--single_threaded', action="store_true", default=False,
        help='Whether to run the browser without a browser thread')
    parser.add_argument('--disable_compositing', action="store_true",
        default=False, help='Whether to composite some elements')
    parser.add_argument('--disable_gpu', action='store_true',
        default=False, help='Whether to disable use of the GPU')
    parser.add_argument('--show_composited_layer_borders', action="store_true",
        default=False, help='Whether to visually indicate composited layer borders')
    parser.add_argument("--force_cross_origin_iframes", action="store_true",
        default=False, help="Whether to treat all iframes as cross-origin")
    parser.add_argument("--assert_layout_clean", action="store_true",
        default=False, help="Assert layout is clean once complete")
    parser.add_argument("--print_invalidation_dependencies", action="store_true",
        default=False, help="Whether to print out all invalidation dependencies")
    parser.add_argument("--trace", action="store_true",
        default=False, help="Whether to output a browser.trace file")
    args = parser.parse_args()

    USE_BROWSER_THREAD = not args.single_threaded
    USE_GPU = not args.disable_gpu
    USE_COMPOSITING = not args.disable_compositing and not args.disable_gpu
    SHOW_COMPOSITED_LAYER_BORDERS = args.show_composited_layer_borders
    FORCE_CROSS_ORIGIN_IFRAMES = args.force_cross_origin_iframes
    ASSERT_LAYOUT_CLEAN = args.assert_layout_clean
    PRINT_INVALIDATION_DEPENDENCIES = args.print_invalidation_dependencies
    OUTPUT_TRACE = args.trace

    sys.argv = [sys.argv[0], args.url]
