"""
CSS animation support.
"""

from ..utils.config import REFRESH_RATE_SEC


def parse_transition(value):
    """Parse CSS transition property."""
    properties = {}
    if not value: 
        return properties
    for item in value.split(","):
        property, duration = item.split(" ", 1)
        frames = int(float(duration[:-1]) / REFRESH_RATE_SEC)
        properties[property] = frames
    return properties


def diff_styles(old_style, new_style):
    """Compute style transitions between old and new styles."""
    transitions = {}
    for property, num_frames in \
        parse_transition(new_style.get("transition")).items():
        if property not in old_style: 
            continue
        if property not in new_style: 
            continue
        old_value = old_style[property]
        new_value = new_style[property]
        if old_value == new_value: 
            continue
        transitions[property] = \
            (old_value, new_value, num_frames)

    return transitions


class NumericAnimation:
    """Numeric property animation (for opacity, etc.)."""
    
    def __init__(self, old_value, new_value, num_frames):
        self.old_value = float(old_value)
        self.new_value = float(new_value)
        self.num_frames = num_frames

        self.frame_count = 1
        total_change = self.new_value - self.old_value
        self.change_per_frame = total_change / num_frames

    def animate(self):
        """Advance the animation and return the current value."""
        self.frame_count += 1
        if self.frame_count >= self.num_frames: 
            return
        current_value = self.old_value + \
            self.change_per_frame * self.frame_count
        return str(current_value)

    def __repr__(self):
        return ("NumericAnimation(" + \
            "old_value={old_value}, change_per_frame={change_per_frame}, " + \
            "num_frames={num_frames})").format(
            old_value=self.old_value,
            change_per_frame=self.change_per_frame,
            num_frames=self.num_frames)
