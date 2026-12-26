# Changelog

## Unreleased

- `--export-zh` / `--export-en`: write each language as a standalone SRT
  track for platforms that take separate subtitle tracks (e.g. YouTube),
  alongside the burned-in bilingual version.
- README preview image.

## 0.1.0

- Initial release, extracted from a daily bilingual English-learning video
  workflow (150+ published episodes).
- Bilingual SRT parsing with per-cue language detection.
- Styled ASS output: Chinese gold on top, English white at the bottom,
  semi-transparent backing, orange phrase highlighting.
- Font-metric line wrapping that never shrinks the font and never splits a
  highlighted phrase.
- Optional font cmap verification for CJK glyph coverage.
- Optional ffmpeg burn-in.
