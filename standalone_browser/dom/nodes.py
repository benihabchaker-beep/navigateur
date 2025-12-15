"""DOM node classes."""

from typing import List, Dict, Optional, Any


class Text:
    """
    Represents a text node in the DOM tree.
    
    Attributes:
        text: The text content
        parent: Parent Element node
        children: Always empty list for Text nodes
        style: Computed CSS styles
        animations: CSS animations
        is_focused: Whether this node has focus
        layout_object: Associated layout object
    """
    
    def __init__(self, text: str, parent: Optional['Element']):
        self.text = text
        self.children: List = []
        self.parent = parent
        self.style: Dict[str, str] = {}
        self.animations: Dict[str, Any] = {}
        self.is_focused = False
        self.layout_object: Optional[Any] = None

    def __repr__(self) -> str:
        return repr(self.text)


class Element:
    """
    Represents an HTML element in the DOM tree.
    
    Attributes:
        tag: HTML tag name
        attributes: Dictionary of HTML attributes
        children: List of child nodes
        parent: Parent Element node
        style: Computed CSS styles
        animations: CSS animations
        is_focused: Whether this element has focus
        layout_object: Associated layout object
        image: Skia image for <img> elements
        encoded_data: Raw image data for <img> elements
        frame: Frame object for <iframe> elements
    """
    
    def __init__(self, tag: str, attributes: Dict[str, str], parent: Optional['Element']):
        self.tag = tag
        self.attributes = attributes
        self.children: List = []
        self.parent = parent
        self.style: Dict[str, str] = {}
        self.animations: Dict[str, Any] = {}
        self.is_focused = False
        self.layout_object: Optional[Any] = None
        
        # For images
        self.image: Optional[Any] = None
        self.encoded_data: Optional[bytes] = None
        
        # For iframes
        self.frame: Optional[Any] = None

    def __repr__(self) -> str:
        attrs = [f' {k}="{v}"' for k, v in self.attributes.items()]
        attr_str = "".join(attrs)
        return f"<{self.tag}{attr_str}>"
