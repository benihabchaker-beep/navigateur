"""Accessibility support for screen readers."""

from .tree import AccessibilityNode, FrameAccessibilityNode, speak_text

__all__ = ['AccessibilityNode', 'FrameAccessibilityNode', 'speak_text']
