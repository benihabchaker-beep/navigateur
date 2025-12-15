"""
Font management and text rendering utilities.
"""

import skia


# Font cache
FONTS = {}

# Emoji font typeface (cached)
EMOJI_FONT = None


def get_emoji_font():
    """Get the emoji font typeface."""
    global EMOJI_FONT
    if EMOJI_FONT is None:
        # Try to find an emoji font on the system
        fm = skia.FontMgr()
        # Common emoji font names on different systems
        emoji_font_names = [
            "Noto Color Emoji",  # Linux/Android
            "Apple Color Emoji",  # macOS
            "Segoe UI Emoji",  # Windows
            "Noto Emoji",  # Fallback
            "Symbola",  # Another fallback
        ]
        for font_name in emoji_font_names:
            typeface = fm.matchFamilyStyle(font_name, skia.FontStyle.Normal())
            if typeface:
                EMOJI_FONT = typeface
                break
        # If no emoji font found, use default
        if EMOJI_FONT is None:
            EMOJI_FONT = skia.Typeface("Arial", skia.FontStyle.Normal())
    return EMOJI_FONT


def get_font(size, weight, style):
    """Get or create a font with the specified properties."""
    key = (weight, style)
    if key not in FONTS:
        if weight == "bold":
            skia_weight = skia.FontStyle.kBold_Weight
        else:
            skia_weight = skia.FontStyle.kNormal_Weight
        if style == "italic":
            skia_style = skia.FontStyle.kItalic_Slant
        else:
            skia_style = skia.FontStyle.kUpright_Slant
        skia_width = skia.FontStyle.kNormal_Width
        style_info = skia.FontStyle(skia_weight, skia_width, skia_style)
        font = skia.Typeface("Arial", style_info)
        FONTS[key] = font
    return skia.Font(FONTS[key], size)


def linespace(font):
    """Get the line spacing for a font."""
    metrics = font.getMetrics()
    return metrics.fDescent - metrics.fAscent
