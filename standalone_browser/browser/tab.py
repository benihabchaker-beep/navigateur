"""Tab implementation for the browser.

This module implements the Tab class, which manages a single browser tab
with multi-frame support for iframes.
"""

import math
from typing import Optional, Dict, List

from ..utils.config import WIDTH, HEIGHT, HSTEP, VSTEP, SCROLL_STEP
from ..dom.tree import tree_to_list
from ..tasks_threading.tasks import (
    Task,
    TaskRunner,
    SingleThreadedTaskRunner,
    CommitData,
)
from ..javascript.context import JSContext
from ..accessibility.tree import AccessibilityNode
from ..graphics.rendering import paint_tree
from .frame import Frame


class Tab:
    """Browser tab that manages frames (including iframes)."""

    def __init__(self, browser, tab_height: int):
        """Initialize a new tab.

        Args:
            browser: Parent Browser instance
            tab_height: Height of the tab content area
        """
        self.browser = browser
        self.tab_height = tab_height

        # Navigation state
        self.history: List = []
        self.url = ""
        self.title = ""

        # Frame management
        self.root_frame = None
        self.focus = None
        self.focused_frame = None

        # Rendering pipeline flags
        self.needs_raf_callbacks = False
        self.needs_accessibility = False
        self.needs_paint = False
        self.display_list = None

        # Accessibility
        self.accessibility_is_on = False
        self.accessibility_tree = None
        self.has_spoken_document = False
        self.accessibility_focus = None

        # State
        self.dark_mode = browser.dark_mode
        self.loaded = False

        # Compositing
        self.composited_updates: List = []
        self.zoom = 1.0

        # Multi-frame support (iframes)
        self.window_id_to_frame: Dict = {}
        self.origin_to_js: Dict = {}

        # Task runner for async operations
        self.task_runner = TaskRunner(self)
        self.task_runner.start_thread()

    def load(self, url, payload=None):
        """Load a URL into this tab.

        Args:
            url: URL object to load
            payload: Optional POST data
        """
        self.loaded = False
        self.url = url  # Store the URL so commit can detect page changes
        self.history.append(url)
        self.task_runner.clear_pending_tasks()
        self.root_frame = Frame(self, None, None)
        # Reset scroll to 0 for new page navigation
        self.root_frame.scroll = 0
        self.root_frame.load(url, payload)
        # Use actual browser window width instead of hardcoded WIDTH
        self.root_frame.frame_width = self.browser.window_width
        self.root_frame.frame_height = self.tab_height
        self.loaded = True

        # Explicitly trigger render after load
        self.root_frame.set_needs_render()
        self.set_needs_paint()

        # Force composite and schedule animation frame for navigation
        self.browser.lock.acquire(blocking=True)
        self.browser.set_needs_composite()
        # CRITICAL: Set the flag so mainloop will schedule the animation frame
        self.browser.needs_animation_frame = True
        self.browser.lock.release()

    def get_js(self, url):
        """Get JSContext for a given URL origin.

        Args:
            url: URL to get context for

        Returns:
            JSContext instance
        """
        origin = url.origin()
        # For simplicity, create separate context per origin
        if origin not in self.origin_to_js:
            self.origin_to_js[origin] = JSContext(self, origin)
        return self.origin_to_js[origin]

    def set_needs_render_all_frames(self):
        """Mark all frames as needing render."""
        for id, frame in self.window_id_to_frame.items():
            frame.set_needs_render()

    def set_needs_paint(self):
        """Mark tab as needing paint."""
        self.needs_paint = True
        self.browser.set_needs_animation_frame(self)

    def run_animation_frame(self, scroll):
        """Run one animation frame.

        Args:
            scroll: Current scroll position from browser
        """
        if not self.root_frame.scroll_changed_in_frame:
            self.root_frame.scroll = scroll

        needs_composite = False
        for window_id, frame in self.window_id_to_frame.items():
            if not frame.loaded:
                continue
            # Run requestAnimationFrame callbacks
            self.browser.measure.time("script-runRAFHandlers")
            code = frame.js.wrap("window.__runRAFHandlers()", window_id)
            frame.js.interp.evaljs(code)
            self.browser.measure.stop("script-runRAFHandlers")

            # Update animations
            for node in tree_to_list(frame.nodes, []):
                for property_name, animation in node.animations.items():
                    value = animation.animate()
                    if value:
                        node.style[property_name] = value
                        if property_name == "opacity":
                            self.composited_updates.append(node)
                            frame.set_needs_paint()
                        else:
                            frame.set_needs_layout()

            # Render if needed
            if frame.needs_style or frame.needs_layout:
                needs_composite = True
                frame.render()
                # If frame needs paint after render, set tab needs paint
                if frame.needs_paint:
                    self.needs_paint = True

        # Build accessibility tree from all frames
        if self.needs_accessibility:
            from ..accessibility.tree import AccessibilityNode

            self.accessibility_tree = AccessibilityNode(self.root_frame.nodes)
            self.accessibility_tree.build()
            self.needs_accessibility = False
            self.needs_paint = True

        # Paint display list if needed
        if self.needs_paint:
            from ..graphics.rendering import paint_tree

            self.display_list = []
            self.browser.measure.time("paint")
            paint_tree(self.root_frame.document, self.display_list)
            self.browser.measure.stop("paint")
            self.needs_paint = False

        # Prepare commit data
        scroll = None
        if self.root_frame.scroll_changed_in_frame:
            scroll = self.root_frame.scroll

        composited_updates = None
        if not needs_composite:
            composited_updates = {}
            for node in self.composited_updates:
                composited_updates[node] = node.blend_op
        self.composited_updates = []

        document_height = 0
        if self.root_frame.document:
            document_height = math.ceil(
                self.root_frame.document.height + 2 * VSTEP
            )

        commit_data = CommitData(
            self.url if hasattr(self, "url") else self.root_frame.url,
            scroll,
            document_height,
            self.display_list,
            composited_updates,
            self.accessibility_tree,
            self.focus,
        )

        self.display_list = None
        self.root_frame.scroll_changed_in_frame = False
        self.accessibility_tree = None

        self.browser.commit(self, commit_data)

    def render(self):
        """Render all frames."""
        for window_id, frame in self.window_id_to_frame.items():
            if frame.loaded:
                frame.render()

    def click(self, x, y):
        """Handle click event.

        Args:
            x: Click x coordinate
            y: Click y coordinate (relative to tab)
        """
        self.render()
        self.root_frame.click(x, y)

    def keypress(self, char):
        """Handle keypress event.

        Args:
            char: Character pressed
        """
        frame = self.focused_frame
        if not frame:
            frame = self.root_frame
        frame.keypress(char)

    def backspace(self):
        """Handle backspace key in content."""
        frame = self.focused_frame
        if not frame:
            frame = self.root_frame
        frame.backspace()

    def scrolldown(self):
        """Scroll down."""
        frame = self.focused_frame or self.root_frame
        frame.scrolldown()
        self.needs_accessibility = True
        self.set_needs_paint()

    def scrollup(self):
        """Scroll up."""
        frame = self.focused_frame or self.root_frame
        frame.scrollup()
        self.needs_accessibility = True
        self.set_needs_paint()

    def set_scroll(self, scroll):
        """Set scroll position directly.

        Args:
            scroll: New scroll position
        """
        frame = self.focused_frame or self.root_frame
        frame.scroll = frame.clamp_scroll(scroll)
        frame.scroll_changed_in_frame = True
        self.needs_accessibility = True
        self.set_needs_paint()

    def update_title(self, title):
        """Update tab title and browser window title.

        Args:
            title: New page title
        """
        self.title = title
        # Update window title if this is the active tab
        if self.browser.active_tab == self:
            self.browser.set_window_title(title)

    def enter(self):
        """Handle Enter key press."""
        if self.focus:
            frame = self.focused_frame or self.root_frame
            frame.activate_element(self.focus)

    def advance_tab(self):
        """Move focus to next focusable element."""
        frame = self.focused_frame or self.root_frame
        frame.advance_tab()

    def zoom_by(self, increment):
        """Zoom in or out.

        Args:
            increment: True to zoom in, False to zoom out
        """
        if increment:
            self.zoom *= 1.1
            self.root_frame.scroll *= 1.1
        else:
            self.zoom *= 1 / 1.1
            self.root_frame.scroll *= 1 / 1.1
        self.root_frame.scroll_changed_in_frame = True
        self.set_needs_render_all_frames()

    def reset_zoom(self):
        """Reset zoom to 100%."""
        self.root_frame.scroll_changed_in_frame = True
        self.root_frame.scroll /= self.zoom
        self.zoom = 1
        self.set_needs_render_all_frames()

    def go_back(self):
        """Go back in history."""
        if len(self.history) > 1:
            self.history.pop()
            back = self.history.pop()
            self.load(back)

    def set_dark_mode(self, val):
        """Set dark mode.

        Args:
            val: True for dark mode, False for light mode
        """
        self.dark_mode = val
        self.set_needs_render_all_frames()

    def set_needs_render(self):
        """Mark root frame as needing render."""
        if self.root_frame:
            self.root_frame.set_needs_render()

    def post_message(self, message, target_window_id):
        """Post a message to another frame.

        Args:
            message: Message to send
            target_window_id: Target frame's window ID
        """
        frame = self.window_id_to_frame[target_window_id]
        frame.js.dispatch_post_message(message, target_window_id)
