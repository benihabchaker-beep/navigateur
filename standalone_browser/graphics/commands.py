"""
Graphics paint commands for rendering.
"""

import skia
from .colors import parse_color, parse_blend_mode
from .fonts import get_emoji_font


def is_emoji(char):
    """Check if a character is an emoji."""
    code = ord(char)
    # Common emoji ranges
    emoji_ranges = [
        (
            0x1F300,
            0x1F9FF,
        ),  # Miscellaneous Symbols and Pictographs, Emoticons, etc.
        (0x2600, 0x26FF),  # Miscellaneous Symbols
        (0x2700, 0x27BF),  # Dingbats
        (0x1F600, 0x1F64F),  # Emoticons
        (0x1F680, 0x1F6FF),  # Transport and Map Symbols
        (0x1F1E0, 0x1F1FF),  # Flags
        (0x2300, 0x23FF),  # Miscellaneous Technical
        (0x2B50, 0x2B55),  # Stars and circles
        (0x200D, 0x200D),  # Zero Width Joiner (used in emoji sequences)
        (0xFE0F, 0xFE0F),  # Variation Selector-16 (emoji presentation)
    ]
    for start, end in emoji_ranges:
        if start <= code <= end:
            return True
    return False


class PaintCommand:
    """Base class for all paint commands."""

    def __init__(self, rect):
        self.rect = rect
        self.children = []

    def execute(self, canvas):
        """Execute the paint command on the given canvas."""
        raise NotImplementedError


class DrawText(PaintCommand):
    """Paint command for drawing text."""

    def __init__(self, x1, y1, text, font, color):
        self.font = font
        self.text = text
        self.color = color
        super().__init__(
            skia.Rect.MakeLTRB(
                x1,
                y1,
                x1 + font.measureText(text),
                y1 - font.getMetrics().fAscent + font.getMetrics().fDescent,
            )
        )

    def execute(self, canvas):
        paint = skia.Paint(AntiAlias=True, Color=parse_color(self.color))
        baseline = self.rect.top() - self.font.getMetrics().fAscent

        # Check if text contains emoji characters
        has_emoji = any(is_emoji(c) for c in self.text)

        if has_emoji:
            # Draw character by character, using emoji font for emoji chars
            x = float(self.rect.left())
            emoji_typeface = get_emoji_font()
            emoji_font = skia.Font(emoji_typeface, self.font.getSize())

            for char in self.text:
                if is_emoji(char):
                    # Use emoji font for emoji characters
                    canvas.drawString(char, x, baseline, emoji_font, paint)
                    x += emoji_font.measureText(char)
                else:
                    # Use regular font for non-emoji characters
                    canvas.drawString(char, x, baseline, self.font, paint)
                    x += self.font.measureText(char)
        else:
            # Fast path: no emojis, use regular drawing
            canvas.drawString(
                self.text, float(self.rect.left()), baseline, self.font, paint
            )

    def __repr__(self):
        return "DrawText(text={})".format(self.text)


class DrawRect(PaintCommand):
    """Paint command for drawing filled rectangles."""

    def __init__(self, rect, color):
        super().__init__(rect)
        self.rect = rect
        self.color = color

    def execute(self, canvas):
        paint = skia.Paint(
            Color=parse_color(self.color),
        )
        canvas.drawRect(self.rect, paint)

    def __repr__(self):
        return (
            "DrawRect(top={} left={} " + "bottom={} right={} color={})"
        ).format(
            self.rect.top(),
            self.rect.left(),
            self.rect.bottom(),
            self.rect.right(),
            self.color,
        )


class DrawRRect(PaintCommand):
    """Paint command for drawing rounded rectangles."""

    def __init__(self, rect, radius, color):
        super().__init__(rect)
        self.rrect = skia.RRect.MakeRectXY(rect, radius, radius)
        self.color = color

    def execute(self, canvas):
        paint = skia.Paint(
            Color=parse_color(self.color),
        )
        canvas.drawRRect(self.rrect, paint)

    def __repr__(self):
        return "DrawRRect(rect={}, color={})".format(
            str(self.rrect), self.color
        )


class DrawLine(PaintCommand):
    """Paint command for drawing lines."""

    def __init__(self, x1, y1, x2, y2, color, thickness):
        super().__init__(skia.Rect.MakeLTRB(x1, y1, x2, y2))
        self.color = color
        self.thickness = thickness

    def execute(self, canvas):
        path = (
            skia.Path()
            .moveTo(self.rect.left(), self.rect.top())
            .lineTo(self.rect.right(), self.rect.bottom())
        )
        paint = skia.Paint(
            Color=parse_color(self.color),
            StrokeWidth=self.thickness,
            Style=skia.Paint.kStroke_Style,
        )
        canvas.drawPath(path, paint)

    def __repr__(self):
        return "DrawLine top={} left={} bottom={} right={}".format(
            self.rect.top(),
            self.rect.left(),
            self.rect.bottom(),
            self.rect.right(),
        )


class DrawOutline(PaintCommand):
    """Paint command for drawing outlines/borders."""

    def __init__(self, rect, color, thickness):
        super().__init__(rect)
        self.color = color
        self.thickness = thickness

    def execute(self, canvas):
        paint = skia.Paint(
            Color=parse_color(self.color),
            StrokeWidth=self.thickness,
            Style=skia.Paint.kStroke_Style,
        )
        canvas.drawRect(self.rect, paint)

    def __repr__(self):
        return (
            "DrawOutline(top={} left={} "
            + "bottom={} right={} border_color={} "
            + "thickness={})"
        ).format(
            self.rect.top(),
            self.rect.left(),
            self.rect.bottom(),
            self.rect.right(),
            self.color,
            self.thickness,
        )


def parse_image_rendering(quality):
    """Parse CSS image-rendering quality setting."""
    if quality == "high-quality":
        return skia.SamplingOptions(skia.CubicResampler.Mitchell())
    elif quality == "crisp-edges":
        return skia.SamplingOptions(
            skia.FilterMode.kNearest, skia.MipmapMode.kNone
        )
    else:
        return skia.SamplingOptions(
            skia.FilterMode.kLinear, skia.MipmapMode.kLinear
        )


class DrawImage(PaintCommand):
    """Paint command for drawing images."""

    def __init__(self, image, rect, quality):
        super().__init__(rect)
        self.image = image
        self.quality = parse_image_rendering(quality)

    def execute(self, canvas):
        canvas.drawImageRect(self.image, self.rect, self.quality)

    def __repr__(self):
        return "DrawImage(rect={})".format(self.rect)


class DrawCompositedLayer(PaintCommand):
    """Paint command for drawing composited layers."""

    def __init__(self, composited_layer):
        self.composited_layer = composited_layer
        super().__init__(self.composited_layer.composited_bounds())

    def execute(self, canvas):
        layer = self.composited_layer
        if not layer.surface:
            return
        bounds = layer.composited_bounds()
        layer.surface.draw(canvas, bounds.left(), bounds.top())

    def __repr__(self):
        return "DrawCompositedLayer()"
