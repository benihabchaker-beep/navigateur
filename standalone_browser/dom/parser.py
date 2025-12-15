"""HTML parser for building the DOM tree."""

from typing import List, Optional
from .nodes import Text, Element


class AttributeParser:
    """Parser for HTML tag attributes with proper quote handling."""

    def __init__(self, s: str):
        self.s = s
        self.i = 0

    def whitespace(self):
        """Skip whitespace characters."""
        while self.i < len(self.s) and self.s[self.i].isspace():
            self.i += 1

    def literal(self, literal: str) -> bool:
        """Try to match a literal character."""
        if self.i < len(self.s) and self.s[self.i] == literal:
            self.i += 1
            return True
        return False

    def word(self, allow_quotes: bool = False) -> str:
        """Parse a word, optionally allowing quoted strings."""
        start = self.i
        quote_char = None  # Track which quote character opened the string
        while self.i < len(self.s):
            cur = self.s[self.i]
            if quote_char:
                # Inside a quoted string - only the matching quote ends it
                if cur == quote_char:
                    self.i += 1  # consume closing quote
                    return self.s[
                        start + 1 : self.i - 1
                    ]  # return content without quotes
                else:
                    self.i += 1
            elif allow_quotes and cur in "\"'":
                # Start of quoted string
                quote_char = cur
                self.i += 1
            elif not cur.isspace() and cur not in "=\"'":
                self.i += 1
            else:
                break
        if self.i == start:
            self.i = len(self.s)
            return ""
        return self.s[start : self.i]

    def parse(self) -> tuple:
        """Parse tag and attributes from a tag string."""
        attributes = {}
        tag = None

        tag = self.word().casefold()
        while self.i < len(self.s):
            self.whitespace()
            key = self.word()
            if self.literal("="):
                value = self.word(allow_quotes=True)
                attributes[key.casefold()] = value
            else:
                attributes[key.casefold()] = ""
        return (tag, attributes)


class HTMLParser:
    """
    Parser for HTML documents that builds a DOM tree.

    Handles implicit tags, self-closing tags, and malformed HTML.
    """

    SELF_CLOSING_TAGS = [
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    ]

    HEAD_TAGS = [
        "base",
        "basefont",
        "bgsound",
        "noscript",
        "link",
        "meta",
        "title",
        "style",
        "script",
    ]

    def __init__(self, body: str):
        self.body = body
        self.unfinished: List[Element] = []

    def parse(self) -> Element:
        """Parse the HTML and return the root element."""
        text = ""
        in_tag = False
        for c in self.body:
            if c == "<":
                in_tag = True
                if text:
                    self.add_text(text)
                text = ""
            elif c == ">":
                in_tag = False
                self.add_tag(text)
                text = ""
            else:
                text += c
        if not in_tag and text:
            self.add_text(text)
        return self.finish()

    def get_attributes(self, text: str) -> tuple:
        """Parse attributes from tag text."""
        return AttributeParser(text).parse()

    def add_text(self, text: str):
        """Add a text node to the tree."""
        if text.isspace():
            return
        self.implicit_tags(None)
        parent = self.unfinished[-1]
        node = Text(text, parent)
        parent.children.append(node)

    def add_tag(self, tag: str):
        """Add an element tag to the tree."""
        tag, attributes = self.get_attributes(tag)
        if tag.startswith("!"):
            return
        self.implicit_tags(tag)

        if tag.startswith("/"):
            if len(self.unfinished) == 1:
                return
            node = self.unfinished.pop()
            parent = self.unfinished[-1]
            parent.children.append(node)
        elif tag in self.SELF_CLOSING_TAGS:
            parent = self.unfinished[-1]
            node = Element(tag, attributes, parent)
            parent.children.append(node)
        else:
            parent = self.unfinished[-1] if self.unfinished else None
            node = Element(tag, attributes, parent)
            self.unfinished.append(node)

    def implicit_tags(self, tag: Optional[str]):
        """Add implicit HTML tags as needed."""
        while True:
            open_tags = [node.tag for node in self.unfinished]
            if open_tags == [] and tag != "html":
                self.add_tag("html")
            elif open_tags == ["html"] and tag not in [
                "head",
                "body",
                "/html",
            ]:
                if tag in self.HEAD_TAGS:
                    self.add_tag("head")
                else:
                    self.add_tag("body")
            elif (
                open_tags == ["html", "head"]
                and tag not in ["/head"] + self.HEAD_TAGS
            ):
                self.add_tag("/head")
            else:
                break

    def finish(self) -> Element:
        """Finish parsing and return the root element."""
        if not self.unfinished:
            self.implicit_tags(None)
        while len(self.unfinished) > 1:
            node = self.unfinished.pop()
            parent = self.unfinished[-1]
            parent.children.append(node)
        return self.unfinished.pop()


def print_tree(node, indent: int = 0):
    """Print a DOM tree for debugging."""
    print(" " * indent, node)
    for child in node.children:
        print_tree(child, indent + 2)
