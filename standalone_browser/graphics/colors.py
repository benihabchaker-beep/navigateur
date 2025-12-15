"""Color parsing utilities."""

import skia


# Named colors mapping
NAMED_COLORS = {
    "white": "#FFFFFF",
    "black": "#000000",
    "red": "#FF0000",
    "green": "#00FF00",
    "blue": "#0000FF",
    "lightblue": "#ADD8E6",
    "lightgreen": "#90EE90",
    "lightyellow": "#FFFFE0",
    "lightpink": "#FFB6C1",
    "lightcyan": "#E0FFFF",
    "lightcoral": "#F08080",
    "lightsalmon": "#FFA07A",
    "gray": "#808080",
    "grey": "#808080",
    "orange": "#FFA500",
    "orangered": "#FF4500",
    "purple": "#800080",
    "yellow": "#FFFF00",
    "cyan": "#00FFFF",
    "magenta": "#FF00FF",
    "pink": "#FFC0CB",
    "brown": "#A52A2A",
    "navy": "#000080",
    "teal": "#008080",
    "silver": "#C0C0C0",
    "maroon": "#800000",
    "olive": "#808000",
    "lime": "#00FF00",
    "aqua": "#00FFFF",
    "fuchsia": "#FF00FF",
    "darkgray": "#A9A9A9",
    "darkgrey": "#A9A9A9",
    "lightgray": "#D3D3D3",
    "lightgrey": "#D3D3D3",
    "darkblue": "#00008B",
    "darkgreen": "#006400",
    "darkred": "#8B0000",
    "gold": "#FFD700",
    "coral": "#FF7F50",
    "salmon": "#FA8072",
    "tomato": "#FF6347",
    "skyblue": "#87CEEB",
    "violet": "#EE82EE",
    "indigo": "#4B0082",
    "beige": "#F5F5DC",
    "ivory": "#FFFFF0",
    "wheat": "#F5DEB3",
    "tan": "#D2B48C",
    "khaki": "#F0E68C",
    "crimson": "#DC143C",
    "plum": "#DDA0DD",
    "orchid": "#DA70D6",
    "steelblue": "#4682B4",
    "slategray": "#708090",
    "slategrey": "#708090",
}


def parse_color(color):
    """Parse a color string into a Skia Color.

    Args:
        color: Color string (hex, named color, etc.)

    Returns:
        skia.Color object
    """
    if not color:
        return skia.ColorBLACK

    # Normalize color string
    color = color.strip().lower()

    # Handle transparent
    if color == "transparent":
        return skia.Color(0, 0, 0, 0)

    # Handle rgb() and rgba() functions
    if color.startswith("rgb"):
        try:
            # Extract numbers from rgb(r, g, b) or rgba(r, g, b, a)
            import re

            nums = re.findall(r"[\d.]+", color)
            if len(nums) >= 3:
                r = int(float(nums[0]))
                g = int(float(nums[1]))
                b = int(float(nums[2]))
                a = int(float(nums[3]) * 255) if len(nums) > 3 else 255
                return skia.Color(r, g, b, a)
        except:
            pass
        return skia.ColorBLACK

    if color.startswith("#") and len(color) == 7:
        r = int(color[1:3], 16)
        g = int(color[3:5], 16)
        b = int(color[5:7], 16)
        return skia.Color(r, g, b)
    elif color.startswith("#") and len(color) == 9:
        r = int(color[1:3], 16)
        g = int(color[3:5], 16)
        b = int(color[5:7], 16)
        a = int(color[7:9], 16)
        return skia.Color(r, g, b, a)
    elif color.startswith("#") and len(color) == 4:
        # Handle shorthand hex like #FFF
        r = int(color[1], 16) * 17
        g = int(color[2], 16) * 17
        b = int(color[3], 16) * 17
        return skia.Color(r, g, b)
    elif color in NAMED_COLORS:
        return parse_color(NAMED_COLORS[color])
    else:
        print(f"[WARN] Unknown color: {color}, defaulting to black")
        return skia.ColorBLACK


def parse_blend_mode(blend_mode_str):
    """Parse a blend mode string into a Skia BlendMode.

    Args:
        blend_mode_str: Blend mode string

    Returns:
        skia.BlendMode enum value
    """
    if blend_mode_str == "multiply":
        return skia.BlendMode.kMultiply
    elif blend_mode_str == "difference":
        return skia.BlendMode.kDifference
    elif blend_mode_str == "destination-in":
        return skia.BlendMode.kDstIn
    else:
        return skia.BlendMode.kSrcOver
