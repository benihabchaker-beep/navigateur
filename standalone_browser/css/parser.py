"""CSS parser for stylesheets."""

from typing import List, Tuple, Dict, Optional
from .selectors import (
    TagSelector,
    DescendantSelector,
    PseudoclassSelector,
    ClassSelector,
    IdSelector,
    CompoundSelector,
)


class CSSParser:
    """
    Parser for CSS stylesheets.

    Supports tag selectors, class selectors, ID selectors,
    descendant selectors, pseudoclasses, and media queries.
    """

    def __init__(self, s: str):
        self.s = s
        self.i = 0

    def skip_comment(self):
        """Skip CSS comment /* ... */"""
        if self.i + 1 < len(self.s) and self.s[self.i : self.i + 2] == "/*":
            self.i += 2
            while self.i + 1 < len(self.s):
                if self.s[self.i : self.i + 2] == "*/":
                    self.i += 2
                    return True
                self.i += 1
            # Reached end without closing comment
            self.i = len(self.s)
            return True
        return False

    def whitespace(self):
        """Skip whitespace characters and comments."""
        while self.i < len(self.s):
            if self.s[self.i].isspace():
                self.i += 1
            elif self.skip_comment():
                pass  # Comment was skipped, continue
            else:
                break

    def literal(self, literal: str):
        """Match a literal string or raise exception."""
        if not (self.i < len(self.s) and self.s[self.i] == literal):
            raise Exception("Parsing error")
        self.i += 1

    def word(self) -> str:
        """Parse a word (including complex CSS values)."""
        start = self.i
        in_quote = False
        while self.i < len(self.s):
            cur = self.s[self.i]
            if cur == "'":
                in_quote = not in_quote
            if (
                cur.isalnum()
                or cur in ",/#-.%()\"'"
                or (in_quote and cur == ":")
            ):
                self.i += 1
            else:
                break
        if not (self.i > start):
            raise Exception("Parsing error")
        return self.s[start : self.i]

    def selector_word(self) -> str:
        """Parse a word for selectors (stops at . # : and whitespace)."""
        start = self.i
        while self.i < len(self.s):
            cur = self.s[self.i]
            if cur.isalnum() or cur in "-_":
                self.i += 1
            else:
                break
        if not (self.i > start):
            raise Exception("Parsing error")
        return self.s[start : self.i]

    def until_chars(self, chars: List[str]) -> str:
        """Parse until one of the given characters."""
        start = self.i
        while self.i < len(self.s) and self.s[self.i] not in chars:
            self.i += 1
        return self.s[start : self.i]

    def ignore_until(self, chars: List[str]) -> Optional[str]:
        """Skip until one of the given characters."""
        while self.i < len(self.s):
            if self.s[self.i] in chars:
                return self.s[self.i]
            else:
                self.i += 1
        return None

    def pair(self, until: List[str]) -> Tuple[str, str]:
        """Parse a property:value pair."""
        prop = self.word()
        self.whitespace()
        self.literal(":")
        self.whitespace()
        val = self.until_chars(until)
        return prop.casefold(), val.strip()

    def body(self) -> Dict[str, str]:
        """Parse a CSS rule body (property:value pairs)."""
        pairs = {}
        while self.i < len(self.s) and self.s[self.i] != "}":
            try:
                prop, val = self.pair([";", "}"])
                pairs[prop] = val
                self.whitespace()
                self.literal(";")
                self.whitespace()
            except Exception:
                why = self.ignore_until([";", "}"])
                if why == ";":
                    self.literal(";")
                    self.whitespace()
                else:
                    break
        return pairs

    def simple_selector(self):
        """Parse a simple selector (tag, class, or ID)."""
        self.whitespace()

        if self.i >= len(self.s):
            raise Exception("Unexpected end of selector")

        # Class selector
        if self.s[self.i] == ".":
            self.literal(".")
            class_name = self.selector_word()
            return ClassSelector(class_name.casefold())

        # ID selector
        elif self.s[self.i] == "#":
            self.literal("#")
            id_name = self.selector_word()
            return IdSelector(id_name)

        # Pseudoclass at start (like :focus)
        elif self.s[self.i] == ":":
            self.literal(":")
            pseudoclass = self.selector_word()
            base = TagSelector("*")
            return PseudoclassSelector(pseudoclass.casefold(), base)

        # Tag selector
        else:
            tag = self.selector_word()
            out = TagSelector(tag.casefold())

            # Check for class after tag (e.g., button.danger)
            while self.i < len(self.s) and self.s[self.i] == ".":
                self.literal(".")
                class_name = self.selector_word()
                # Combine tag with class using a compound selector approach
                out = CompoundSelector(
                    out, ClassSelector(class_name.casefold())
                )

            # Check for pseudoclass after tag/class
            if self.i < len(self.s) and self.s[self.i] == ":":
                self.literal(":")
                pseudoclass = self.selector_word()
                out = PseudoclassSelector(pseudoclass.casefold(), out)

            return out

    def selector(self):
        """Parse a CSS selector (may include descendant combinators)."""
        out = self.simple_selector()
        self.whitespace()

        # Handle descendant selectors (space-separated)
        while self.i < len(self.s) and self.s[self.i] not in "{,":
            descendant = self.simple_selector()
            self.whitespace()
            out = DescendantSelector(out, descendant)

        return out

    def parse(self) -> List[Tuple[Optional[str], any, Dict[str, str]]]:
        """
        Parse the CSS and return list of (media, selector, body) tuples.

        Returns:
            List of (media_query or None, selector, properties_dict) tuples
        """
        rules = []
        while self.i < len(self.s):
            try:
                self.whitespace()

                # Check for @media rule
                if (
                    self.i < len(self.s)
                    and self.s[self.i : self.i + 6] == "@media"
                ):
                    self.i += 6
                    self.whitespace()
                    self.literal("(")
                    media_feature = self.word()
                    self.literal(":")
                    self.whitespace()
                    media_value = self.word()
                    self.literal(")")
                    self.whitespace()
                    self.literal("{")

                    # Parse rules within @media
                    while self.i < len(self.s) and self.s[self.i] != "}":
                        self.whitespace()
                        if self.s[self.i] == "}":
                            break
                        selector = self.selector()
                        self.literal("{")
                        self.whitespace()
                        body = self.body()
                        self.literal("}")
                        rules.append((media_value, selector, body))

                    self.literal("}")
                else:
                    selector = self.selector()
                    self.literal("{")
                    self.whitespace()
                    body = self.body()
                    self.literal("}")
                    rules.append((None, selector, body))
            except Exception:
                why = self.ignore_until(["}"])
                if why == "}":
                    self.literal("}")
                    self.whitespace()
                else:
                    break
        return rules
