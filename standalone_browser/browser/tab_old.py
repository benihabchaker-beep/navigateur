"""Tab implementation for the browser.

This module implements the Tab class, which manages a single browser tab
with its rendering pipeline, event handling, and JavaScript execution.
"""

import math
from typing import Optional, Dict, List

from ..utils.config import WIDTH, HEIGHT, HSTEP, VSTEP, SCROLL_STEP
from ..dom.tree import tree_to_list
from ..tasks_threading.tasks import Task, TaskRunner, SingleThreadedTaskRunner, CommitData
from ..javascript.context import JSContext
from ..accessibility.tree import AccessibilityNode
from ..graphics.rendering import paint_tree
from .frame import Frame


class Tab:
    """Browser tab that manages a single web page with multi-frame support."""
    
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
        
        # Frame management
        self.root_frame = None
        self.focus = None
        self.focused_frame = None
        
        # Rendering pipeline flags
        self.needs_raf_callbacks = False
        self.needs_accessibility = False
        self.needs_paint = False
        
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
        # NOTE: Don't touch threading model per requirements
        self.task_runner = TaskRunner(self)
        self.task_runner.start_thread()

    def load(self, url, payload=None):
        """Load a URL into this tab.
        
        Args:
            url: URL object to load
            payload: Optional POST data
        """
        self.loaded = False
        self.focus_element(None)
        self.zoom = 1
        self.scroll = 0
        self.scroll_changed_in_tab = True
        self.task_runner.clear_pending_tasks()
        
        # Fetch the URL
        headers, body = url.request(self.url, payload)
        self.url = url
        self.accessibility_tree = None
        self.history.append(url)
        
        # Parse CSP headers
        self.allowed_origins = None
        if "content-security-policy" in headers:
            csp = headers["content-security-policy"].split()
            if len(csp) > 0 and csp[0] == "default-src":
                self.allowed_origins = csp[1:]
        
        # Parse HTML
        self.nodes = HTMLParser(body).parse()
        
        # Setup JavaScript context
        if self.js:
            self.js.discarded = True
        self.js = JSContext(self)
        
        # Load external scripts
        scripts = [
            node.attributes["src"] for node
            in tree_to_list(self.nodes, [])
            if isinstance(node, Element)
            and node.tag == "script"
            and "src" in node.attributes
        ]
        for script in scripts:
            script_url = url.resolve(script)
            if not self.allowed_request(script_url):
                print("Blocked script", script, "due to CSP")
                continue
            
            try:
                header, body = script_url.request(url)
            except:
                continue
            task = Task(self.js.run, script_url, body)
            self.task_runner.schedule_task(task)
        
        # Load stylesheets
        self.rules = DEFAULT_STYLE_SHEET.copy()
        links = [
            node.attributes["href"]
            for node in tree_to_list(self.nodes, [])
            if isinstance(node, Element)
            and node.tag == "link"
            and node.attributes.get("rel") == "stylesheet"
            and "href" in node.attributes
        ]
        for link in links:
            style_url = url.resolve(link)
            if not self.allowed_request(style_url):
                print("Blocked style", link, "due to CSP")
                continue
            try:
                header, body = style_url.request(url)
            except:
                continue
            self.rules.extend(CSSParser(body).parse())
        
        self.set_needs_render()
        self.loaded = True

    def allowed_request(self, url):
        """Check if a URL is allowed by CSP.
        
        Args:
            url: URL to check
            
        Returns:
            True if allowed, False otherwise
        """
        return self.allowed_origins is None or \
            url.origin() in self.allowed_origins

    def set_needs_render(self):
        """Mark that rendering is needed."""
        self.needs_style = True

    def run_animation_frame(self, scroll):
        """Run one animation frame.
        
        Args:
            scroll: Current scroll position from browser
        """
        if not self.scroll_changed_in_tab:
            self.scroll = scroll
        
        # Run requestAnimationFrame callbacks
        self.browser.measure.time('script-runRAFHandlers')
        self.js.interp.evaljs("__runRAFHandlers()")
        self.browser.measure.stop('script-runRAFHandlers')
        
        # Update animations
        for node in tree_to_list(self.nodes, []):
            for (property_name, animation) in node.animations.items():
                value = animation.animate()
                if value:
                    node.style[property_name] = value
                    if property_name == "opacity":
                        self.composited_updates.append(node)
                        self.set_needs_paint()
                    else:
                        self.set_needs_layout()
        
        needs_composite = self.needs_style or self.needs_layout
        self.render()
        
        # Handle focus scrolling
        if self.needs_focus_scroll and self.focus:
            self.scroll_to(self.focus)
        self.needs_focus_scroll = False
        
        # Prepare commit data
        scroll = None
        if self.scroll_changed_in_tab:
            scroll = self.scroll
        
        composited_updates = None
        if not needs_composite:
            composited_updates = {}
            for node in self.composited_updates:
                composited_updates[node] = node.blend_op
        self.composited_updates = []
        
        document_height = math.ceil(self.document.height + 2 * VSTEP)
        commit_data = CommitData(
            self.url,
            scroll,
            document_height,
            self.display_list,
            composited_updates,
            self.accessibility_tree,
            self.focus
        )
        self.display_list = None
        self.scroll_changed_in_tab = False
        self.accessibility_tree = None
        
        self.browser.commit(self, commit_data)

    def render(self):
        """Run the rendering pipeline."""
        self.browser.measure.time('render')
        
        # Style phase
        if self.needs_style:
            if self.dark_mode:
                INHERITED_PROPERTIES["color"] = "white"
            else:
                INHERITED_PROPERTIES["color"] = "black"
            style(self.nodes,
                  sorted(self.rules, key=cascade_priority), self)
            self.needs_layout = True
            self.needs_style = False
        
        # Layout phase
        if self.needs_layout:
            self.document = DocumentLayout(self.nodes)
            self.document.layout(self.zoom)
            self.needs_accessibility = True
            self.needs_paint = True
            self.needs_layout = False
        
        # Accessibility phase
        if self.needs_accessibility:
            self.accessibility_tree = AccessibilityNode(self.nodes)
            self.accessibility_tree.build()
            self.needs_accessibility = False
        
        # Paint phase
        if self.needs_paint:
            self.display_list = []
            paint_tree(self.document, self.display_list)
            self.needs_paint = False
        
        # Clamp scroll
        clamped_scroll = self.clamp_scroll(self.scroll)
        if clamped_scroll != self.scroll:
            self.scroll_changed_in_tab = True
        self.scroll = clamped_scroll
        
        self.browser.measure.stop('render')

    def clamp_scroll(self, scroll):
        """Clamp scroll position to valid range.
        
        Args:
            scroll: Desired scroll position
            
        Returns:
            Clamped scroll position
        """
        if not self.document:
            return 0
        height = math.ceil(self.document.height + 2 * VSTEP)
        maxscroll = height - self.tab_height
        return max(0, min(scroll, maxscroll))

    def click(self, x, y):
        """Handle click event.
        
        Args:
            x: Click x coordinate
            y: Click y coordinate (relative to tab)
        """
        self.render()
        self.focus_element(None)
        y += self.scroll
        
        import skia
        loc_rect = skia.Rect.MakeXYWH(x, y, 1, 1)
        
        from ..utils.helpers import absolute_bounds_for_obj
        objs = [
            obj for obj in tree_to_list(self.document, [])
            if absolute_bounds_for_obj(obj).intersects(loc_rect)
        ]
        if not objs:
            return
        
        elt = objs[-1].node
        if elt and self.js.dispatch_event("click", elt):
            return
        
        # Find focusable element
        from ..accessibility.tree import is_focusable
        while elt:
            if isinstance(elt, Text):
                pass
            elif is_focusable(elt):
                self.focus_element(elt)
                self.activate_element(elt)
                return
            elt = elt.parent

    def keypress(self, char):
        """Handle keypress event.
        
        Args:
            char: Character pressed
        """
        if self.focus and self.focus.tag == "input":
            if "value" not in self.focus.attributes:
                self.activate_element(self.focus)
            if self.js.dispatch_event("keydown", self.focus):
                return
            self.focus.attributes["value"] += char
            self.set_needs_render()

    def enter(self):
        """Handle Enter key press."""
        if not self.focus:
            return
        if self.js.dispatch_event("click", self.focus):
            return
        self.activate_element(self.focus)

    def scrolldown(self):
        """Scroll down by one step."""
        self.scroll = self.clamp_scroll(self.scroll + SCROLL_STEP)
        self.scroll_changed_in_tab = True
        self.set_needs_render()

    def advance_tab(self):
        """Move focus to next focusable element."""
        from ..accessibility.tree import is_focusable, get_tabindex
        
        focusable_nodes = [
            node
            for node in tree_to_list(self.nodes, [])
            if isinstance(node, Element) and is_focusable(node)
        ]
        focusable_nodes.sort(key=get_tabindex)
        
        if self.focus in focusable_nodes:
            idx = focusable_nodes.index(self.focus) + 1
        else:
            idx = 0
        
        if idx < len(focusable_nodes):
            self.focus_element(focusable_nodes[idx])
            self.browser.focus_content()
        else:
            self.focus_element(None)
            self.browser.focus_addressbar()
        self.set_needs_render()

    def focus_element(self, node):
        """Set focus to an element.
        
        Args:
            node: Element to focus, or None
        """
        if node and node != self.focus:
            self.needs_focus_scroll = True
        if self.focus:
            self.focus.is_focused = False
        self.focus = node
        if node:
            node.is_focused = True
        self.set_needs_render()

    def activate_element(self, elt):
        """Activate an element (click/enter).
        
        Args:
            elt: Element to activate
        """
        if elt.tag == "input":
            elt.attributes["value"] = ""
            self.set_needs_render()
        elif elt.tag == "a" and "href" in elt.attributes:
            url = self.url.resolve(elt.attributes["href"])
            self.load(url)
        elif elt.tag == "button":
            while elt:
                if elt.tag == "form" and "action" in elt.attributes:
                    self.submit_form(elt)
                    return
                elt = elt.parent

    def submit_form(self, elt):
        """Submit a form.
        
        Args:
            elt: Form element
        """
        if self.js.dispatch_event("submit", elt):
            return
        
        inputs = [
            node for node in tree_to_list(elt, [])
            if isinstance(node, Element)
            and node.tag == "input"
            and "name" in node.attributes
        ]
        
        body = ""
        for input in inputs:
            name = input.attributes["name"]
            value = input.attributes.get("value", "")
            body += "&" + name + "=" + value.replace(" ", "%20")
        body = body[1:]
        
        url = self.url.resolve(elt.attributes["action"])
        self.load(url, body)

    def scroll_to(self, elt):
        """Scroll to make an element visible.
        
        Args:
            elt: Element to scroll to
        """
        assert not (self.needs_style or self.needs_layout)
        objs = [
            obj for obj in tree_to_list(self.document, [])
            if obj.node == self.focus
        ]
        if not objs:
            return
        obj = objs[0]
        
        if self.scroll < obj.y < self.scroll + self.tab_height:
            return
        
        document_height = math.ceil(self.document.height + 2 * VSTEP)
        new_scroll = obj.y - SCROLL_STEP
        self.scroll = self.clamp_scroll(new_scroll)
        self.scroll_changed_in_tab = True

    def zoom_by(self, increment):
        """Zoom in or out.
        
        Args:
            increment: True to zoom in, False to zoom out
        """
        if increment:
            self.zoom *= 1.1
            self.scroll *= 1.1
        else:
            self.zoom *= 1 / 1.1
            self.scroll *= 1 / 1.1
        self.scroll_changed_in_tab = True
        self.set_needs_render()

    def reset_zoom(self):
        """Reset zoom to 100%."""
        self.scroll /= self.zoom
        self.zoom = 1
        self.scroll_changed_in_tab = True
        self.set_needs_render()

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
        self.set_needs_render()

    def set_needs_paint(self):
        """Mark that paint phase is needed."""
        self.needs_paint = True

    def set_needs_layout(self):
        """Mark that layout phase is needed."""
        self.needs_layout = True
