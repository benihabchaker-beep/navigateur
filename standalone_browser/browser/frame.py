"""
Frame class for main document and iframes.
"""

import math
import urllib.parse
import skia
from ..dom.nodes import Element, Text
from ..dom.tree import tree_to_list
from ..dom.parser import HTMLParser
from ..css.parser import CSSParser
from ..css.style import style, cascade_priority
from ..layout.document import DocumentLayout
from ..layout.helpers import dpx
from ..layout.embedded import IFRAME_WIDTH_PX, IFRAME_HEIGHT_PX
from ..javascript.context import JSContext
from ..tasks_threading.tasks import Task
from ..utils.config import INHERITED_PROPERTIES, VSTEP, SCROLL_STEP, WIDTH
from ..utils.helpers import absolute_bounds_for_obj
from ..accessibility.tree import is_focusable, get_tabindex
from ..graphics.rendering import paint_tree


# Broken image placeholder
try:
    import importlib.resources

    with importlib.resources.path(
        "standalone_browser.assets", "broken_image.png"
    ) as p:
        BROKEN_IMAGE = skia.Image.open(str(p))
except:
    import os

    broken_path = os.path.join(
        os.path.dirname(__file__), "..", "assets", "broken_image.png"
    )
    BROKEN_IMAGE = skia.Image.open(broken_path)


class Frame:
    """A frame representing a document or iframe."""

    def __init__(self, tab, parent_frame, frame_element):
        self.tab = tab
        self.parent_frame = parent_frame
        self.frame_element = frame_element
        self.needs_style = False
        self.needs_layout = False

        self.document = None
        self.scroll = 0
        self.scroll_changed_in_frame = True
        self.needs_focus_scroll = False
        self.nodes = None
        self.url = None
        self.js = None
        self.loaded = False

        self.frame_width = 0
        self.frame_height = 0

        self.window_id = len(self.tab.window_id_to_frame)
        self.tab.window_id_to_frame[self.window_id] = self

        self.allowed_origins = None
        self.rules = []
        self.zoom = 1

    def set_needs_render(self):
        """Mark that the frame needs style/layout/paint."""
        self.needs_style = True
        self.tab.needs_accessibility = True
        self.tab.set_needs_paint()

    def set_needs_layout(self):
        """Mark that the frame needs layout."""
        self.needs_layout = True
        self.tab.needs_accessibility = True
        self.tab.set_needs_paint()

    def set_frame_height(self, height):
        """Set the frame height and trigger re-layout.

        Args:
            height: New frame height
        """
        self.frame_height = height
        if self.document:
            self.set_needs_layout()

    def allowed_request(self, url):
        """Check if a URL is allowed by CSP."""
        return (
            self.allowed_origins == None
            or url.origin() in self.allowed_origins
        )

    def load(self, url, payload=None):
        """Load a URL into this frame."""
        self.loaded = False
        self.zoom = 1
        self.scroll = 0
        self.scroll_changed_in_frame = True
        headers, body = url.request(self.url, payload)
        body = body.decode("utf8", "replace")
        self.url = url

        # Parse CSP headers
        self.allowed_origins = None
        if "content-security-policy" in headers:
            csp = headers["content-security-policy"].split()
            if len(csp) > 0 and csp[0] == "default-src":
                self.allowed_origins = csp[1:]

        # Parse HTML
        self.nodes = HTMLParser(body).parse()

        # Extract and update page title
        self.tab.update_title(self.get_title())

        # Set up JavaScript context
        if self.js:
            self.js.discarded = True
        self.js = self.tab.get_js(url)
        self.js.add_window(self)

        # Import Text for inline script and style extraction
        from ..dom.nodes import Text

        # Load scripts (both external and inline)
        script_nodes = [
            node
            for node in tree_to_list(self.nodes, [])
            if isinstance(node, Element) and node.tag == "script"
        ]

        for script_node in script_nodes:
            if "src" in script_node.attributes:
                # External script
                script_src = script_node.attributes["src"]
                script_url = url.resolve(script_src)
                if not self.allowed_request(script_url):
                    print("Blocked script", script_src, "due to CSP")
                    continue

                try:
                    header, body = script_url.request(url)
                except:
                    continue
                body = body.decode("utf8", "replace")
                task = Task(self.js.run, script_url, body, self.window_id)
                self.tab.task_runner.schedule_task(task)
            else:
                # Inline script - get text content from children
                script_text = ""
                for child in script_node.children:
                    if isinstance(child, Text):
                        script_text += child.text
                if script_text.strip():
                    print(
                        f"[SCRIPT] Loading inline script ({len(script_text)} chars)"
                    )
                    task = Task(
                        self.js.run, "inline", script_text, self.window_id
                    )
                    self.tab.task_runner.schedule_task(task)

        # Load stylesheets
        from ..css.style import DEFAULT_STYLE_SHEET

        self.rules = DEFAULT_STYLE_SHEET.copy()

        # Parse inline <style> tags first
        style_tags = [
            node
            for node in tree_to_list(self.nodes, [])
            if isinstance(node, Element) and node.tag == "style"
        ]
        for style_tag in style_tags:
            # Get text content from style element
            css_text = ""
            for child in style_tag.children:
                if isinstance(child, Text):
                    css_text += child.text
            if css_text.strip():
                try:
                    self.rules.extend(CSSParser(css_text).parse())
                except Exception as e:
                    print(f"Error parsing inline style: {e}")

        # Load external stylesheets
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
            self.rules.extend(
                CSSParser(body.decode("utf8", "replace")).parse()
            )

        # Load images
        images = [
            node
            for node in tree_to_list(self.nodes, [])
            if isinstance(node, Element) and node.tag == "img"
        ]
        for img in images:
            try:
                src = img.attributes.get("src", "")
                image_url = url.resolve(src)
                assert self.allowed_request(image_url), (
                    "Blocked load of " + str(image_url) + " due to CSP"
                )
                header, body = image_url.request(url)
                img.encoded_data = body
                data = skia.Data.MakeWithoutCopy(body)
                img.image = skia.Image.MakeFromEncoded(data)
                assert (
                    img.image
                ), "Failed to recognize image format for " + str(image_url)
            except Exception as e:
                print("Image", img.attributes.get("src", ""), "crashed", e)
                img.image = BROKEN_IMAGE

        # Load iframes
        iframes = [
            node
            for node in tree_to_list(self.nodes, [])
            if isinstance(node, Element)
            and node.tag == "iframe"
            and "src" in node.attributes
        ]
        for iframe in iframes:
            document_url = url.resolve(iframe.attributes["src"])
            if not self.allowed_request(document_url):
                print("Blocked iframe", document_url, "due to CSP")
                iframe.frame = None
                continue
            iframe.frame = Frame(self.tab, self, iframe)
            task = Task(iframe.frame.load, document_url)
            self.tab.task_runner.schedule_task(task)

        self.set_needs_render()
        self.loaded = True

    def render(self):
        """Render the frame (style, layout)."""
        if self.needs_style:
            if self.tab.dark_mode:
                INHERITED_PROPERTIES["color"] = "white"
            else:
                INHERITED_PROPERTIES["color"] = "black"
            style(self.nodes, sorted(self.rules, key=cascade_priority), self)
            self.needs_layout = True
            self.needs_style = False

        if self.needs_layout:
            self.document = DocumentLayout(self.nodes, self)
            self.document.layout(self.frame_width, self.tab.zoom)
            self.tab.needs_accessibility = True
            self.needs_paint = True
            self.needs_layout = False

            # Scroll to fragment if present in URL
            if self.url.fragment:
                self.scroll_to_fragment(self.url.fragment)

        clamped_scroll = self.clamp_scroll(self.scroll)
        if clamped_scroll != self.scroll:
            self.scroll_changed_in_frame = True
        self.scroll = clamped_scroll

    def advance_tab(self):
        """Advance focus to next focusable element."""
        focusable_nodes = [
            node
            for node in tree_to_list(self.nodes, [])
            if isinstance(node, Element)
            and is_focusable(node)
            and get_tabindex(node) >= 0
        ]
        focusable_nodes.sort(key=get_tabindex)

        if self.tab.focus in focusable_nodes:
            idx = focusable_nodes.index(self.tab.focus) + 1
        else:
            idx = 0

        if idx < len(focusable_nodes):
            self.focus_element(focusable_nodes[idx])
            self.tab.browser.focus_content()
        else:
            self.focus_element(None)
            self.tab.browser.focus_addressbar()
        self.set_needs_render()

    def focus_element(self, node):
        """Focus an element."""
        if node and node != self.tab.focus:
            self.needs_focus_scroll = True
        if self.tab.focus:
            self.tab.focus.is_focused = False
        if self.tab.focused_frame and self.tab.focused_frame != self:
            self.tab.focused_frame.set_needs_render()
        self.tab.focus = node
        self.tab.focused_frame = self
        if node:
            node.is_focused = True
        self.set_needs_render()

    def activate_element(self, elt):
        """Activate an element (click, enter)."""
        if elt.tag == "input":
            elt.attributes["value"] = ""
            self.set_needs_render()
        elif elt.tag == "a" and "href" in elt.attributes:
            href = elt.attributes["href"]
            # Handle fragment-only links (same page navigation)
            if href.startswith("#"):
                fragment = href[1:]  # Remove the #
                self.scroll_to_fragment(fragment)
                self.set_needs_render()
            else:
                url = self.url.resolve(href)
                # For root frame, use browser navigation
                # For iframe, load directly into frame
                if self.parent_frame is None:
                    # This is the root frame, navigate the whole tab
                    self.tab.browser.schedule_load(url)
                else:
                    # This is an iframe, load within the frame
                    self.load(url)
        elif elt.tag == "button":
            while elt:
                if elt.tag == "form" and "action" in elt.attributes:
                    self.submit_form(elt)
                    return
                elt = elt.parent

    def submit_form(self, elt):
        """Submit a form."""
        if self.js.dispatch_event("submit", elt, self.window_id):
            return
        inputs = [
            node
            for node in tree_to_list(elt, [])
            if isinstance(node, Element)
            and node.tag == "input"
            and "name" in node.attributes
        ]

        body = ""
        for input in inputs:
            name = input.attributes["name"]
            value = input.attributes.get("value", "")
            name = urllib.parse.quote(name)
            value = urllib.parse.quote(value)
            body += "&" + name + "=" + value
        body = body[1:]

        url = self.url.resolve(elt.attributes["action"])
        # For root frame, use browser navigation
        # For iframe, load directly into frame
        if self.parent_frame is None:
            # This is the root frame, navigate the whole tab
            self.tab.browser.schedule_load(url, body)
        else:
            # This is an iframe, load within the frame
            self.load(url, body)

    def keypress(self, char):
        """Handle a keypress."""
        if self.tab.focus and self.tab.focus.tag == "input":
            if not "value" in self.tab.focus.attributes:
                self.activate_element(self.tab.focus)
            if self.js.dispatch_event(
                "keydown", self.tab.focus, self.window_id
            ):
                return
            self.tab.focus.attributes["value"] += char
            self.set_needs_render()

    def backspace(self):
        """Handle backspace key in input field."""
        if self.tab.focus and self.tab.focus.tag == "input":
            if "value" in self.tab.focus.attributes:
                current_value = self.tab.focus.attributes["value"]
                if current_value:
                    self.tab.focus.attributes["value"] = current_value[:-1]
                    self.set_needs_render()

    def scrolldown(self):
        """Scroll down."""
        self.scroll = self.clamp_scroll(self.scroll + SCROLL_STEP)
        self.scroll_changed_in_frame = True

    def scrollup(self):
        """Scroll up."""
        self.scroll = self.clamp_scroll(self.scroll - SCROLL_STEP)
        self.scroll_changed_in_frame = True

    def scroll_to(self, elt):
        """Scroll to an element."""
        assert not (self.needs_style or self.needs_layout)
        objs = [
            obj
            for obj in tree_to_list(self.document, [])
            if obj.node == self.tab.focus
        ]
        if not objs:
            return
        obj = objs[0]

        if self.scroll < obj.y < self.scroll + self.frame_height:
            return
        new_scroll = obj.y - SCROLL_STEP
        self.scroll = self.clamp_scroll(new_scroll)
        self.scroll_changed_in_frame = True
        self.tab.set_needs_paint()

    def click(self, x, y):
        """Handle a click."""
        self.focus_element(None)
        y += self.scroll
        loc_rect = skia.Rect.MakeXYWH(x, y, 1, 1)
        objs = [
            obj
            for obj in tree_to_list(self.document, [])
            if absolute_bounds_for_obj(obj).intersects(loc_rect)
        ]
        if not objs:
            return
        elt = objs[-1].node
        if elt and self.js.dispatch_event("click", elt, self.window_id):
            return
        while elt:
            if isinstance(elt, Text):
                pass
            elif elt.tag == "iframe":
                abs_bounds = absolute_bounds_for_obj(elt.layout_object)
                border = dpx(1, elt.layout_object.zoom)
                new_x = x - abs_bounds.left() - border
                new_y = y - abs_bounds.top() - border
                elt.frame.click(new_x, new_y)
                return
            elif is_focusable(elt):
                self.focus_element(elt)
                self.activate_element(elt)
                self.set_needs_render()
                return
            elt = elt.parent

    def clamp_scroll(self, scroll):
        """Clamp scroll to valid range."""
        height = math.ceil(self.document.height + 2 * VSTEP)
        maxscroll = height - self.frame_height
        return max(0, min(scroll, maxscroll))

    def scroll_to_fragment(self, fragment):
        """Scroll to an element with the given ID.

        Args:
            fragment: Element ID to scroll to
        """
        # Find element with matching id attribute
        target_element = None
        for node in tree_to_list(self.nodes, []):
            if (
                isinstance(node, Element)
                and node.attributes.get("id") == fragment
            ):
                target_element = node
                break

        if not target_element or not hasattr(target_element, "layout_object"):
            return

        # Get the layout object position
        obj = target_element.layout_object
        if obj:
            # Scroll so the element is at the top of the viewport
            self.scroll = self.clamp_scroll(obj.y)
            self.scroll_changed_in_frame = True

    def get_title(self):
        """Extract page title from DOM.

        Returns:
            str: Page title or empty string if not found
        """
        if not self.nodes:
            return ""

        # Find <title> element in the DOM
        for node in tree_to_list(self.nodes, []):
            if isinstance(node, Element) and node.tag == "title":
                # Get text content of title element
                title_text = ""
                for child in tree_to_list(node, []):
                    if isinstance(child, Text):
                        title_text += child.text
                return title_text.strip()

        return ""
