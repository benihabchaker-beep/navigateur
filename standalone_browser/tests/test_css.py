"""Tests for CSS module."""

import pytest
from standalone_browser.css.parser import CSSParser
from standalone_browser.css.selectors import TagSelector, DescendantSelector
from standalone_browser.dom.nodes import Element


class TestCSSParser:
    """Tests for CSS parser."""
    
    def test_parse_simple_rule(self):
        """Test parsing a simple CSS rule."""
        css = "p { color: red; }"
        rules = CSSParser(css).parse()
        
        assert len(rules) > 0
        media, selector, body = rules[0]
        assert body.get("color") == "red"
    
    def test_parse_multiple_properties(self):
        """Test parsing multiple properties."""
        css = "div { color: blue; font-size: 16px; }"
        rules = CSSParser(css).parse()
        
        assert len(rules) > 0
        media, selector, body = rules[0]
        assert body.get("color") == "blue"
        assert body.get("font-size") == "16px"
    
    def test_parse_descendant_selector(self):
        """Test parsing descendant selectors."""
        css = "div p { color: green; }"
        rules = CSSParser(css).parse()
        
        assert len(rules) > 0
        media, selector, body = rules[0]
        assert isinstance(selector, DescendantSelector)


class TestSelectors:
    """Tests for CSS selectors."""
    
    def test_tag_selector_match(self):
        """Test tag selector matching."""
        selector = TagSelector("div")
        elem = Element("div", {}, None)
        
        assert selector.matches(elem)
    
    def test_tag_selector_no_match(self):
        """Test tag selector not matching."""
        selector = TagSelector("div")
        elem = Element("span", {}, None)
        
        assert not selector.matches(elem)
    
    def test_descendant_selector_match(self):
        """Test descendant selector matching."""
        parent_sel = TagSelector("div")
        child_sel = TagSelector("p")
        selector = DescendantSelector(parent_sel, child_sel)
        
        div = Element("div", {}, None)
        p = Element("p", {}, div)
        div.children = [p]
        
        assert selector.matches(p)
    
    def test_selector_priority(self):
        """Test selector priority calculation."""
        tag_sel = TagSelector("div")
        desc_sel = DescendantSelector(TagSelector("div"), TagSelector("p"))
        
        # Descendant selector should have higher priority
        assert desc_sel.priority > tag_sel.priority
