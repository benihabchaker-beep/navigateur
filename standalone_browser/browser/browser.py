"""Browser main class and event loop.

This module implements the main Browser class which manages windows, tabs,
rendering surfaces, and the event loop.
"""

import ctypes
import math
import sys
import threading
import time

import sdl2
import skia
import OpenGL.GL

from ..utils.config import WIDTH, HEIGHT, SCROLL_STEP, REFRESH_RATE_SEC
from ..utils.measure import MeasureTime
from ..dom.tree import tree_to_list
from ..graphics.commands import DrawCompositedLayer
from ..graphics.compositing import (
    CompositedLayer,
    add_parent_pointers,
    local_to_absolute,
)
from ..graphics.effects import Blend
from ..graphics.commands import PaintCommand
from ..tasks_threading.tasks import Task
from ..accessibility.tree import speak_text
from ..storage.database import BrowserDatabase
from .chrome import Chrome
from .tab import Tab


class Browser:
    """Main browser window with tabs and rendering."""

    def __init__(self):
        """Initialize the browser."""
        # Get display size for fullscreen
        display_mode = sdl2.SDL_DisplayMode()
        result = sdl2.SDL_GetCurrentDisplayMode(0, ctypes.byref(display_mode))

        # Fallback to reasonable defaults if display query fails
        if result != 0 or display_mode.w <= 0 or display_mode.h <= 0:
            print(
                f"Warning: SDL_GetCurrentDisplayMode failed or returned invalid dimensions (result={result}, w={display_mode.w}, h={display_mode.h})"
            )
            print("Falling back to 1024x768 window")
            screen_width = 1024
            screen_height = 768
        else:
            screen_width = display_mode.w
            screen_height = display_mode.h

        # Store window dimensions (can change on resize)
        self.window_width = screen_width
        self.window_height = screen_height

        # Initialize chrome after window_width is set
        self.chrome = Chrome(self)

        print(
            f"Creating window with dimensions: {self.window_width}x{self.window_height}"
        )

        # Create SDL window - fullscreen and resizable
        # NOTE: Using USE_GPU=False for simplicity in standalone version
        self.sdl_window = sdl2.SDL_CreateWindow(
            b"Browser",
            sdl2.SDL_WINDOWPOS_CENTERED,
            sdl2.SDL_WINDOWPOS_CENTERED,
            screen_width,
            screen_height,
            sdl2.SDL_WINDOW_SHOWN
            | sdl2.SDL_WINDOW_RESIZABLE
            | sdl2.SDL_WINDOW_MAXIMIZED,
        )

        # Enable text input for address bar
        sdl2.SDL_StartTextInput()

        self.root_surface = skia.Surface.MakeRaster(
            skia.ImageInfo.Make(
                self.window_width,
                self.window_height,
                ct=skia.kRGBA_8888_ColorType,
                at=skia.kUnpremul_AlphaType,
            )
        )
        self.chrome_surface = skia.Surface.MakeRaster(
            skia.ImageInfo.Make(
                self.window_width,
                self.window_height,  # Full window height to allow menu to extend
                ct=skia.kRGBA_8888_ColorType,
                at=skia.kUnpremul_AlphaType,
            )
        )
        self.skia_context = None

        # Tab management
        self.tabs = []
        self.active_tab = None
        self.focus = None
        self.address_bar = ""

        # Thread synchronization
        self.lock = threading.Lock()
        threading.current_thread().name = "Browser thread"

        # Active tab state (synced from tab)
        self.active_tab_url = None
        self.active_tab_scroll = 0

        # Performance measurement
        self.measure = MeasureTime()

        # SDL byte order for pixel format
        if sdl2.SDL_BYTEORDER == sdl2.SDL_BIG_ENDIAN:
            self.RED_MASK = 0xFF000000
            self.GREEN_MASK = 0x00FF0000
            self.BLUE_MASK = 0x0000FF00
            self.ALPHA_MASK = 0x000000FF
        else:
            self.RED_MASK = 0x000000FF
            self.GREEN_MASK = 0x0000FF00
            self.BLUE_MASK = 0x00FF0000
            self.ALPHA_MASK = 0xFF000000

        # Animation state
        self.animation_timer = None
        self.needs_animation_frame = False

        # Rendering pipeline flags
        self.needs_composite = False
        self.needs_raster = False
        self.needs_draw = False
        self.needs_accessibility = False

        # Rendering state
        self.active_tab_height = 0
        self.active_tab_display_list = None
        self.composited_updates = None  # None triggers initial composite
        self.composited_layers = []
        self.draw_list = []

        # UI state
        self.muted = True
        self.dark_mode = False

        # Accessibility state
        self.accessibility_is_on = False
        self.has_spoken_document = False
        self.pending_hover = None
        self.hovered_a11y_node = None
        self.focus_a11y_node = None
        self.needs_speak_hovered_node = False
        self.tab_focus = None
        self.last_tab_focus = None
        self.active_alerts = []
        self.spoken_alerts = []
        self.accessibility_tree = None

        # Visited links tracking
        self.visited_links = set()

        # Loading state for cursor
        self.is_loading = False

        # Database for history, bookmarks, cookies
        self.db = BrowserDatabase()

        # Browser settings
        self.javascript_enabled = True
        self.cookies_enabled = True

        # Menu state
        self.show_menu = False

        # Scrollbar dragging state
        self.scrollbar_dragging = False

    def commit(self, tab, data):
        """Receive committed data from a tab.

        Args:
            tab: Tab that is committing
            data: CommitData with rendering information
        """
        self.lock.acquire(blocking=True)
        if tab == self.active_tab:
            # Check if this is a new page (URL changed or no display list yet)
            is_new_page = (
                self.active_tab_display_list is None
                or self.active_tab_url != data.url
            )

            self.active_tab_url = data.url
            if data.scroll is not None:
                self.active_tab_scroll = data.scroll
            elif is_new_page:
                # Reset scroll to top for new page
                self.active_tab_scroll = 0
            self.active_tab_height = data.height
            display_list_changed = False
            if data.display_list:
                display_list_changed = (
                    self.active_tab_display_list != data.display_list
                )
                self.active_tab_display_list = data.display_list
            self.animation_timer = None
            self.composited_updates = data.composited_updates
            self.accessibility_tree = data.accessibility_tree
            if self.accessibility_tree:
                self.set_needs_accessibility()
            self.tab_focus = data.focus
            if (
                self.composited_updates is None
                or is_new_page
                or display_list_changed
            ):
                self.composited_updates = {}
                self.set_needs_composite()
                # For new pages, ensure rendering happens immediately
                self.needs_animation_frame = True
            else:
                self.set_needs_draw()

            # Reset loading cursor when page is committed
            if self.is_loading:
                self.is_loading = False
                sdl2.SDL_SetCursor(
                    sdl2.SDL_CreateSystemCursor(sdl2.SDL_SYSTEM_CURSOR_ARROW)
                )

            # Add to history if this is a new page
            if (
                is_new_page
                and data.url
                and str(data.url).startswith(("http://", "https://"))
            ):
                try:
                    title = tab.title if hasattr(tab, "title") else None
                    self.db.add_history(str(data.url), title)
                except Exception as e:
                    print(f"Failed to add history: {e}")

            # Update window title
            if hasattr(tab, "title") and tab.title:
                self.set_window_title(tab.title)

            # Update address bar to show current URL (when not editing)
            if self.chrome.focus != "address bar" and data.url:
                self.chrome.address_bar = str(data.url)
        self.lock.release()

    def set_needs_composite(self):
        """Mark that compositing is needed."""
        self.needs_composite = True
        self.needs_raster = True
        self.needs_draw = True

    def set_needs_raster(self):
        """Mark that raster is needed."""
        self.needs_raster = True
        self.needs_draw = True

    def set_needs_draw(self):
        """Mark that draw is needed."""
        self.needs_draw = True

    def set_needs_animation_frame(self, tab):
        """Mark that an animation frame is needed.

        Args:
            tab: Tab requesting animation frame
        """
        if tab == self.active_tab:
            self.needs_animation_frame = True

    def set_needs_accessibility(self):
        """Mark that accessibility update is needed."""
        if not self.accessibility_is_on:
            return
        self.needs_accessibility = True
        self.needs_draw = True

        self.active_tab_height = 0
        for layer in self.composited_layers:
            self.active_tab_height = max(
                self.active_tab_height, layer.absolute_bounds().bottom()
            )

    def composite(self):
        """Composite the display list into layers."""
        self.composited_layers = []

        if not self.active_tab_display_list:
            return

        add_parent_pointers(self.active_tab_display_list)
        all_commands = []
        for cmd in self.active_tab_display_list:
            all_commands = tree_to_list(cmd, all_commands)

        non_composited_commands = [
            cmd
            for cmd in all_commands
            if isinstance(cmd, PaintCommand) or not cmd.needs_compositing
            if not cmd.parent or cmd.parent.needs_compositing
        ]

        for cmd in non_composited_commands:
            did_break = False
            for layer in reversed(self.composited_layers):
                if layer.can_merge(cmd):
                    layer.add(cmd)
                    did_break = True
                    break
                elif skia.Rect.Intersects(
                    layer.absolute_bounds(), local_to_absolute(cmd, cmd.rect)
                ):
                    layer = CompositedLayer(self.skia_context, cmd)
                    self.composited_layers.append(layer)
                    did_break = True
                    break
            if not did_break:
                layer = CompositedLayer(self.skia_context, cmd)
                self.composited_layers.append(layer)

        self.active_tab_height = 0
        for layer in self.composited_layers:
            self.active_tab_height = max(
                self.active_tab_height, layer.absolute_bounds().bottom()
            )

        # Scrollbar will be drawn in chrome paint() method

    def get_scrollbar_rects(self):
        """Calculate scrollbar rectangles.

        Returns:
            Tuple of (track_rect, thumb_rect) or (None, None) if no scrollbar needed
        """
        # Calculate visible height
        visible_height = self.window_height - self.chrome.bottom

        # Only show scrollbar if content is scrollable
        if self.active_tab_height <= visible_height:
            return None, None

        # Scrollbar dimensions
        sb_width = 8
        sb_padding = 2
        sb_x = self.window_width - sb_width - sb_padding

        # Calculate scrollbar position and size
        total_height = self.active_tab_height

        # Scrollbar track height (full visible area)
        track_height = visible_height

        # Scrollbar thumb size (proportional to visible/total ratio)
        thumb_ratio = visible_height / total_height if total_height > 0 else 1
        thumb_height = max(20, track_height * thumb_ratio)

        # Scrollbar thumb position (proportional to scroll position)
        max_scroll = total_height - visible_height
        scroll_ratio = (
            self.active_tab_scroll / max_scroll if max_scroll > 0 else 0
        )
        thumb_y = scroll_ratio * (track_height - thumb_height)

        # Create rectangles (not DrawRect commands)
        track_rect = skia.Rect.MakeXYWH(
            sb_x, self.chrome.bottom, sb_width, track_height
        )
        thumb_rect = skia.Rect.MakeXYWH(
            sb_x + 1,
            self.chrome.bottom + thumb_y + 1,
            sb_width - 2,
            thumb_height - 2,
        )

        return track_rect, thumb_rect

    def get_latest(self, effect):
        """Get the latest version of an effect.

        Args:
            effect: Visual effect to check

        Returns:
            Latest version of the effect
        """
        node = effect.node
        if not self.composited_updates or node not in self.composited_updates:
            return effect
        if not isinstance(effect, Blend):
            return effect
        return self.composited_updates[node]

    def paint_draw_list(self):
        """Paint the draw list from composited layers."""
        new_effects = {}
        self.draw_list = []
        for composited_layer in self.composited_layers:
            current_effect = DrawCompositedLayer(composited_layer)
            if not composited_layer.display_items:
                continue
            parent = composited_layer.display_items[0].parent
            while parent:
                new_parent = self.get_latest(parent)
                if new_parent in new_effects:
                    new_effects[new_parent].children.append(current_effect)
                    break
                else:
                    current_effect = new_parent.clone(current_effect)
                    new_effects[new_parent] = current_effect
                    parent = parent.parent
            if not parent:
                self.draw_list.append(current_effect)

        # Handle accessibility hover
        if self.pending_hover:
            (x, y) = self.pending_hover
            y += self.active_tab_scroll
            a11y_node = self.accessibility_tree.hit_test(x, y)
            if a11y_node:
                if (
                    not self.hovered_a11y_node
                    or a11y_node.node != self.hovered_a11y_node.node
                ):
                    self.needs_speak_hovered_node = True
                self.hovered_a11y_node = a11y_node
        self.pending_hover = None

        # Draw outline for hovered accessibility node
        if self.hovered_a11y_node:
            from ..graphics.commands import DrawOutline

            for bound in self.hovered_a11y_node.bounds:
                self.draw_list.append(
                    DrawOutline(
                        bound, "white" if self.dark_mode else "black", 2
                    )
                )

    def update_accessibility(self):
        """Update accessibility tree and speak changes."""
        if not self.accessibility_tree:
            return

        if not self.has_spoken_document:
            self.speak_document()
            self.has_spoken_document = True

        # Check for new alerts
        self.active_alerts = [
            node
            for node in tree_to_list(self.accessibility_tree, [])
            if node.role == "alert"
        ]

        for alert in self.active_alerts:
            if alert not in self.spoken_alerts:
                self.speak_node(alert, "New alert")
                self.spoken_alerts.append(alert)

        # Update spoken alerts list
        new_spoken_alerts = []
        for old_node in self.spoken_alerts:
            new_nodes = [
                node
                for node in tree_to_list(self.accessibility_tree, [])
                if node.node == old_node.node and node.role == "alert"
            ]
            if new_nodes:
                new_spoken_alerts.append(new_nodes[0])
        self.spoken_alerts = new_spoken_alerts

        # Speak focused element if changed
        if self.tab_focus and self.tab_focus != self.last_tab_focus:
            nodes = [
                node
                for node in tree_to_list(self.accessibility_tree, [])
                if node.node == self.tab_focus
            ]
            if nodes:
                self.focus_a11y_node = nodes[0]
                self.speak_node(self.focus_a11y_node, "element focused ")
            self.last_tab_focus = self.tab_focus

        if self.needs_speak_hovered_node:
            self.speak_node(self.hovered_a11y_node, "Hit test ")
        self.needs_speak_hovered_node = False

    def composite_raster_and_draw(self):
        """Run the composite, raster, and draw pipeline."""
        self.lock.acquire(blocking=True)
        if (
            not self.needs_composite
            and (
                not self.composited_updates
                or len(self.composited_updates) == 0
            )
            and not self.needs_raster
            and not self.needs_draw
            and not self.needs_accessibility
        ):
            self.lock.release()
            return

        self.measure.time("composite_raster_and_draw")
        start_time = time.time()
        if self.needs_composite:
            self.measure.time("composite")
            self.composite()
            self.measure.stop("composite")
        if self.needs_raster:
            self.measure.time("raster")
            self.raster_chrome()
            self.raster_tab()
            self.measure.stop("raster")

        if self.needs_draw:
            self.measure.time("draw")
            self.paint_draw_list()
            self.draw()
            self.measure.stop("draw")

        self.measure.stop("composite_raster_and_draw")

        if self.needs_accessibility:
            self.update_accessibility()

        self.needs_composite = False
        self.needs_raster = False
        self.needs_draw = False
        self.needs_accessibility = False

        self.lock.release()

    def raster_chrome(self):
        """Raster the chrome UI."""
        canvas = self.chrome_surface.getCanvas()
        # Clear with transparent so only chrome and menu are visible
        canvas.clear(skia.ColorTRANSPARENT)

        for cmd in self.chrome.paint():
            cmd.execute(canvas)

    def raster_tab(self):
        """Raster the active tab's composited layers."""
        for composited_layer in self.composited_layers:
            composited_layer.raster()

    def draw(self):
        """Draw the final image to the screen."""
        canvas = self.root_surface.getCanvas()
        if self.dark_mode:
            canvas.clear(skia.ColorBLACK)
        else:
            canvas.clear(skia.ColorWHITE)

        # Draw tab content first
        canvas.save()
        canvas.translate(0, self.chrome.bottom - self.active_tab_scroll)
        for item in self.draw_list:
            item.execute(canvas)
        canvas.restore()

        # Draw chrome LAST (on top) so menu appears above content
        # Don't clip the chrome rect to allow menu to extend below
        self.chrome_surface.draw(canvas, 0, 0)

        # This makes an image interface to the Skia surface, but
        # doesn't actually copy anything yet.
        skia_image = self.root_surface.makeImageSnapshot()
        skia_bytes = skia_image.tobytes()

        depth = 32  # Bits per pixel
        pitch = 4 * self.window_width  # Bytes per row
        sdl_surface = sdl2.SDL_CreateRGBSurfaceFrom(
            skia_bytes,
            self.window_width,
            self.window_height,
            depth,
            pitch,
            self.RED_MASK,
            self.GREEN_MASK,
            self.BLUE_MASK,
            self.ALPHA_MASK,
        )

        rect = sdl2.SDL_Rect(0, 0, self.window_width, self.window_height)
        window_surface = sdl2.SDL_GetWindowSurface(self.sdl_window)
        # SDL_BlitSurface is what actually does the copy.
        sdl2.SDL_BlitSurface(sdl_surface, rect, window_surface, rect)
        sdl2.SDL_UpdateWindowSurface(self.sdl_window)

    def schedule_animation_frame(self):
        """Schedule the next animation frame."""

        def callback():
            self.lock.acquire(blocking=True)
            scroll = self.active_tab_scroll
            active_tab = self.active_tab
            self.needs_animation_frame = False
            self.lock.release()
            task = Task(active_tab.run_animation_frame, scroll)
            active_tab.task_runner.schedule_task(task)

        self.lock.acquire(blocking=True)
        if self.needs_animation_frame and not self.animation_timer:
            # NOTE: Using threading.Timer preserves threading model
            self.animation_timer = threading.Timer(REFRESH_RATE_SEC, callback)
            self.animation_timer.start()
        self.lock.release()

    def add_scrollbar_to_layers(self):
        """Add scrollbar as a composited layer if needed."""
        visible_height = self.window_height - self.chrome.bottom

        # Only add scrollbar if content is scrollable
        if self.active_tab_height <= visible_height:
            return

        from ..graphics.commands import DrawRect
        from ..graphics.compositing import CompositedLayer

        # Scrollbar dimensions
        sb_width = 8
        sb_padding = 2
        sb_x = self.window_width - sb_width - sb_padding

        # Calculate scrollbar position and size
        total_height = self.active_tab_height

        # Scrollbar track height (full visible area)
        track_height = visible_height

        # Scrollbar thumb size (proportional to visible/total ratio)
        thumb_ratio = visible_height / total_height if total_height > 0 else 1
        thumb_height = max(20, track_height * thumb_ratio)

        # Scrollbar thumb position (proportional to scroll position)
        max_scroll = total_height - visible_height
        scroll_ratio = (
            self.active_tab_scroll / max_scroll if max_scroll > 0 else 0
        )
        thumb_y = scroll_ratio * (track_height - thumb_height)

        # Create scrollbar track
        track_color = "#333333" if self.dark_mode else "#CCCCCC"
        track_rect_bounds = skia.Rect.MakeXYWH(
            sb_x, 0, sb_width, track_height
        )
        track_rect = DrawRect(track_rect_bounds, track_color)
        track_rect.parent = None  # Top-level item, no parent

        # Create scrollbar thumb
        thumb_color = "#666666" if self.dark_mode else "#888888"
        thumb_rect_bounds = skia.Rect.MakeXYWH(
            sb_x + 1, thumb_y + 1, sb_width - 2, thumb_height - 2
        )
        thumb_rect = DrawRect(thumb_rect_bounds, thumb_color)
        thumb_rect.parent = None  # Top-level item, no parent

        # Add scrollbar as a composited layer
        scrollbar_layer = CompositedLayer(self.skia_context, track_rect)
        scrollbar_layer.add(thumb_rect)
        self.composited_layers.append(scrollbar_layer)

    def clamp_scroll(self, scroll):
        """Clamp scroll position.

        Args:
            scroll: Desired scroll position

        Returns:
            Clamped scroll position
        """
        height = self.active_tab_height
        maxscroll = height - (self.window_height - self.chrome.bottom)
        return max(0, min(scroll, maxscroll))

    def handle_down(self):
        """Handle down arrow key."""
        self.lock.acquire(blocking=True)
        if not self.active_tab_height:
            self.lock.release()
            return
        self.active_tab_scroll = self.clamp_scroll(
            self.active_tab_scroll + SCROLL_STEP
        )
        self.set_needs_draw()
        self.needs_animation_frame = True
        self.lock.release()

    def handle_up(self):
        """Handle up arrow key."""
        self.lock.acquire(blocking=True)
        if not self.active_tab_height:
            self.lock.release()
            return
        self.active_tab_scroll = self.clamp_scroll(
            self.active_tab_scroll - SCROLL_STEP
        )
        self.set_needs_draw()
        self.needs_animation_frame = True
        self.lock.release()

    def handle_mousewheel(self, event):
        """Handle mouse wheel scrolling."""
        self.lock.acquire(blocking=True)
        if not self.active_tab_height:
            self.lock.release()
            return

        # event.y is positive for scroll up, negative for scroll down
        scroll_amount = -event.y * SCROLL_STEP
        self.active_tab_scroll = self.clamp_scroll(
            self.active_tab_scroll + scroll_amount
        )
        self.set_needs_draw()
        self.needs_animation_frame = True
        self.lock.release()

    def handle_tab(self):
        """Handle Tab key."""
        self.focus = "content"
        self.chrome.blur()
        task = Task(self.active_tab.advance_tab)
        self.active_tab.task_runner.schedule_task(task)

    def focus_content(self):
        """Focus tab content."""
        self.lock.acquire(blocking=True)
        self.chrome.blur()
        self.focus = "content"
        self.lock.release()

    def focus_addressbar(self):
        """Focus address bar."""
        self.lock.acquire(blocking=True)
        self.focus = None
        self.chrome.focus_addressbar()
        text = "Address bar focused"
        if self.accessibility_is_on:
            print(text)
            if not self.muted:
                speak_text(text)
        self.set_needs_raster()
        self.lock.release()

    def clear_data(self):
        """Clear rendering data."""
        self.active_tab_scroll = 0
        self.active_tab_url = None
        self.display_list = []
        self.accessibility_tree = None
        self.composited_layers = []
        self.composited_updates = {}

    def set_active_tab(self, tab):
        """Set the active tab.

        Args:
            tab: Tab to activate
        """
        self.active_tab = tab
        task = Task(self.active_tab.set_dark_mode, self.dark_mode)
        self.active_tab.task_runner.schedule_task(task)
        task = Task(self.active_tab.set_needs_render)
        self.active_tab.task_runner.schedule_task(task)

        self.clear_data()

        # Trigger composite to update display immediately
        self.set_needs_composite()
        self.needs_animation_frame = True
        self.animation_timer = None

        # Update window title to match active tab
        self.set_window_title(tab.title)

        # Update address bar to show the new tab's URL
        if hasattr(tab, "root_frame") and hasattr(tab.root_frame, "url"):
            self.chrome.address_bar = str(tab.root_frame.url)
        else:
            self.chrome.address_bar = ""

    def go_back(self):
        """Go back in history."""
        task = Task(self.active_tab.go_back)
        self.active_tab.task_runner.schedule_task(task)
        self.clear_data()

    def cycle_tabs(self):
        """Cycle to next tab."""
        self.lock.acquire(blocking=True)
        active_idx = self.tabs.index(self.active_tab)
        new_active_idx = (active_idx + 1) % len(self.tabs)
        self.set_active_tab(self.tabs[new_active_idx])
        self.lock.release()

    def toggle_accessibility(self):
        """Toggle accessibility mode."""
        self.lock.acquire(blocking=True)
        self.accessibility_is_on = not self.accessibility_is_on
        self.set_needs_accessibility()
        self.lock.release()

    def speak_node(self, node, text):
        """Speak an accessibility node.

        Args:
            node: AccessibilityNode to speak
            text: Prefix text
        """
        text += node.text
        if text and node.children and node.children[0].role == "StaticText":
            text += " " + node.children[0].text

        if text:
            if not self.is_muted():
                speak_text(text)
            else:
                print(text)

    def speak_document(self):
        """Speak the entire document."""
        text = "Here are the document contents: "
        tree_list = tree_to_list(self.accessibility_tree, [])
        for accessibility_node in tree_list:
            new_text = accessibility_node.text
            if new_text:
                text += "\n" + new_text

        if not self.is_muted():
            speak_text(text)
        else:
            print(text)

    def toggle_mute(self):
        """Toggle mute."""
        self.lock.acquire(blocking=True)
        self.muted = not self.muted
        self.lock.release()

    def is_muted(self):
        """Check if muted.

        Returns:
            True if muted
        """
        return self.muted

    def toggle_dark_mode(self):
        """Toggle dark mode."""
        self.lock.acquire(blocking=True)
        self.dark_mode = not self.dark_mode
        task = Task(self.active_tab.set_dark_mode, self.dark_mode)
        self.active_tab.task_runner.schedule_task(task)
        self.lock.release()

    def show_history_dialog(self):
        """Show browsing history in a dialog."""
        import tkinter as tk
        from tkinter import ttk, messagebox

        # Tkinter MUST run on main thread, not in daemon thread
        # Create root if it doesn't exist
        try:
            root = tk.Tk()
            root.withdraw()  # Hide the root window
        except:
            return  # Can't create Tkinter window

        dialog = tk.Toplevel(root)
        dialog.title("Historique de navigation")
        dialog.geometry("800x600")

        # Create frame
        frame = ttk.Frame(dialog, padding="10")
        frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        # Configure grid weights
        dialog.columnconfigure(0, weight=1)
        dialog.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)

        # Create treeview
        tree = ttk.Treeview(
            frame, columns=("title", "url", "visited"), show="headings"
        )
        tree.heading("title", text="Titre")
        tree.heading("url", text="URL")
        tree.heading("visited", text="Visité")

        tree.column("title", width=250)
        tree.column("url", width=350)
        tree.column("visited", width=150)

        # Add scrollbar
        scrollbar = ttk.Scrollbar(
            frame, orient=tk.VERTICAL, command=tree.yview
        )
        tree.configure(yscrollcommand=scrollbar.set)

        # Grid layout
        tree.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        scrollbar.grid(row=0, column=1, sticky=(tk.N, tk.S))

        # Load history
        history = self.db.get_history(100)
        for row in history:
            title = row["title"] or "Sans titre"
            tree.insert(
                "", tk.END, values=(title, row["url"], row["visited_at"])
            )

        # Buttons
        button_frame = ttk.Frame(dialog, padding="10")
        button_frame.grid(row=1, column=0, sticky=(tk.W, tk.E))

        def navigate_to_selected():
            selection = tree.selection()
            if selection:
                item = tree.item(selection[0])
                url = item["values"][1]
                self.load_url(url)
                dialog.destroy()

        def clear_history():
            if messagebox.askyesno(
                "Confirmer", "Effacer tout l'historique ?"
            ):
                self.db.clear_history()
                tree.delete(*tree.get_children())

        ttk.Button(
            button_frame, text="Ouvrir", command=navigate_to_selected
        ).pack(side=tk.LEFT, padx=5)
        ttk.Button(
            button_frame, text="Effacer tout", command=clear_history
        ).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Fermer", command=dialog.destroy).pack(
            side=tk.RIGHT, padx=5
        )

        # Handle double-click
        tree.bind("<Double-1>", lambda e: navigate_to_selected())

        dialog.transient()
        dialog.grab_set()
        dialog.wait_window()

    def show_bookmarks_dialog(self):
        """Show bookmarks in a dialog."""
        import tkinter as tk
        from tkinter import ttk, messagebox, simpledialog

        # Tkinter MUST run on main thread
        try:
            root = tk.Tk()
            root.withdraw()
        except:
            return

        dialog = tk.Toplevel(root)
        dialog.title("Favoris")
        dialog.geometry("800x600")

        # Create frame
        frame = ttk.Frame(dialog, padding="10")
        frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        # Configure grid weights
        dialog.columnconfigure(0, weight=1)
        dialog.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)

        # Create treeview
        tree = ttk.Treeview(
            frame, columns=("title", "url", "added"), show="headings"
        )
        tree.heading("title", text="Titre")
        tree.heading("url", text="URL")
        tree.heading("added", text="Ajouté")

        tree.column("title", width=250)
        tree.column("url", width=400)
        tree.column("added", width=150)

        # Add scrollbar
        scrollbar = ttk.Scrollbar(
            frame, orient=tk.VERTICAL, command=tree.yview
        )
        tree.configure(yscrollcommand=scrollbar.set)

        # Grid layout
        tree.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        scrollbar.grid(row=0, column=1, sticky=(tk.N, tk.S))

        def refresh_bookmarks():
            tree.delete(*tree.get_children())
            bookmarks = self.db.get_bookmarks()
            for row in bookmarks:
                title = row["title"] or "Sans titre"
                tree.insert(
                    "", tk.END, values=(title, row["url"], row["added_at"])
                )

        refresh_bookmarks()

        # Buttons
        button_frame = ttk.Frame(dialog, padding="10")
        button_frame.grid(row=1, column=0, sticky=(tk.W, tk.E))

        def navigate_to_selected():
            selection = tree.selection()
            if selection:
                item = tree.item(selection[0])
                url = item["values"][1]
                self.load_url(url)
                dialog.destroy()

        def add_current_page():
            if self.active_tab_url:
                url_str = str(self.active_tab_url)
                # Get title from active tab using the existing get_title method
                title = "Sans titre"
                if self.active_tab:
                    # Try to get title from Tab.title first (already extracted)
                    if (
                        hasattr(self.active_tab, "title")
                        and self.active_tab.title
                    ):
                        title = self.active_tab.title
                    # Fallback: get it from the root frame
                    elif (
                        hasattr(self.active_tab, "root_frame")
                        and self.active_tab.root_frame
                    ):
                        frame_title = self.active_tab.root_frame.get_title()
                        if frame_title:
                            title = frame_title
                if self.db.add_bookmark(url_str, title):
                    messagebox.showinfo("Succès", "Page ajoutée aux favoris")
                    refresh_bookmarks()
                else:
                    messagebox.showinfo(
                        "Info", "Cette page est déjà dans les favoris"
                    )

        def remove_selected():
            selection = tree.selection()
            if selection:
                item = tree.item(selection[0])
                url = item["values"][1]
                if messagebox.askyesno("Confirmer", "Retirer ce favori ?"):
                    self.db.remove_bookmark(url)
                    refresh_bookmarks()

        ttk.Button(
            button_frame, text="Ouvrir", command=navigate_to_selected
        ).pack(side=tk.LEFT, padx=5)
        ttk.Button(
            button_frame,
            text="Ajouter page actuelle",
            command=add_current_page,
        ).pack(side=tk.LEFT, padx=5)
        ttk.Button(
            button_frame, text="Retirer", command=remove_selected
        ).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Fermer", command=dialog.destroy).pack(
            side=tk.RIGHT, padx=5
        )

        # Handle double-click
        tree.bind("<Double-1>", lambda e: navigate_to_selected())

        dialog.transient()
        dialog.grab_set()
        dialog.wait_window()

    def show_cookies_dialog(self):
        """Show cookies management dialog."""
        import tkinter as tk
        from tkinter import ttk, messagebox

        # Tkinter MUST run on main thread
        try:
            root = tk.Tk()
            root.withdraw()
        except:
            return

        dialog = tk.Toplevel(root)
        dialog.title("Gestion des cookies")
        dialog.geometry("900x600")

        # Create frame
        frame = ttk.Frame(dialog, padding="10")
        frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        # Configure grid weights
        dialog.columnconfigure(0, weight=1)
        dialog.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)

        # Create treeview
        tree = ttk.Treeview(
            frame,
            columns=("host", "name", "value", "path", "expires"),
            show="headings",
        )
        tree.heading("host", text="Hôte")
        tree.heading("name", text="Nom")
        tree.heading("value", text="Valeur")
        tree.heading("path", text="Chemin")
        tree.heading("expires", text="Expire")

        tree.column("host", width=200)
        tree.column("name", width=150)
        tree.column("value", width=250)
        tree.column("path", width=100)
        tree.column("expires", width=150)

        # Add scrollbar
        scrollbar = ttk.Scrollbar(
            frame, orient=tk.VERTICAL, command=tree.yview
        )
        tree.configure(yscrollcommand=scrollbar.set)

        # Grid layout
        tree.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        scrollbar.grid(row=0, column=1, sticky=(tk.N, tk.S))

        def refresh_cookies():
            tree.delete(*tree.get_children())
            # Get all cookies from database
            cursor = self.db.conn.cursor()
            cursor.execute(
                """
                SELECT host, name, value, path, expires 
                FROM cookies 
                ORDER BY host, name
            """
            )
            cookies = cursor.fetchall()
            for cookie in cookies:
                expires = cookie["expires"] or "Session"
                tree.insert(
                    "",
                    tk.END,
                    values=(
                        cookie["host"],
                        cookie["name"],
                        (
                            cookie["value"][:50] + "..."
                            if len(cookie["value"]) > 50
                            else cookie["value"]
                        ),
                        cookie["path"],
                        expires,
                    ),
                )

        refresh_cookies()

        # Buttons
        button_frame = ttk.Frame(dialog, padding="10")
        button_frame.grid(row=1, column=0, sticky=(tk.W, tk.E))

        def clear_all_cookies():
            if messagebox.askyesno("Confirmer", "Effacer tous les cookies ?"):
                self.db.clear_cookies()
                refresh_cookies()

        ttk.Button(
            button_frame, text="Effacer tout", command=clear_all_cookies
        ).pack(side=tk.LEFT, padx=5)
        ttk.Button(
            button_frame, text="Actualiser", command=refresh_cookies
        ).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Fermer", command=dialog.destroy).pack(
            side=tk.RIGHT, padx=5
        )

        dialog.transient()
        dialog.grab_set()
        dialog.wait_window()

    def handle_hover(self, event):
        """Handle mouse hover.

        Args:
            event: SDL motion event
        """
        # Handle scrollbar dragging
        if self.scrollbar_dragging:
            self.lock.acquire(blocking=True)

            track_rect, _ = self.get_scrollbar_rects()
            if track_rect:
                # Calculate scroll position based on mouse y
                click_y = event.y - self.chrome.bottom
                track_height = track_rect.height()

                visible_height = self.window_height - self.chrome.bottom
                max_scroll = self.active_tab_height - visible_height

                if max_scroll > 0:
                    scroll_ratio = max(0, min(1, click_y / track_height))
                    new_scroll = scroll_ratio * max_scroll

                    if self.active_tab:
                        task = Task(self.active_tab.set_scroll, new_scroll)
                        self.active_tab.task_runner.schedule_task(task)

                    self.set_needs_raster()

            self.lock.release()
            return

        # Don't change cursor while loading
        if not self.is_loading:
            # Update cursor based on what's under the mouse
            x, y = event.x, event.y
            if y < self.chrome.bottom:
                # Hovering over chrome - use arrow cursor
                sdl2.SDL_SetCursor(
                    sdl2.SDL_CreateSystemCursor(sdl2.SDL_SYSTEM_CURSOR_ARROW)
                )
            else:
                # Check if hovering over a link or button in the page
                self.update_cursor_for_content(x, y - self.chrome.bottom)

        if not self.accessibility_is_on or not self.accessibility_tree:
            return
        self.pending_hover = (event.x, event.y - self.chrome.bottom)
        self.set_needs_accessibility()

    def update_cursor_for_content(self, x, y):
        """Update cursor based on content under mouse.

        Args:
            x: Mouse x coordinate (relative to tab)
            y: Mouse y coordinate (relative to tab)
        """
        if (
            not self.active_tab
            or not self.active_tab.root_frame
            or not self.active_tab.root_frame.document
        ):
            sdl2.SDL_SetCursor(
                sdl2.SDL_CreateSystemCursor(sdl2.SDL_SYSTEM_CURSOR_ARROW)
            )
            return

        # Check if hovering over a clickable element
        from ..graphics.compositing import absolute_bounds_for_obj
        from ..dom.tree import tree_to_list
        from ..dom.nodes import Element, Text
        from ..accessibility.tree import is_focusable

        # Get layout objects and check for clickable elements
        y_adj = y + self.active_tab_scroll
        loc_rect = skia.Rect.MakeXYWH(x, y_adj, 1, 1)

        # Use the document's layout tree for hit testing
        try:
            objs = [
                obj
                for obj in tree_to_list(
                    self.active_tab.root_frame.document, []
                )
                if hasattr(obj, "node")
                and absolute_bounds_for_obj(obj).intersects(loc_rect)
            ]
        except:
            sdl2.SDL_SetCursor(
                sdl2.SDL_CreateSystemCursor(sdl2.SDL_SYSTEM_CURSOR_ARROW)
            )
            return

        if not objs:
            sdl2.SDL_SetCursor(
                sdl2.SDL_CreateSystemCursor(sdl2.SDL_SYSTEM_CURSOR_ARROW)
            )
            return

        # Check if any element is clickable
        elt = objs[-1].node
        while elt:
            if isinstance(elt, Element) and (
                elt.tag == "a"
                or elt.tag == "button"
                or elt.tag == "input"
                or is_focusable(elt)
            ):
                # Use pointer cursor for clickable elements
                sdl2.SDL_SetCursor(
                    sdl2.SDL_CreateSystemCursor(sdl2.SDL_SYSTEM_CURSOR_HAND)
                )
                return
            elt = elt.parent if hasattr(elt, "parent") else None

        # Default to arrow cursor
        sdl2.SDL_SetCursor(
            sdl2.SDL_CreateSystemCursor(sdl2.SDL_SYSTEM_CURSOR_ARROW)
        )

    def handle_key(self, char):
        """Handle key press.

        Args:
            char: Character pressed
        """
        self.lock.acquire(blocking=True)
        if not (0x20 <= ord(char) < 0x7F):
            self.lock.release()
            return
        if self.chrome.keypress(char):
            self.set_needs_raster()
        elif self.focus == "content":
            task = Task(self.active_tab.keypress, char)
            self.active_tab.task_runner.schedule_task(task)
        self.lock.release()

    def handle_backspace(self):
        """Handle backspace key."""
        self.lock.acquire(blocking=True)
        if self.chrome.backspace():
            self.set_needs_raster()
        elif self.active_tab:
            # Forward backspace to tab content (input fields)
            task = Task(self.active_tab.backspace)
            self.active_tab.task_runner.schedule_task(task)
        self.lock.release()

    def handle_copy(self):
        """Handle Ctrl+C (copy)."""
        self.lock.acquire(blocking=True)
        if self.chrome.focus == "address bar":
            # Copy address bar text to clipboard
            text = self.chrome.address_bar
            if text:
                sdl2.SDL_SetClipboardText(text.encode("utf-8"))
        self.lock.release()

    def handle_paste(self):
        """Handle Ctrl+V (paste)."""
        self.lock.acquire(blocking=True)
        if self.chrome.focus == "address bar":
            # Get text from clipboard and paste into address bar
            if sdl2.SDL_HasClipboardText():
                clipboard_text = sdl2.SDL_GetClipboardText()
                if clipboard_text:
                    text = clipboard_text.decode("utf-8")
                    self.chrome.address_bar += text
                    self.set_needs_raster()
        self.lock.release()

    def handle_enter(self):
        """Handle Enter key."""
        self.lock.acquire(blocking=True)
        if self.chrome.enter():
            self.set_needs_raster()
        elif self.focus == "content":
            task = Task(self.active_tab.enter)
            self.active_tab.task_runner.schedule_task(task)
        self.lock.release()

    def increment_zoom(self, increment):
        """Increment or decrement zoom.

        Args:
            increment: True to zoom in, False to zoom out
        """
        self.lock.acquire(blocking=True)
        task = Task(self.active_tab.zoom_by, increment)
        self.active_tab.task_runner.schedule_task(task)
        self.lock.release()

    def reset_zoom(self):
        """Reset zoom to 100%."""
        self.lock.acquire(blocking=True)
        task = Task(self.active_tab.reset_zoom)
        self.active_tab.task_runner.schedule_task(task)
        self.lock.release()

    def handle_click(self, e):
        """Handle mouse click.

        Args:
            e: SDL button event
        """
        self.lock.acquire(blocking=True)

        # Check if click is on scrollbar
        track_rect, thumb_rect = self.get_scrollbar_rects()
        if track_rect and e.y >= self.chrome.bottom:
            # Check if click is within scrollbar track
            if e.x >= track_rect.left() and e.x <= track_rect.right():
                # Calculate click position relative to track
                click_y = e.y - self.chrome.bottom
                track_height = track_rect.height()

                # Calculate the scroll position based on click position
                visible_height = self.window_height - self.chrome.bottom
                max_scroll = self.active_tab_height - visible_height

                if max_scroll > 0:
                    # Calculate new scroll position
                    scroll_ratio = click_y / track_height
                    new_scroll = scroll_ratio * max_scroll
                    new_scroll = max(0, min(new_scroll, max_scroll))

                    # Set scroll on active tab
                    if self.active_tab:
                        task = Task(self.active_tab.set_scroll, new_scroll)
                        self.active_tab.task_runner.schedule_task(task)

                    self.set_needs_raster()
                    self.lock.release()
                    return

        # Check if menu is open and click might be on menu
        # Menu extends below chrome.bottom, so we need to handle it specially
        menu_click = False
        if self.show_menu and e.y < self.chrome.bottom:
            # Click in chrome area while menu is open
            menu_click = True
        elif self.show_menu and e.y >= self.chrome.bottom:
            # Check if click is within menu bounds (menu extends below chrome)
            # Menu is positioned at the right side, extends down from chrome.bottom
            menu_width = 300
            menu_x = (
                self.chrome.menu_rect.left()
                - menu_width
                + self.chrome.menu_rect.width()
            )
            # Estimate menu height (13 items * (font_height + padding))
            menu_height = 13 * (
                self.chrome.font_height + 2 * self.chrome.padding
            )
            menu_bottom = self.chrome.bottom + menu_height

            if (
                e.x >= menu_x
                and e.x <= menu_x + menu_width
                and e.y >= self.chrome.bottom
                and e.y <= menu_bottom
            ):
                menu_click = True

        if e.y < self.chrome.bottom or menu_click:
            self.focus = None
            self.chrome.click(e.x, e.y)
            self.set_needs_raster()
        else:
            if self.focus != "content":
                self.set_needs_raster()
            self.focus = "content"
            self.chrome.blur()
            tab_y = e.y - self.chrome.bottom
            task = Task(self.active_tab.click, e.x, tab_y)
            self.active_tab.task_runner.schedule_task(task)
        self.lock.release()

    def handle_mouse_down(self, e):
        """Handle mouse button down - starts dragging if on scrollbar.

        Args:
            e: SDL button event
        """
        self.lock.acquire(blocking=True)

        # Check if click is on scrollbar thumb
        track_rect, thumb_rect = self.get_scrollbar_rects()
        if thumb_rect and e.y >= self.chrome.bottom:
            if (
                e.x >= thumb_rect.left()
                and e.x <= thumb_rect.right()
                and e.y >= thumb_rect.top() + self.chrome.bottom
                and e.y <= thumb_rect.bottom() + self.chrome.bottom
            ):
                self.scrollbar_dragging = True
                self.lock.release()
                return

        self.lock.release()

    def handle_mouse_up(self, e):
        """Handle mouse button up - stops dragging and handles clicks.

        Args:
            e: SDL button event
        """
        if self.scrollbar_dragging:
            self.lock.acquire(blocking=True)
            self.scrollbar_dragging = False
            self.lock.release()
            return

        # Normal click handling
        self.handle_click(e)

    def load_url(self, url_string):
        """Load a URL from a string.

        Convenience method that converts a string URL to a URL object
        and schedules loading. Used by history/bookmark dialogs.

        Args:
            url_string: URL string to load
        """
        from ..network import URL

        url = URL(url_string)
        self.schedule_load(url)

    def schedule_load(self, url, body=None):
        """Schedule loading a URL.

        Args:
            url: URL to load
            body: Optional POST data
        """
        # Add URL to visited links (convert to string, ignore fragment)
        url_str = str(url).split("#")[0]  # Remove fragment for tracking
        self.visited_links.add(url_str)

        # Set loading cursor
        self.is_loading = True
        sdl2.SDL_SetCursor(
            sdl2.SDL_CreateSystemCursor(sdl2.SDL_SYSTEM_CURSOR_WAIT)
        )

        # Update address bar to show the URL being loaded
        self.chrome.address_bar = str(url)
        # Don't raster yet - wait for the page to load and commit

        self.active_tab.task_runner.clear_pending_tasks()
        task = Task(self.active_tab.load, url, body)
        self.active_tab.task_runner.schedule_task(task)

    def new_tab(self, url):
        """Create a new tab.

        Args:
            url: URL to load in new tab
        """
        self.lock.acquire(blocking=True)
        self.new_tab_internal(url)
        self.lock.release()

    def new_tab_internal(self, url):
        """Create a new tab (internal, lock must be held).

        Args:
            url: URL to load in new tab
        """
        new_tab = Tab(self, self.window_height - self.chrome.bottom)
        self.tabs.append(new_tab)
        self.set_active_tab(new_tab)
        self.schedule_load(url)

    def set_window_title(self, title):
        """Set the browser window title.

        Args:
            title: New window title
        """
        if title:
            window_title = f"{title} - Browser"
        else:
            window_title = "Browser"
        sdl2.SDL_SetWindowTitle(self.sdl_window, window_title.encode("utf-8"))

    def handle_resize(self, width, height):
        """Handle window resize event.

        Args:
            width: New window width
            height: New window height
        """
        self.lock.acquire(blocking=True)

        # Update window dimensions
        self.window_width = width
        self.window_height = height

        # Recreate surfaces with new dimensions
        self.root_surface = skia.Surface.MakeRaster(
            skia.ImageInfo.Make(
                self.window_width,
                self.window_height,
                ct=skia.kRGBA_8888_ColorType,
                at=skia.kUnpremul_AlphaType,
            )
        )
        self.chrome_surface = skia.Surface.MakeRaster(
            skia.ImageInfo.Make(
                self.window_width,
                self.window_height,  # Full window height to allow menu to extend
                ct=skia.kRGBA_8888_ColorType,
                at=skia.kUnpremul_AlphaType,
            )
        )

        # Update chrome layout for new width
        self.chrome.update_layout()

        # Update tab height for all tabs
        new_tab_height = self.window_height - self.chrome.bottom
        for tab in self.tabs:
            tab.tab_height = new_tab_height
            # Update frame dimensions if they exist
            if tab.root_frame:
                tab.root_frame.frame_width = self.window_width
                task = Task(tab.root_frame.set_frame_height, new_tab_height)
                tab.task_runner.schedule_task(task)

        # Force re-render
        self.set_needs_composite()

        self.lock.release()

    def handle_quit(self):
        """Handle browser quit."""
        self.measure.finish()
        for tab in self.tabs:
            tab.task_runner.set_needs_quit()
        sdl2.SDL_DestroyWindow(self.sdl_window)


def mainloop(browser):
    """Main event loop for the browser.

    Args:
        browser: Browser instance
    """
    event = sdl2.SDL_Event()
    ctrl_down = False
    while True:
        if sdl2.SDL_PollEvent(ctypes.byref(event)) != 0:
            if event.type == sdl2.SDL_QUIT:
                browser.handle_quit()
                sdl2.SDL_Quit()
                sys.exit()
                break
            elif event.type == sdl2.SDL_WINDOWEVENT:
                # Handle window events (resize, etc.)
                if event.window.event == sdl2.SDL_WINDOWEVENT_RESIZED:
                    new_width = event.window.data1
                    new_height = event.window.data2
                    browser.handle_resize(new_width, new_height)
            elif event.type == sdl2.SDL_MOUSEBUTTONUP:
                browser.handle_mouse_up(event.button)
            elif event.type == sdl2.SDL_MOUSEBUTTONDOWN:
                browser.handle_mouse_down(event.button)
            elif event.type == sdl2.SDL_MOUSEMOTION:
                browser.handle_hover(event.motion)
            elif event.type == sdl2.SDL_MOUSEWHEEL:
                browser.handle_mousewheel(event.wheel)
            elif event.type == sdl2.SDL_KEYDOWN:
                if ctrl_down:
                    if event.key.keysym.sym == sdl2.SDLK_EQUALS:
                        browser.increment_zoom(True)
                    elif event.key.keysym.sym == sdl2.SDLK_MINUS:
                        browser.increment_zoom(False)
                    elif event.key.keysym.sym == sdl2.SDLK_0:
                        browser.reset_zoom()
                    elif event.key.keysym.sym == sdl2.SDLK_LEFT:
                        browser.go_back()
                    elif event.key.keysym.sym == sdl2.SDLK_l:
                        browser.focus_addressbar()
                    elif event.key.keysym.sym == sdl2.SDLK_a:
                        browser.toggle_accessibility()
                    elif event.key.keysym.sym == sdl2.SDLK_b:
                        # Bookmark current page
                        if browser.active_tab_url:
                            url_str = str(browser.active_tab_url)
                            title = (
                                browser.active_tab.title
                                if hasattr(browser.active_tab, "title")
                                else None
                            )
                            if browser.db.add_bookmark(url_str, title):
                                print(f"Bookmarked: {title or url_str}")
                            else:
                                print(f"Already bookmarked")
                    elif event.key.keysym.sym == sdl2.SDLK_h:
                        # Show history
                        browser.show_history_dialog()
                    elif event.key.keysym.sym == sdl2.SDLK_r:
                        # Refresh page
                        if browser.active_tab and browser.active_tab_url:
                            browser.schedule_load(browser.active_tab_url)
                    elif event.key.keysym.sym == sdl2.SDLK_d:
                        browser.toggle_dark_mode()
                    elif event.key.keysym.sym == sdl2.SDLK_m:
                        browser.toggle_mute()
                    elif event.key.keysym.sym == sdl2.SDLK_t:
                        from ..network.url import URL

                        browser.new_tab(URL("https://browser.engineering/"))
                    elif event.key.keysym.sym == sdl2.SDLK_TAB:
                        browser.cycle_tabs()
                    elif event.key.keysym.sym == sdl2.SDLK_q:
                        browser.handle_quit()
                        sdl2.SDL_Quit()
                        sys.exit()
                        break
                elif event.key.keysym.sym == sdl2.SDLK_RETURN:
                    browser.handle_enter()
                elif event.key.keysym.sym == sdl2.SDLK_DOWN:
                    browser.handle_down()
                elif event.key.keysym.sym == sdl2.SDLK_UP:
                    browser.handle_up()
                elif event.key.keysym.sym == sdl2.SDLK_BACKSPACE:
                    browser.handle_backspace()
                elif event.key.keysym.sym == sdl2.SDLK_TAB:
                    browser.handle_tab()
                elif event.key.keysym.sym == sdl2.SDLK_v and ctrl_down:
                    # Handle Ctrl+V (paste)
                    browser.handle_paste()
                elif event.key.keysym.sym == sdl2.SDLK_c and ctrl_down:
                    # Handle Ctrl+C (copy)
                    browser.handle_copy()
                elif (
                    event.key.keysym.sym == sdl2.SDLK_RCTRL
                    or event.key.keysym.sym == sdl2.SDLK_LCTRL
                ):
                    ctrl_down = True
            elif event.type == sdl2.SDL_KEYUP:
                if (
                    event.key.keysym.sym == sdl2.SDLK_RCTRL
                    or event.key.keysym.sym == sdl2.SDLK_LCTRL
                ):
                    ctrl_down = False
            elif event.type == sdl2.SDL_TEXTINPUT and not ctrl_down:
                browser.handle_key(event.text.text.decode("utf8"))

        # Run composite/raster/draw and schedule animation frames
        browser.composite_raster_and_draw()
        browser.schedule_animation_frame()
