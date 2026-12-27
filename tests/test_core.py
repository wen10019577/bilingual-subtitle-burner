import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bilingual_subtitle_burner.core import (
    PRESETS, Measurer, Style, build_ass, highlight, parse_srt, split_srt,
    validate_cues, wrap_english,
)

SAMPLE = """1
00:00:01,000 --> 00:00:04,500
我到公司要40分钟
It takes me 40 minutes to get to work.

2
00:00:05,000 --> 00:00:08,000
I spend 40 minutes commuting every single day of the week.
我花40分钟通勤
"""


class ParseTest(unittest.TestCase):
    def test_classifies_lines_by_language(self):
        cues = parse_srt(SAMPLE)
        self.assertEqual(len(cues), 2)
        self.assertEqual(cues[0].zh_lines, ["我到公司要40分钟"])
        self.assertEqual(cues[0].en_lines,
                         ["It takes me 40 minutes to get to work."])
        # Order inside a cue does not matter.
        self.assertEqual(cues[1].zh_lines, ["我花40分钟通勤"])


class HighlightTest(unittest.TestCase):
    def test_longest_phrase_wins(self):
        out = highlight("It takes me 40 minutes.",
                        ["it takes", "it takes me"])
        self.assertEqual(out.count("{\\c&H0B82F5&\\b1}"), 1)
        self.assertIn("It takes me{\\c&HFFFFFF&\\b0}", out)

    def test_case_insensitive(self):
        out = highlight("HOW LONG DOES IT TAKE?", ["how long does it take"])
        self.assertIn("{\\c&H0B82F5&\\b1}HOW LONG DOES IT TAKE{\\c&HFFFFFF&\\b0}?", out)


class WrapTest(unittest.TestCase):
    def test_short_line_unchanged(self):
        m = Measurer(None, 64)
        self.assertEqual(wrap_english("Short line.", m, 1160, []),
                         ["Short line."])

    def test_long_line_wraps_without_shrinking(self):
        m = Measurer(None, 64)  # estimate: 32px per Latin char
        line = " ".join(["word"] * 20)
        wrapped = wrap_english(line, m, 640, [])
        self.assertGreater(len(wrapped), 1)
        for part in wrapped:
            self.assertLessEqual(m.width(part), 640)

    def test_highlight_phrase_not_split(self):
        m = Measurer(None, 64)
        line = "Every morning it takes me forty minutes to get there"
        wrapped = wrap_english(line, m, 900, ["it takes me"])
        self.assertTrue(any("it takes me" in part for part in wrapped))


class BuildAssTest(unittest.TestCase):
    def test_builds_top_and_bottom_dialogue(self):
        cues = parse_srt(SAMPLE)
        ass, stats = build_ass(cues, Style(), ["it takes me", "i spend"])
        self.assertEqual(stats["cues"], 2)
        self.assertEqual(stats["dialogue_lines"], 4)
        self.assertEqual(stats["highlights"], 2)
        self.assertIn("Style: Top, Noto Sans CJK SC, 64", ass)
        self.assertIn(",Top,,0,0,0,,我到公司要40分钟", ass)
        self.assertIn("0:00:01.00", ass)  # SRT ms trimmed to centiseconds

    def test_multiline_cue_uses_ass_line_break(self):
        cues = parse_srt(
            "1\n00:00:01,000 --> 00:00:02,000\n第一行\n第二行\nHello.\n"
        )
        ass, _ = build_ass(cues, Style(), [])
        self.assertIn("第一行\\N第二行", ass)
        self.assertNotIn("\\\\N", ass)

    def test_overwide_chinese_line_rejected(self):
        cues = parse_srt(
            "1\n00:00:01,000 --> 00:00:02,000\n" + "字" * 40 + "\nHello.\n"
        )
        with self.assertRaises(ValueError):
            build_ass(cues, Style(), [])


class SplitSrtTest(unittest.TestCase):
    def test_exports_single_language_tracks(self):
        cues = parse_srt(SAMPLE)
        zh = split_srt(cues, "zh")
        en = split_srt(cues, "en")
        self.assertIn("我到公司要40分钟", zh)
        self.assertNotIn("It takes me", zh)
        self.assertIn("It takes me 40 minutes", en)
        self.assertNotIn("我到公司", en)
        self.assertTrue(zh.startswith("1\n00:00:01,000 --> 00:00:04,500"))

    def test_rejects_unknown_language(self):
        with self.assertRaises(ValueError):
            split_srt(parse_srt(SAMPLE), "fr")


class PresetAndValidateTest(unittest.TestCase):
    def test_vertical_preset_lifts_english_clear_of_platform_ui(self):
        preset = PRESETS["vertical"]
        self.assertEqual((preset["width"], preset["height"]), (1080, 1920))
        self.assertGreaterEqual(preset["bottom_margin"], 300)
        ass, _ = build_ass(parse_srt(SAMPLE), Style(**preset))
        self.assertIn("PlayResX: 1080", ass)
        self.assertIn(f", {preset['bottom_margin']}, 1", ass)

    def test_validate_flags_overlap_and_missing_language(self):
        cues = parse_srt(
            "1\n00:00:01,000 --> 00:00:04,000\n中文\nEnglish.\n\n"
            "2\n00:00:03,000 --> 00:00:05,000\nOnly English here.\n\n"
            "3\n00:00:06,000 --> 00:00:06,000\n中文\nEnglish.\n")
        warnings = validate_cues(cues)
        self.assertTrue(any("overlaps" in w for w in warnings))
        self.assertTrue(any("no Chinese" in w for w in warnings))
        self.assertTrue(any("ends at or before" in w for w in warnings))

    def test_validate_clean_sample(self):
        self.assertEqual(validate_cues(parse_srt(SAMPLE)), [])


if __name__ == "__main__":
    unittest.main()
