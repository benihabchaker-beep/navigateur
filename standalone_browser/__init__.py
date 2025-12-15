"""Package initialization for standalone browser."""

__version__ = "1.0.0"
__author__ = "Web Browser Engineering"

from .network import URL, COOKIE_JAR
from .dom import Element, Text, HTMLParser, tree_to_list, print_tree
from .css import CSSParser, style, cascade_priority
from .utils import WIDTH, HEIGHT, parse_flags

__all__ = [
    "URL",
    "COOKIE_JAR",
    "Element",
    "Text",
    "HTMLParser",
    "tree_to_list",
    "print_tree",
    "CSSParser",
    "style",
    "cascade_priority",
    "WIDTH",
    "HEIGHT",
    "parse_flags",
]
