"""
JavaScript execution context.
"""

import dukpy
import threading
import importlib.resources
from ..dom.parser import HTMLParser
from ..dom.tree import tree_to_list
from ..css.parser import CSSParser
from ..tasks_threading.tasks import Task


# JavaScript constants
SETTIMEOUT_JS = "window.__runSetTimeout(dukpy.handle)"
XHR_ONLOAD_JS = "window.__runXHROnload(dukpy.out, dukpy.handle)"
EVENT_DISPATCH_JS = "window.__runHandlers(dukpy.type, dukpy.handle)"
POST_MESSAGE_DISPATCH_JS = (
    "window.dispatchEvent(new MessageEvent('message', {data: dukpy.data}))"
)

# Load runtime JavaScript
try:
    with importlib.resources.open_text(
        "standalone_browser.assets", "runtime.js"
    ) as f:
        RUNTIME_JS = f.read()
except:
    # Fallback if resources don't work
    import os

    runtime_path = os.path.join(
        os.path.dirname(__file__), "..", "assets", "runtime.js"
    )
    with open(runtime_path, "r") as f:
        RUNTIME_JS = f.read()


class JSContext:
    """JavaScript execution context for a tab."""

    def __init__(self, tab, origin):
        self.tab = tab
        self.origin = origin
        self.discarded = False

        self.interp = dukpy.JSInterpreter()
        self.interp.export_function("log", print)
        self.interp.export_function("querySelectorAll", self.querySelectorAll)
        self.interp.export_function("getElementById", self.getElementById)
        self.interp.export_function("getAttribute", self.getAttribute)
        self.interp.export_function("setAttribute", self.setAttribute)
        self.interp.export_function("innerHTML_set", self.innerHTML_set)
        self.interp.export_function("style_set", self.style_set)
        self.interp.export_function(
            "XMLHttpRequest_send", self.XMLHttpRequest_send
        )
        self.interp.export_function("setTimeout", self.setTimeout)
        self.interp.export_function(
            "requestAnimationFrame", self.requestAnimationFrame
        )
        self.interp.export_function("parent", self.parent)
        self.interp.export_function("postMessage", self.postMessage)
        self.interp.export_function("js_alert", self.js_alert)
        self.interp.export_function("js_confirm", self.js_confirm)
        self.interp.export_function("getCookie", self.getCookie)
        self.interp.export_function("setCookie", self.setCookie)
        self.interp.export_function("getTextContent", self.getTextContent)
        self.interp.export_function("setTextContent", self.setTextContent)

        self.node_to_handle = {}
        self.handle_to_node = {}

        # Define Window constructor and global WINDOWS registry
        self.interp.evaljs(
            "function Window(id) { this._id = id; this.handle = id; };"
        )
        self.interp.evaljs("WINDOWS = {}")

    def add_window(self, frame):
        """Add a window object for a frame."""
        code = "var window_{} = new Window({});".format(
            frame.window_id, frame.window_id
        )
        self.interp.evaljs(code)

        self.tab.browser.measure.time("script-runtime")
        self.interp.evaljs(self.wrap(RUNTIME_JS, frame.window_id))
        self.tab.browser.measure.stop("script-runtime")

        self.interp.evaljs(
            "WINDOWS[{}] = window_{};".format(
                frame.window_id, frame.window_id
            )
        )

    def wrap(self, script, window_id):
        """Wrap script in window context."""
        # Set window and expose common globals like document, alert, etc.
        # Don't wrap in a function - let function definitions be global
        return """window = window_{}; 
document = window.document; 
alert = window.alert; 
confirm = window.confirm;
console = window.console;
setTimeout = window.setTimeout;
setInterval = window.setInterval;
clearTimeout = window.clearTimeout;
clearInterval = window.clearInterval;
requestAnimationFrame = window.requestAnimationFrame;
{}""".format(
            window_id, script
        )

    def throw_if_cross_origin(self, frame):
        """Throw if accessing cross-origin frame."""
        if frame.url.origin() != self.origin:
            raise Exception("Cross-origin access blocked")

    def run(self, script, code, window_id):
        """Execute JavaScript code."""
        try:
            code = self.wrap(code, window_id)
            self.tab.browser.measure.time("script-load")
            self.interp.evaljs(code)
            self.tab.browser.measure.stop("script-load")
        except dukpy.JSRuntimeError as e:
            self.tab.browser.measure.stop("script-load")
            print("Script", script, "crashed", e)

    def get_handle(self, elt):
        """Get a handle for a DOM element."""
        if elt not in self.node_to_handle:
            handle = len(self.node_to_handle)
            self.node_to_handle[elt] = handle
            self.handle_to_node[handle] = elt
        else:
            handle = self.node_to_handle[elt]
        return handle

    def querySelectorAll(self, selector_text, window_id=None):
        """Query selector implementation for JavaScript."""
        if window_id is None:
            # Old single-window API for backwards compatibility
            selector = CSSParser(selector_text).selector()
            nodes = [
                node
                for node in tree_to_list(self.tab.nodes, [])
                if selector.matches(node)
            ]
        else:
            frame = self.tab.window_id_to_frame[window_id]
            self.throw_if_cross_origin(frame)
            selector = CSSParser(selector_text).selector()
            nodes = [
                node
                for node in tree_to_list(frame.nodes, [])
                if selector.matches(node)
            ]
        return [self.get_handle(node) for node in nodes]

    def getElementById(self, element_id, window_id=None):
        """Get element by ID for JavaScript."""
        from ..dom.nodes import Element

        if window_id is None:
            nodes = tree_to_list(self.tab.nodes, [])
        else:
            frame = self.tab.window_id_to_frame[window_id]
            self.throw_if_cross_origin(frame)
            nodes = tree_to_list(frame.nodes, [])

        for node in nodes:
            if (
                isinstance(node, Element)
                and node.attributes.get("id") == element_id
            ):
                return self.get_handle(node)
        return None

    def js_alert(self, message):
        """Show an alert dialog."""
        import tkinter as tk
        from tkinter import messagebox

        # Create a temporary root window (hidden)
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo("Alert", str(message))
        root.destroy()

    def js_confirm(self, message):
        """Show a confirm dialog."""
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        result = messagebox.askyesno("Confirm", str(message))
        root.destroy()
        return result

    def getCookie(self, window_id):
        """Get cookies for the current page."""
        frame = self.tab.window_id_to_frame[window_id]
        host = frame.url.host
        path = frame.url.path or "/"

        # For file:// URLs, use "localhost" as host
        if not host or frame.url.scheme == "file":
            host = "localhost"

        # Get cookies from database
        cookies = self.tab.browser.db.get_cookies(host, path)

        # Format as cookie string
        cookie_pairs = []
        for row in cookies:
            # Handle sqlite3.Row objects
            name = row["name"] if hasattr(row, "keys") else row[0]
            value = row["value"] if hasattr(row, "keys") else row[1]
            cookie_pairs.append(f"{name}={value}")
        return "; ".join(cookie_pairs)

    def setCookie(self, cookie_string, window_id):
        """Set a cookie from JavaScript."""
        frame = self.tab.window_id_to_frame[window_id]
        host = frame.url.host

        # For file:// URLs, use "localhost" as host
        if not host or frame.url.scheme == "file":
            host = "localhost"

        print(f"[COOKIE] setCookie called: {cookie_string}")
        print(f"[COOKIE] Host: {host}")

        # Parse cookie string (format: "name=value; expires=...; path=...")
        parts = cookie_string.split(";")
        if not parts:
            return

        # First part is name=value
        name_value = parts[0].strip()
        if "=" not in name_value:
            return

        name, value = name_value.split("=", 1)
        name = name.strip()
        value = value.strip()

        # Parse optional attributes
        expires = None
        path = "/"
        secure = False

        for part in parts[1:]:
            part = part.strip()
            if part.lower().startswith("expires="):
                expires = part[8:].strip()
            elif part.lower().startswith("path="):
                path = part[5:].strip()
            elif part.lower() == "secure":
                secure = True

        print(
            f"[COOKIE] Parsed: name={name}, value={value}, path={path}, expires={expires}"
        )

        # Check if this is a delete (expires in past)
        if expires and "1970" in expires:
            # Delete the cookie
            print(f"[COOKIE] Deleting cookie: {name}")
            cursor = self.tab.browser.db.conn.cursor()
            cursor.execute(
                "DELETE FROM cookies WHERE host = ? AND path = ? AND name = ?",
                (host, path, name),
            )
            self.tab.browser.db.conn.commit()
        else:
            # Save the cookie
            print(f"[COOKIE] Saving cookie: {name}={value}")
            self.tab.browser.db.save_cookie(
                host, path, name, value, expires, secure
            )

    def getTextContent(self, handle):
        """Get text content of an element."""
        from ..dom.nodes import Text

        elt = self.handle_to_node[handle]

        # Collect all text from this element and descendants
        text_parts = []

        def collect_text(node):
            if isinstance(node, Text):
                text_parts.append(node.text)
            elif hasattr(node, "children"):
                for child in node.children:
                    collect_text(child)

        collect_text(elt)
        return "".join(text_parts)

    def setTextContent(self, handle, text, window_id):
        """Set text content of an element."""
        from ..dom.nodes import Text

        frame = self.tab.window_id_to_frame[window_id]
        self.throw_if_cross_origin(frame)
        elt = self.handle_to_node[handle]

        # Clear existing children and add new text node
        elt.children = [Text(text, elt)]
        self.tab.set_needs_render_all_frames()

    def getAttribute(self, handle, attr):
        """Get attribute value for a DOM element."""
        elt = self.handle_to_node[handle]
        attr = elt.attributes.get(attr, None)
        return attr if attr else ""

    def setAttribute(self, handle, attr, value, window_id):
        """Set attribute value for a DOM element."""
        frame = self.tab.window_id_to_frame[window_id]
        self.throw_if_cross_origin(frame)
        elt = self.handle_to_node[handle]
        elt.attributes[attr] = value
        self.tab.set_needs_render_all_frames()

    def parent(self, window_id):
        """Get parent window ID."""
        parent_frame = self.tab.window_id_to_frame[window_id].parent_frame
        if not parent_frame:
            return None
        return parent_frame.window_id

    def postMessage(self, target_window_id, message, origin):
        """Post message to another window."""
        task = Task(self.tab.post_message, message, target_window_id)
        self.tab.task_runner.schedule_task(task)

    def dispatch_event(self, type, elt, window_id):
        """Dispatch a DOM event."""
        # Ensure element is in handle map
        handle = self.get_handle(elt)

        # First, check for on<type> attribute handler (e.g., onclick)
        from ..dom.nodes import Element

        if isinstance(elt, Element):
            attr_name = "on" + type
            handler = elt.attributes.get(attr_name, "")
            if handler:
                try:
                    # Execute handler in window context
                    handler_code = self.wrap(handler, window_id)
                    self.interp.evaljs(handler_code)
                except Exception as e:
                    import traceback

                    traceback.print_exc()

        # Then dispatch to event listeners
        code = self.wrap(EVENT_DISPATCH_JS, window_id)
        try:
            do_default = self.interp.evaljs(code, type=type, handle=handle)
            return not do_default
        except Exception as e:
            import traceback

            traceback.print_exc()
            return False

    def dispatch_post_message(self, message, window_id):
        """Dispatch a postMessage event."""
        self.interp.evaljs(
            self.wrap(POST_MESSAGE_DISPATCH_JS, window_id), data=message
        )

    def dispatch_RAF(self, window_id):
        """Dispatch requestAnimationFrame callbacks."""
        code = self.wrap("window.__runRAFHandlers()", window_id)
        self.interp.evaljs(code)

    def innerHTML_set(self, handle, s, window_id=None):
        """Set innerHTML for a DOM element."""
        if window_id is not None:
            frame = self.tab.window_id_to_frame[window_id]
            self.throw_if_cross_origin(frame)
        else:
            # Old single-window API
            frame = None

        doc = HTMLParser("<html><body>" + s + "</body></html>").parse()
        new_nodes = doc.children[0].children
        elt = self.handle_to_node[handle]
        elt.children = new_nodes
        for child in elt.children:
            child.parent = elt

        if frame:
            frame.set_needs_render()
        else:
            self.tab.set_needs_render()

    def style_set(self, handle, s, window_id=None):
        """Set style attribute for a DOM element."""
        if window_id is not None:
            frame = self.tab.window_id_to_frame[window_id]
            self.throw_if_cross_origin(frame)
        else:
            frame = None

        elt = self.handle_to_node[handle]
        elt.attributes["style"] = s

        if frame:
            frame.set_needs_render()
        else:
            self.tab.set_needs_render()

    def dispatch_settimeout(self, handle, window_id=None):
        """Dispatch a setTimeout callback."""
        if self.discarded:
            return
        self.tab.browser.measure.time("script-settimeout")
        if window_id is not None:
            self.interp.evaljs(
                self.wrap(SETTIMEOUT_JS, window_id), handle=handle
            )
        else:
            self.interp.evaljs(SETTIMEOUT_JS, handle=handle)
        self.tab.browser.measure.stop("script-settimeout")

    def setTimeout(self, handle, time, window_id=None):
        """setTimeout implementation for JavaScript."""

        def run_callback():
            if window_id is not None:
                task = Task(self.dispatch_settimeout, handle, window_id)
            else:
                task = Task(self.dispatch_settimeout, handle)
            self.tab.task_runner.schedule_task(task)

        threading.Timer(time / 1000.0, run_callback).start()

    def dispatch_xhr_onload(self, out, handle, window_id=None):
        """Dispatch an XHR onload callback."""
        if self.discarded:
            return
        self.tab.browser.measure.time("script-xhr")
        if window_id is not None:
            code = self.wrap(XHR_ONLOAD_JS, window_id)
            do_default = self.interp.evaljs(code, out=out, handle=handle)
        else:
            do_default = self.interp.evaljs(
                XHR_ONLOAD_JS, out=out, handle=handle
            )
        self.tab.browser.measure.stop("script-xhr")

    def XMLHttpRequest_send(
        self, method, url, body, isasync, handle, window_id=None
    ):
        """XMLHttpRequest.send implementation for JavaScript."""
        if window_id is not None:
            frame = self.tab.window_id_to_frame[window_id]
            full_url = frame.url.resolve(url)
            if not frame.allowed_request(full_url):
                raise Exception("Cross-origin XHR blocked by CSP")
            if full_url.origin() != frame.url.origin():
                raise Exception("Cross-origin XHR request not allowed")
            request_url = frame.url
        else:
            # Old single-window API
            full_url = self.tab.url.resolve(url)
            if not self.tab.allowed_request(full_url):
                raise Exception("Cross-origin XHR blocked by CSP")
            if full_url.origin() != self.tab.url.origin():
                raise Exception("Cross-origin XHR request not allowed")
            request_url = self.tab.url

        def run_load():
            headers, response = full_url.request(request_url, body)
            response = response.decode("utf8", "replace")
            if window_id is not None:
                task = Task(
                    self.dispatch_xhr_onload, response, handle, window_id
                )
            else:
                task = Task(self.dispatch_xhr_onload, response, handle)
            self.tab.task_runner.schedule_task(task)
            if not isasync:
                return response

        if not isasync:
            return run_load()
        else:
            threading.Thread(target=run_load).start()

    def requestAnimationFrame(self):
        """requestAnimationFrame implementation for JavaScript."""
        self.tab.browser.set_needs_animation_frame(self.tab)
