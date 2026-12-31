"""Appearance shared by the GTK 4 preview and the GTK 3 caption window."""
import math
import re

import gi
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo

DEFAULTS = {"size": 23, "color": "#FFFFFF", "opacity": 90, "lines": 2}
LIMITS = {"size": (14, 48), "opacity": (0, 100), "lines": (1, 6)}


def validated(values):
    style = DEFAULTS.copy()
    if not isinstance(values, dict):
        return style
    for key, (low, high) in LIMITS.items():
        value = values.get(key)
        if type(value) is int:
            style[key] = min(high, max(low, value))
    color = values.get("color")
    if isinstance(color, str) and re.fullmatch("#[0-9a-fA-F]{6}", color):
        style["color"] = color.upper()
    return style


def height(style, layout=None):
    # Reserve a stable area for rolling text. Some fallback fonts have
    # taller glyphs and line spacing than the default Latin font.
    normal = 30 + math.ceil(1.3 * style["size"]) * style["lines"]
    return max(normal, layout.get_pixel_size()[1] + 16) if layout else normal


def subtitle_layout(context, value, width, style):
    """Show the newest wrapped lines, including for scripts without spaces."""
    layout = Pango.Layout.new(context)
    layout.set_width(width * Pango.SCALE)
    layout.set_alignment(Pango.Alignment.CENTER)
    layout.set_wrap(Pango.WrapMode.WORD_CHAR)
    font = Pango.FontDescription.from_string("Adwaita Sans Semi-Bold")
    font.set_absolute_size(style["size"] * Pango.SCALE)
    layout.set_font_description(font)
    layout.set_text(value, -1)
    extra = layout.get_line_count() - style["lines"]
    if extra > 0:
        # Pango indexes UTF-8 bytes, not Python characters.
        start = layout.get_line_readonly(extra).start_index
        layout.set_text(value.encode()[start:].decode(), -1)
    return layout


def background(cr, x, y, w, h, opacity):
    radius = 15
    for i, (cx, cy) in enumerate(((x+w-radius, y+radius), (x+w-radius, y+h-radius),
                                   (x+radius, y+h-radius), (x+radius, y+radius))):
        cr.arc(cx, cy, radius, (i-1)*math.pi/2, i*math.pi/2)
    cr.close_path()
    cr.set_source_rgba(.045, .04, .07, opacity / 100)
    cr.fill_preserve()
    cr.set_line_width(1)
    cr.set_source_rgba(1, 1, 1, opacity / 500)
    cr.stroke()


def draw_text(cr, layout, x, cy, style):
    y = round(cy - layout.get_pixel_size()[1] / 2)
    # A small shadow keeps light text legible on a transparent background.
    cr.move_to(x, y+1)
    cr.set_source_rgba(0, 0, 0, .65)
    PangoCairo.show_layout(cr, layout)
    cr.move_to(x, y)
    cr.set_source_rgb(*(channel / 255 for channel in bytes.fromhex(style["color"][1:])))
    PangoCairo.show_layout(cr, layout)
