"""Chrome UI implementation for the browser.

This module implements the Chrome class, which manages the browser's UI
including tabs, address bar, and back button.
"""

import sys
import skia
import sdl2

from ..utils.config import WIDTH
from ..graphics.commands import DrawLine, DrawOutline, DrawText
from ..graphics.fonts import get_font, linespace
from ..tasks_threading.tasks import Task


class Chrome:
    """Browser chrome (UI) with tabs and address bar."""

    def __init__(self, browser):
        """Initialize the chrome.

        Args:
            browser: Parent Browser instance
        """
        self.browser = browser
        self.focus = None
        self.address_bar = ""

        # Font setup
        self.font = get_font(20, "normal", "roman")
        self.font_height = linespace(self.font)

        # Layout constants
        self.padding = 5
        self.tabbar_top = 0
        self.tabbar_bottom = self.font_height + 2 * self.padding

        # New tab button
        plus_width = self.font.measureText("+") + 2 * self.padding
        self.newtab_rect = skia.Rect.MakeLTRB(
            self.padding,
            self.padding,
            self.padding + plus_width,
            self.padding + self.font_height,
        )

        # URL bar
        self.urlbar_top = self.tabbar_bottom
        self.urlbar_bottom = (
            self.urlbar_top + self.font_height + 2 * self.padding
        )

        # Back button
        back_width = self.font.measureText("<") + 2 * self.padding
        self.back_rect = skia.Rect.MakeLTRB(
            self.padding,
            self.urlbar_top + self.padding,
            self.padding + back_width,
            self.urlbar_bottom - self.padding,
        )

        # Refresh button
        refresh_width = self.font.measureText("↻") + 2 * self.padding
        self.refresh_rect = skia.Rect.MakeLTRB(
            self.back_rect.right() + self.padding,
            self.urlbar_top + self.padding,
            self.back_rect.right() + self.padding + refresh_width,
            self.urlbar_bottom - self.padding,
        )

        # Menu button (☰)
        menu_width = self.font.measureText("☰") + 2 * self.padding
        self.menu_rect = skia.Rect.MakeLTRB(
            self.browser.window_width - self.padding - menu_width,
            self.urlbar_top + self.padding,
            self.browser.window_width - self.padding,
            self.urlbar_bottom - self.padding,
        )

        # Zoom display (between address bar and menu)
        zoom_width = self.font.measureText("100%") + 2 * self.padding
        self.zoom_rect = skia.Rect.MakeLTRB(
            self.menu_rect.left() - self.padding - zoom_width,
            self.urlbar_top + self.padding,
            self.menu_rect.left() - self.padding,
            self.urlbar_bottom - self.padding,
        )

        # Address bar (between refresh and zoom)
        self.address_rect = skia.Rect.MakeLTRB(
            self.refresh_rect.right() + self.padding,
            self.urlbar_top + self.padding,
            self.zoom_rect.left() - self.padding,
            self.urlbar_bottom - self.padding,
        )

        # Total chrome height
        self.bottom = self.urlbar_bottom

    def update_layout(self):
        """Update chrome layout when window size changes."""
        # Update menu button position
        menu_width = self.font.measureText("☰") + 2 * self.padding
        self.menu_rect = skia.Rect.MakeLTRB(
            self.browser.window_width - self.padding - menu_width,
            self.urlbar_top + self.padding,
            self.browser.window_width - self.padding,
            self.urlbar_bottom - self.padding,
        )

        # Update zoom display position
        zoom_width = self.font.measureText("100%") + 2 * self.padding
        self.zoom_rect = skia.Rect.MakeLTRB(
            self.menu_rect.left() - self.padding - zoom_width,
            self.urlbar_top + self.padding,
            self.menu_rect.left() - self.padding,
            self.urlbar_bottom - self.padding,
        )

        # Update address bar width to match new window width
        self.address_rect = skia.Rect.MakeLTRB(
            self.refresh_rect.right() + self.padding,
            self.urlbar_top + self.padding,
            self.zoom_rect.left() - self.padding,
            self.urlbar_bottom - self.padding,
        )

    def tab_rect(self, i):
        """Get the rectangle for a tab.

        Args:
            i: Tab index

        Returns:
            skia.Rect for the tab
        """
        tabs_start = self.newtab_rect.right() + self.padding
        tab_width = self.font.measureText("Tab X") + 2 * self.padding
        return skia.Rect.MakeLTRB(
            tabs_start + tab_width * i,
            self.tabbar_top,
            tabs_start + tab_width * (i + 1),
            self.tabbar_bottom,
        )

    def paint(self):
        """Paint the chrome UI.

        Returns:
            List of paint commands
        """
        # Determine color based on dark mode
        if self.browser.dark_mode:
            color = "white"
            bg_color = "black"
        else:
            color = "black"
            bg_color = "white"

        cmds = []

        # Chrome bar background (solid, not transparent)
        from ..graphics.commands import DrawRect
        import skia

        chrome_bg = DrawRect(
            skia.Rect.MakeLTRB(0, 0, self.browser.window_width, self.bottom),
            bg_color,
        )
        cmds.append(chrome_bg)

        # Bottom border line
        cmds.append(
            DrawLine(
                0,
                self.bottom,
                self.browser.window_width,
                self.bottom,
                color,
                1,
            )
        )

        # New tab button
        cmds.append(DrawOutline(self.newtab_rect, color, 1))
        cmds.append(
            DrawText(
                self.newtab_rect.left() + self.padding,
                self.newtab_rect.top(),
                "+",
                self.font,
                color,
            )
        )

        # Tab buttons
        for i, tab in enumerate(self.browser.tabs):
            bounds = self.tab_rect(i)
            cmds.append(
                DrawLine(
                    bounds.left(), 0, bounds.left(), bounds.bottom(), color, 1
                )
            )
            cmds.append(
                DrawLine(
                    bounds.right(),
                    0,
                    bounds.right(),
                    bounds.bottom(),
                    color,
                    1,
                )
            )
            cmds.append(
                DrawText(
                    bounds.left() + self.padding,
                    bounds.top() + self.padding,
                    "Tab {}".format(i),
                    self.font,
                    color,
                )
            )

            # Highlight active tab
            if tab == self.browser.active_tab:
                cmds.append(
                    DrawLine(
                        0,
                        bounds.bottom(),
                        bounds.left(),
                        bounds.bottom(),
                        color,
                        1,
                    )
                )
                cmds.append(
                    DrawLine(
                        bounds.right(),
                        bounds.bottom(),
                        self.browser.window_width,
                        bounds.bottom(),
                        color,
                        1,
                    )
                )

        # Back button
        cmds.append(DrawOutline(self.back_rect, color, 1))
        cmds.append(
            DrawText(
                self.back_rect.left() + self.padding,
                self.back_rect.top(),
                "<",
                self.font,
                color,
            )
        )

        # Refresh button
        cmds.append(DrawOutline(self.refresh_rect, color, 1))
        cmds.append(
            DrawText(
                self.refresh_rect.left() + self.padding,
                self.refresh_rect.top(),
                "↻",
                self.font,
                color,
            )
        )

        # Zoom level display
        zoom_level = 100
        if self.browser.active_tab:
            zoom_level = int(self.browser.active_tab.zoom * 100)
        zoom_text = f"{zoom_level}%"
        cmds.append(DrawOutline(self.zoom_rect, color, 1))
        cmds.append(
            DrawText(
                self.zoom_rect.left() + self.padding,
                self.zoom_rect.top(),
                zoom_text,
                self.font,
                color,
            )
        )

        # Menu button
        cmds.append(DrawOutline(self.menu_rect, color, 1))
        cmds.append(
            DrawText(
                self.menu_rect.left() + self.padding,
                self.menu_rect.top(),
                "☰",
                self.font,
                color,
            )
        )

        # Address bar
        cmds.append(DrawOutline(self.address_rect, color, 1))
        if self.focus == "address bar":
            # Show editable address bar with cursor
            cmds.append(
                DrawText(
                    self.address_rect.left() + self.padding,
                    self.address_rect.top(),
                    self.address_bar,
                    self.font,
                    color,
                )
            )
            w = self.font.measureText(self.address_bar)
            cmds.append(
                DrawLine(
                    self.address_rect.left() + self.padding + w,
                    self.address_rect.top(),
                    self.address_rect.left() + self.padding + w,
                    self.address_rect.bottom(),
                    "red",
                    1,
                )
            )
        else:
            # Show current URL
            url = (
                str(self.browser.active_tab_url)
                if self.browser.active_tab_url
                else self.address_bar
            )
            cmds.append(
                DrawText(
                    self.address_rect.left() + self.padding,
                    self.address_rect.top(),
                    url,
                    self.font,
                    color,
                )
            )

        # Draw menu if open
        if self.browser.show_menu:
            menu_items = [
                "Nouvel Onglet",
                "Nouvel Fenêtre",
                "Rafraîchir",
                "Afficher l'historique",
                "Gérer les favoris",
                "Gérer les cookies",
                "---",
                "Paramètres",
                f"{'☑' if self.browser.javascript_enabled else '☐'} Activer JavaScript",
                f"{'☑' if self.browser.cookies_enabled else '☐'} Autoriser les cookies",
                f"{'☑' if self.browser.dark_mode else '☐'} Mode sombre",
                "---",
                "Quitter",
            ]

            menu_width = 300
            menu_height = len(menu_items) * (
                self.font_height + 2 * self.padding
            )
            menu_x = (
                self.menu_rect.left() - menu_width + self.menu_rect.width()
            )
            menu_y = self.menu_rect.bottom()

            # Menu background
            menu_bg_color = (
                "white" if not self.browser.dark_mode else "#333333"
            )
            from ..graphics.commands import DrawRect

            menu_bg_rect = DrawRect(
                skia.Rect.MakeLTRB(
                    menu_x,
                    menu_y,
                    menu_x + menu_width,
                    menu_y + menu_height,
                ),
                menu_bg_color,
            )
            menu_bg_rect.parent = None  # Chrome element, no parent
            cmds.append(menu_bg_rect)
            cmds.append(
                DrawOutline(
                    skia.Rect.MakeLTRB(
                        menu_x,
                        menu_y,
                        menu_x + menu_width,
                        menu_y + menu_height,
                    ),
                    color,
                    2,
                )
            )

            # Menu items
            for i, item in enumerate(menu_items):
                item_y = menu_y + i * (self.font_height + 2 * self.padding)
                if item == "---":
                    cmds.append(
                        DrawLine(
                            menu_x,
                            item_y + self.padding,
                            menu_x + menu_width,
                            item_y + self.padding,
                            color,
                            1,
                        )
                    )
                else:
                    cmds.append(
                        DrawText(
                            menu_x + self.padding,
                            item_y + self.padding,
                            item,
                            self.font,
                            color,
                        )
                    )

        # Draw scrollbar on top of everything
        track_rect, thumb_rect = self.browser.get_scrollbar_rects()
        if track_rect and thumb_rect:
            from ..graphics.commands import DrawRect

            track_color = "#333333" if self.browser.dark_mode else "#CCCCCC"
            thumb_color = "#666666" if self.browser.dark_mode else "#888888"

            cmds.append(DrawRect(track_rect, track_color))
            cmds.append(DrawRect(thumb_rect, thumb_color))

        return cmds

    def click(self, x, y):
        """Handle click on chrome.

        Args:
            x: Click x coordinate
            y: Click y coordinate
        """
        # Check menu items FIRST if menu is open (before other buttons)
        if self.browser.show_menu:
            # Check menu clicks
            menu_items = [
                "Nouvel Onglet",
                "Nouvel Fenêtre",
                "Rafraîchir",
                "Afficher l'historique",
                "Gérer les favoris",
                "Gérer les cookies",
                "---",
                "Paramètres",
                f"{'☑' if self.browser.javascript_enabled else '☐'} Activer JavaScript",
                f"{'☑' if self.browser.cookies_enabled else '☐'} Autoriser les cookies",
                f"{'☑' if self.browser.dark_mode else '☐'} Mode sombre",
                "---",
                "Quitter",
            ]

            menu_width = 300
            menu_x = (
                self.menu_rect.left() - menu_width + self.menu_rect.width()
            )
            menu_y = self.menu_rect.bottom()

            print(
                f"[MENU] menu_x={menu_x}, menu_y={menu_y}, width={menu_width}"
            )

            for i, item in enumerate(menu_items):
                item_y = menu_y + i * (self.font_height + 2 * self.padding)
                item_rect = skia.Rect.MakeLTRB(
                    menu_x,
                    item_y,
                    menu_x + menu_width,
                    item_y + self.font_height + 2 * self.padding,
                )

                if item_rect.contains(x, y) and item != "---":
                    self.handle_menu_click(item)
                    self.browser.show_menu = False
                    self.browser.set_needs_raster()
                    return  # Important: return after handling menu item

            # Click was outside menu items, close the menu
            self.browser.show_menu = False
            self.browser.set_needs_raster()
            return

        # Normal button handling (only when menu is closed)
        if self.newtab_rect.contains(x, y):
            # New tab button
            from ..network.url import URL

            self.browser.new_tab_internal(URL("https://browser.engineering/"))
        elif self.back_rect.contains(x, y):
            # Back button
            task = Task(self.browser.active_tab.go_back)
            self.browser.active_tab.task_runner.schedule_task(task)
        elif self.refresh_rect.contains(x, y):
            # Refresh button
            if self.browser.active_tab and self.browser.active_tab_url:
                self.browser.schedule_load(self.browser.active_tab_url)
        elif self.menu_rect.contains(x, y):
            # Toggle menu
            self.browser.show_menu = not self.browser.show_menu
            self.browser.set_needs_raster()
        elif self.address_rect.contains(x, y):
            # Address bar
            self.focus = "address bar"
            self.address_bar = ""
        else:
            # Tab buttons
            for i, tab in enumerate(self.browser.tabs):
                if self.tab_rect(i).contains(x, y):
                    self.browser.set_active_tab(tab)
                    active_tab = self.browser.active_tab
                    task = Task(active_tab.set_needs_render)
                    active_tab.task_runner.schedule_task(task)
                    break

    def handle_menu_click(self, item):
        """Handle menu item click.

        Args:
            item: Menu item text
        """
        from ..network.url import URL
        import threading

        if "Nouvel Onglet" in item:
            self.browser.new_tab_internal(URL("https://browser.engineering/"))
        elif "Rafraîchir" in item:
            if self.browser.active_tab and self.browser.active_tab_url:
                self.browser.schedule_load(self.browser.active_tab_url)
        elif "historique" in item:
            # Tkinter dialogs MUST run on main thread (not in background)
            self.browser.show_history_dialog()
        elif "favoris" in item:
            # Tkinter dialogs MUST run on main thread
            self.browser.show_bookmarks_dialog()
        elif "Gérer les cookies" in item:
            # Tkinter dialogs MUST run on main thread
            self.browser.show_cookies_dialog()
        elif "JavaScript" in item:
            self.browser.javascript_enabled = (
                not self.browser.javascript_enabled
            )
            # Trigger re-render after toggling JavaScript
            self.browser.set_needs_raster()
        elif "Autoriser les cookies" in item:
            self.browser.cookies_enabled = not self.browser.cookies_enabled
            # Trigger re-render after toggling cookies
            self.browser.set_needs_raster()
        elif "Mode sombre" in item:
            self.browser.toggle_dark_mode()
            # Dark mode toggle already triggers re-render
        elif "Quitter" in item:
            self.browser.handle_quit()
            sdl2.SDL_Quit()
            sys.exit()

    def keypress(self, char):
        """Handle keypress on chrome.

        Args:
            char: Character pressed

        Returns:
            True if handled, False otherwise
        """
        if self.focus == "address bar":
            self.address_bar += char
            return True
        return False

    def backspace(self):
        """Handle backspace key on chrome.

        Returns:
            True if handled, False otherwise
        """
        if self.focus == "address bar":
            self.address_bar = self.address_bar[:-1]
            return True
        return False

    def enter(self):
        """Handle Enter key on chrome.

        Returns:
            True if handled, False otherwise
        """
        if self.focus == "address bar":
            from ..network.url import URL
            import urllib.parse

            # Check if input looks like a URL
            text = self.address_bar.strip()

            # Don't navigate if address bar is empty
            if not text:
                return True

            # If it has a scheme (http://, https://, file://, etc.), treat as URL
            if "://" in text:
                self.browser.schedule_load(URL(text))
            # If it has dots and no spaces, likely a domain name
            elif "." in text and " " not in text:
                # Add http:// if no scheme specified
                self.browser.schedule_load(URL("http://" + text))
            # Otherwise, treat as a Google search query
            else:
                query = urllib.parse.quote_plus(text)
                search_url = f"https://www.google.com/search?q={query}"
                self.browser.schedule_load(URL(search_url))

            # Clear focus but keep address bar text for now
            self.focus = None
            return True
        return False

    def blur(self):
        """Remove focus from chrome."""
        self.focus = None

    def focus_addressbar(self):
        """Focus the address bar."""
        self.focus = "address bar"
        # Keep current URL in address bar when focusing
        if hasattr(self.browser, "active_tab") and self.browser.active_tab:
            if hasattr(self.browser.active_tab, "url"):
                self.address_bar = str(self.browser.active_tab.url)
            elif self.browser.active_tab_url:
                self.address_bar = str(self.browser.active_tab_url)
