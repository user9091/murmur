"""Caption layout and appearance checks without a display or audio server."""
import unittest

import cairo

import caption_style


class CaptionStyle(unittest.TestCase):
    def test_existing_install_keeps_original_style(self):
        style = caption_style.validated(None)
        self.assertEqual(style, {"color": "#FFFFFF", "size": 23, "opacity": 90, "lines": 2})
        self.assertEqual(caption_style.height(style), 90)
        self.assertIsNot(style, caption_style.DEFAULTS)

    def test_bad_fields_are_bounded_independently(self):
        self.assertEqual(caption_style.validated({
            "size": True, "color": "#FFxy12", "opacity": -1, "lines": 99, "other": "ignored"
        }), {"size": 23, "color": "#FFFFFF", "opacity": 0, "lines": 6})
        self.assertEqual(caption_style.validated({"color": "#fEdcBa"})["color"], "#FEDCBA")

    def test_newest_lines_and_unicode(self):
        cr = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 760, 440))
        context = caption_style.PangoCairo.create_context(cr)
        for limit in range(1, 7):
            style = caption_style.validated({"size": 48, "lines": limit})
            layout = caption_style.subtitle_layout(context, "語" * 80 + "終", 320, style)
            self.assertEqual(layout.get_line_count(), limit)
            self.assertTrue(layout.get_text().endswith("終"))
            self.assertLessEqual(layout.get_pixel_size()[1] + 16, caption_style.height(style, layout))

    def test_background_can_be_fully_transparent(self):
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 240, 90)
        cr = cairo.Context(surface)
        caption_style.background(cr, 0, 0, 240, 90, 0)
        surface.flush()
        self.assertFalse(any(surface.get_data()))
        style = caption_style.validated({"color": "#FF0000", "opacity": 0})
        context = caption_style.PangoCairo.create_context(cr)
        layout = caption_style.subtitle_layout(context, "Subtitles", 216, style)
        caption_style.draw_text(cr, layout, 12, 45, style)
        surface.flush()
        self.assertTrue(any(surface.get_data()))
