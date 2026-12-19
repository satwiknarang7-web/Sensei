"""Tests for Sensei additions (no network: Gemini and YouTube are not called)."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

# Load Pillow's format plugins now: test_video_reader_dedupe swaps PIL for a stub
# in sys.modules during collection, which breaks plugins loaded lazily later.
Image.init()

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.gpt.prompt_builder import generate_base_prompt  # noqa: E402
from app.sensei import usage  # noqa: E402
from app.sensei.frames import Figure, dhash, select_moments, sharpness  # noqa: E402
from app.sensei.markers import figure_prompt_block, fmt_time, replace_figure_markers  # noqa: E402
from app.sensei.watch import VisualMoment, WatchResult, WatchSection, _fix_offsets, _parts  # noqa: E402
from app.utils.note_helper import replace_content_markers  # noqa: E402
from app.utils.screenshot_marker import extract_screenshot_timestamps  # noqa: E402


def moment(t, importance="high", desc="A diagram"):
    return VisualMoment(t=t, complete_at=t, type="diagram", description=desc, on_screen_text="", importance=importance)


class TestMarkers(unittest.TestCase):
    def test_fmt_time(self):
        self.assertEqual(fmt_time(65), "01:05")
        self.assertEqual(fmt_time(3725), "1:02:05")

    def test_figure_markers_replaced_with_images_and_links(self):
        figs = [
            Figure(id="f_001", t=90, type="diagram", description="TCP handshake", on_screen_text="SYN",
                   importance="high", image_url="/static/screenshots/a.jpg", caption="Three messages"),
            Figure(id="f_002", t=200, type="slide", description="Summary slide", on_screen_text="",
                   importance="low"),
        ]
        md = "Intro\n*Figure-[f_001]\nMore\n*Figure-[f_999]\n*Figure-[f_001]"
        out = replace_figure_markers(md, figs, "abc123")
        self.assertIn("![Figure 1: Three messages](/static/screenshots/a.jpg)", out)
        self.assertIn("https://www.youtube.com/watch?v=abc123&t=90s", out)
        self.assertNotIn("f_999", out)
        self.assertEqual(out.count("![Figure 1"), 1)  # used once
        self.assertNotIn("Summary slide", out)  # low importance, no image -> not appended

    def test_unused_figures_listed_at_end(self):
        figs = [Figure(id="f_001", t=10, type="diagram", description="Unused but important",
                       on_screen_text="", importance="high")]
        out = replace_figure_markers("Notes", figs, "vid")
        self.assertIn("## More figures from the video", out)
        self.assertIn("watch it in the video (00:10)", out)

    def test_prompt_block_lists_ids(self):
        figs = [Figure(id="f_003", t=3700, type="equation", description="Bayes rule", on_screen_text="P(A|B)",
                       importance="high")]
        block = figure_prompt_block(figs)
        self.assertIn("f_003 @ 1:01:40", block)
        self.assertIn("*Figure-[f_XXX]", block)


class TestTimestamps(unittest.TestCase):
    def test_content_markers_support_hours(self):
        out = replace_content_markers("## A *Content-[1:02:03]\n## B *Content-[04:05]", "vid", "youtube")
        self.assertIn("[▶ 1:02:03](https://www.youtube.com/watch?v=vid&t=3723s)", out)
        self.assertIn("[▶ 04:05](https://www.youtube.com/watch?v=vid&t=245s)", out)

    def test_screenshot_markers_support_hours(self):
        self.assertEqual(extract_screenshot_timestamps("*Screenshot-[1:00:01]"), [("*Screenshot-[1:00:01]", 3601)])


class TestPrompt(unittest.TestCase):
    def test_sensei_prompt_is_english_and_has_formats(self):
        p = generate_base_prompt("Title", "00:01 - hello", ["t"], _format=["link", "screenshot"], style="sensei",
                                 extras="FIGURES")
        self.assertIn("You are Sensei", p)
        self.assertIn("*Content-[mm:ss]", p)
        self.assertNotIn("Screenshot-", p)
        self.assertTrue(p.rstrip().endswith("FIGURES"))

    def test_other_styles_unchanged(self):
        p = generate_base_prompt("Title", "00:01 - hello", [], style="minimal")
        self.assertNotIn("You are Sensei", p)


class TestWatchHelpers(unittest.TestCase):
    def test_parts(self):
        os.environ["SENSEI_WATCH_PART_SECONDS"] = "1800"
        self.assertEqual(_parts(None), [None])
        self.assertEqual(_parts(2000), [None])
        self.assertEqual(_parts(5400), [(0, 1800), (1800, 3600), (3600, 5400)])

    def test_fix_relative_offsets(self):
        r = WatchResult(sections=[WatchSection(title="x", start=10, end=100)],
                        visual_moments=[moment(50)], narration=[])
        fixed = _fix_offsets(r, 1800, 3600)
        self.assertEqual(fixed.visual_moments[0].complete_at, 1850)
        self.assertEqual(fixed.sections[0].start, 1810)

    def test_absolute_offsets_left_alone(self):
        r = WatchResult(sections=[], visual_moments=[moment(1900)], narration=[])
        self.assertEqual(_fix_offsets(r, 1800, 3600).visual_moments[0].complete_at, 1900)


class TestFrames(unittest.TestCase):
    def test_select_moments_prefers_high_importance(self):
        os.environ["SENSEI_MAX_FIGURES"] = "2"
        picked = select_moments([moment(30, "low"), moment(10, "high"), moment(20, "medium")])
        self.assertEqual([m.complete_at for m in picked], [10, 20])
        os.environ.pop("SENSEI_MAX_FIGURES")

    def test_sharpness_and_hash(self):
        with tempfile.TemporaryDirectory() as d:
            blank = Path(d) / "blank.png"
            drawn = Path(d) / "drawn.png"
            Image.new("RGB", (320, 180), "white").save(blank)
            im = Image.new("RGB", (320, 180), "white")
            ImageDraw.Draw(im).rectangle([40, 40, 200, 140], outline="black", width=4)
            im.save(drawn)
            self.assertGreater(sharpness(drawn), sharpness(blank))
            self.assertNotEqual(dhash(drawn), dhash(blank))


class TestUsage(unittest.TestCase):
    def test_daily_limit(self):
        with tempfile.TemporaryDirectory() as d:
            usage.USAGE_FILE = Path(d) / "usage.json"
            os.environ["SENSEI_DAILY_VIDEO_LIMIT_SECONDS"] = "100"
            usage.check_and_add(60)
            with self.assertRaises(usage.DailyVideoLimitReached):
                usage.check_and_add(60)
            self.assertEqual(usage.used_today(), 60)
            self.assertEqual(list(json.loads(usage.USAGE_FILE.read_text()).values()), [{"server": 60}])
            os.environ.pop("SENSEI_DAILY_VIDEO_LIMIT_SECONDS")

    def test_each_user_has_their_own_allowance(self):
        from app.sensei.context import acting_as
        with tempfile.TemporaryDirectory() as d:
            usage.USAGE_FILE = Path(d) / "usage.json"
            os.environ["SENSEI_DAILY_VIDEO_LIMIT_SECONDS"] = "100"
            try:
                with acting_as("alice", "key-a"):
                    usage.check_and_add(90)
                with acting_as("bob", "key-b"):
                    usage.check_and_add(90)  # Bob's key has its own allowance
                    with self.assertRaises(usage.DailyVideoLimitReached):
                        usage.check_and_add(20)
                self.assertEqual(usage.used_today("alice"), 90)
                self.assertEqual(usage.used_today("bob"), 90)
            finally:
                os.environ.pop("SENSEI_DAILY_VIDEO_LIMIT_SECONDS")


if __name__ == "__main__":
    unittest.main()
