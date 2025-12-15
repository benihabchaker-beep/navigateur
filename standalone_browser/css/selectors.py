"""CSS selector classes."""

from typing import Any
from ..dom import Element


class TagSelector:
    """CSS tag selector (e.g., div, p, h1)."""

    def __init__(self, tag: str):
        self.tag = tag
        self.priority = 1

    def matches(self, node: Any) -> bool:
        """Check if this selector matches the given node."""
        return isinstance(node, Element) and (
            self.tag == node.tag or self.tag == "*"
        )

    def __repr__(self) -> str:
        return f"TagSelector(tag={self.tag}, priority={self.priority})"


class ClassSelector:
    """CSS class selector (e.g., .container, .btn)."""

    def __init__(self, class_name: str):
        self.class_name = class_name
        self.priority = (
            10  # Class selectors have higher priority than tag selectors
        )

    def matches(self, node: Any) -> bool:
        """Check if this selector matches the given node."""
        if not isinstance(node, Element):
            return False
        classes = node.attributes.get("class", "").split()
        return self.class_name in classes

    def __repr__(self) -> str:
        return f"ClassSelector(class={self.class_name}, priority={self.priority})"


class IdSelector:
    """CSS ID selector (e.g., #header, #main)."""

    def __init__(self, id_name: str):
        self.id_name = id_name
        self.priority = 100  # ID selectors have highest priority

    def matches(self, node: Any) -> bool:
        """Check if this selector matches the given node."""
        if not isinstance(node, Element):
            return False
        return node.attributes.get("id") == self.id_name

    def __repr__(self) -> str:
        return f"IdSelector(id={self.id_name}, priority={self.priority})"


class CompoundSelector:
    """CSS compound selector (e.g., button.danger - both must match same element)."""

    def __init__(self, first, second):
        self.first = first
        self.second = second
        self.priority = first.priority + second.priority

    def matches(self, node: Any) -> bool:
        """Check if this selector matches the given node (both parts must match)."""
        return self.first.matches(node) and self.second.matches(node)

    def __repr__(self) -> str:
        return f"CompoundSelector(first={self.first}, second={self.second}, priority={self.priority})"


class DescendantSelector:
    """CSS descendant selector (e.g., div p)."""

    def __init__(self, ancestor, descendant):
        self.ancestor = ancestor
        self.descendant = descendant
        self.priority = ancestor.priority + descendant.priority

    def matches(self, node: Any) -> bool:
        """Check if this selector matches the given node."""
        if not self.descendant.matches(node):
            return False
        while node.parent:
            if self.ancestor.matches(node.parent):
                return True
            node = node.parent
        return False

    def __repr__(self) -> str:
        return f"DescendantSelector(ancestor={self.ancestor}, descendant={self.descendant}, priority={self.priority})"


class PseudoclassSelector:
    """CSS pseudoclass selector (e.g., :focus, :visited)."""

    def __init__(self, pseudoclass: str, base):
        self.pseudoclass = pseudoclass
        self.base = base
        self.priority = self.base.priority + 1

    def matches(self, node: Any) -> bool:
        """Check if this selector matches the given node."""
        if not self.base.matches(node):
            return False

        if self.pseudoclass == "focus":
            return node.is_focused
        elif self.pseudoclass == "link":
            # :link matches unvisited links
            from ..dom.nodes import Element

            if (
                isinstance(node, Element)
                and node.tag == "a"
                and "href" in node.attributes
            ):
                # Match all links (visited or not)
                # Note: In real browsers, :link only matches unvisited, but :visited has privacy restrictions
                # For simplicity, we match all links here
                return True
            return False
        elif self.pseudoclass == "visited":
            # Check if node has been visited (requires tracking)
            if hasattr(node, "visited"):
                return node.visited
            return False
        else:
            return False

    def __repr__(self) -> str:
        return f"PseudoclassSelector(pseudoclass={self.pseudoclass}, base={self.base}, priority={self.priority})"
