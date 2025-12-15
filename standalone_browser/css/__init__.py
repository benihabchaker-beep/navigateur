"""CSS module for parsing and applying styles."""

from .parser import CSSParser
from .selectors import (
    TagSelector,
    DescendantSelector,
    PseudoclassSelector,
    ClassSelector,
    IdSelector,
    CompoundSelector,
)
from .style import (
    style,
    cascade_priority,
    parse_outline,
    parse_transform,
    parse_transition,
)

# Import is_focusable and get_tabindex from accessibility module (canonical location)
from ..accessibility.tree import is_focusable, get_tabindex

__all__ = [
    "CSSParser",
    "TagSelector",
    "DescendantSelector",
    "PseudoclassSelector",
    "ClassSelector",
    "IdSelector",
    "CompoundSelector",
    "style",
    "cascade_priority",
    "parse_outline",
    "parse_transform",
    "parse_transition",
    "is_focusable",
    "get_tabindex",
]
