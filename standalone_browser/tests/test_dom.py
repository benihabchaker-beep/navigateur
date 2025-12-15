"""Tests for DOM module."""

import pytest
from standalone_browser.dom.nodes import Element, Text
from standalone_browser.dom.parser import HTMLParser
from standalone_browser.dom.tree import tree_to_list


class TestDOMNodes:
    """Tests for DOM node classes."""
    
    def test_element_creation(self):
        """Test creating an Element."""
        elem = Element("div", {"class": "container"}, None)
        assert elem.tag == "div"
        assert elem.attributes == {"class": "container"}
        assert elem.children == []
    
    def test_text_creation(self):
        """Test creating a Text node."""
        text = Text("Hello, world!", None)
        assert text.text == "Hello, world!"
        assert text.children == []
    
    def test_element_hierarchy(self):
        """Test parent-child relationships."""
        parent = Element("div", {}, None)
        child = Element("span", {}, parent)
        parent.children.append(child)
        
        assert child.parent == parent
        assert len(parent.children) == 1
        assert parent.children[0] == child


class TestHTMLParser:
    """Tests for HTML parser."""
    
    def test_parse_simple_html(self):
        """Test parsing simple HTML."""
        html = "<html><body><p>Hello</p></body></html>"
        root = HTMLParser(html).parse()
        
        assert root.tag == "html"
        assert len(root.children) > 0
    
    def test_parse_with_attributes(self):
        """Test parsing HTML with attributes."""
        html = '<div class="test" id="main">Content</div>'
        root = HTMLParser(html).parse()
        
        # Find the div element
        elements = [node for node in tree_to_list(root, []) 
                   if isinstance(node, Element) and node.tag == "div"]
        assert len(elements) > 0
        div = elements[0]
        assert div.attributes.get("class") == "test"
        assert div.attributes.get("id") == "main"
    
    def test_parse_nested_elements(self):
        """Test parsing nested HTML elements."""
        html = "<div><p>Paragraph <strong>bold</strong> text</p></div>"
        root = HTMLParser(html).parse()
        
        # Verify structure
        assert root is not None
        assert len(tree_to_list(root, [])) > 1


class TestTreeUtilities:
    """Tests for tree utility functions."""
    
    def test_tree_to_list(self):
        """Test converting tree to list."""
        root = Element("html", {}, None)
        body = Element("body", {}, root)
        p = Element("p", {}, body)
        text = Text("Hello", p)
        
        root.children = [body]
        body.children = [p]
        p.children = [text]
        
        node_list = tree_to_list(root, [])
        assert len(node_list) == 4
        assert root in node_list
        assert body in node_list
        assert p in node_list
        assert text in node_list
