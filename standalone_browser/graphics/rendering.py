"""
Rendering utilities for paint tree generation and visual effects.
"""

import skia
from .effects import Blend, Transform, parse_transform
from .commands import DrawRRect


def paint_tree(layout_object, display_list):
    """Build the paint tree from a layout tree."""
    cmds = layout_object.paint()

    # Handle iframes
    if hasattr(layout_object, 'node') and \
        hasattr(layout_object.node, 'frame') and \
        layout_object.node.frame and \
        layout_object.node.frame.loaded:
        paint_tree(layout_object.node.frame.document, cmds)
    else:
        for child in layout_object.children:
            paint_tree(child, cmds)

    cmds = layout_object.paint_effects(cmds)
    display_list.extend(cmds)


def paint_visual_effects(node, cmds, rect):
    """Apply visual effects (opacity, blend mode, transform, clipping) to paint commands."""
    opacity = float(node.style.get("opacity", "1.0"))
    blend_mode = node.style.get("mix-blend-mode")
    translation = parse_transform(
        node.style.get("transform", ""))

    if node.style.get("overflow", "visible") == "clip":
        border_radius = float(node.style.get("border-radius", "0px")[:-2])
        if not blend_mode:
            blend_mode = "source-over"
        cmds.append(Blend(1.0, "destination-in", None, [
            DrawRRect(rect, border_radius, "white")
        ]))

    blend_op = Blend(opacity, blend_mode, node, cmds)
    node.blend_op = blend_op
    return [Transform(translation, rect, node, [blend_op])]
