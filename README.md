# Bilingual Subtitle Burner

Turn a bilingual (Chinese/English) SRT file into a styled ASS subtitle file —
and optionally burn it straight into a video with ffmpeg.

Built for a daily bilingual English-learning video workflow, and used in
production for 150+ published episodes. The layout is the one that survived
real viewer feedback: over busy artwork, plain subtitles disappear, so both
lines sit on a semi-transparent black backing.

![Burned-in bilingual subtitles: gold Chinese on top, highlighted English at the bottom](docs/preview.jpg)

- **Chinese line on top**, bold gold, large enough to read on a phone
- **English line at the bottom**, white
- **Target phrases highlighted** in orange, so learners spot the pattern
- **Never shrinks the font to fit** — lines are measured with real font
  metrics and re-wrapped at word boundaries instead
- **Phrase-aware wrapping** — a highlighted phrase is never split across
  lines, which would break the highlight
- **Font cmap check** — verifies every Chinese character actually exists in
  your chosen font before rendering, so you never burn blank boxes

## Install

Requires Python 3.10+, Pillow, and ffmpeg (only for burning). fontTools is
needed only for `--check-cmap`.

```bash
pip install .
# or run without installing:
PYTHONPATH=src python3 -m bilingual_subtitle_burner --help
```

## Usage

Your SRT has one Chinese line and one English line per cue, in either order:

```srt
1
00:00:01,000 --> 00:00:04,500
我到公司要40分钟
It takes me 40 minutes to get to work.
```

Build the ASS file, highlighting the phrases you are teaching:

```bash
bilingual-subtitle-burner episode.srt -o episode.ass \
    --highlight "it takes me" --highlight "i spend"
```

Or keep the phrases in a file, one per line:

```bash
bilingual-subtitle-burner examples/sample.srt -o sample.ass \
    --highlight-file examples/highlights.txt
```

Check font coverage and burn into a video in one go:

```bash
bilingual-subtitle-burner episode.srt -o episode.ass \
    --highlight-file highlights.txt \
    --zh-font-path /usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc \
    --zh-font-index 2 --check-cmap \
    --en-font-path ~/.fonts/ZCOOLXiaoWei-Regular.ttf \
    --burn raw.mp4 --burn-output final.mp4
```

Vertical video (Douyin/TikTok/Reels) uses a preset that lifts the English
line clear of the caption and button overlays platforms draw over the bottom
of the frame; `--check` warns about overlapping or single-language cues
before you render:

```bash
bilingual-subtitle-burner episode.srt --preset vertical --check \
    --highlight-file highlights.txt --burn raw.mp4 --burn-output final.mp4
```

## Options

| Option | Default | Meaning |
|---|---|---|
| `--preset` | landscape | `landscape` 1280x720, `vertical` 1080x1920 (English lifted clear of platform UI), `square` 1080x1080 |
| `--width` / `--height` | preset | Video resolution the ASS is authored for; overrides the preset |
| `--top-margin` / `--bottom-margin` | preset | Pixels from the top/bottom edge to the Chinese/English line |
| `--check` | off | Warn about overlapping, empty, or single-language cues |
| `--font-size` | 64 | Subtitle font size; lines wrap instead of shrinking |
| `--margin` | 60 | Left/right margin in pixels |
| `--zh-font-name` / `--en-font-name` | Noto Sans CJK SC / ZCOOL XiaoWei | Font names written into the ASS styles |
| `--zh-font-path` / `--en-font-path` | — | Font files used to measure line widths accurately |
| `--zh-font-index` / `--en-font-index` | 0 | Face index when the font path is a TTC |
| `--check-cmap` | off | Fail if any CJK character is missing from `--zh-font-path` |
| `--burn` / `--burn-output` | — | Burn subtitles into a video with ffmpeg |
| `--fonts-dir` | — | Font directory passed to ffmpeg/libass |
| `--export-zh` / `--export-en` | — | Also write each language as a standalone SRT track (e.g. for YouTube) |

Without `--zh-font-path` / `--en-font-path`, line widths are estimated per
character. Passing real font files is recommended: proportional Latin fonts
and full-width CJK fonts measure very differently from any estimate.

## Why the cmap check exists

Display fonts often cover only a few thousand CJK glyphs. A character outside
the font renders as a blank or a box — and you usually find out after the
video is published. `--check-cmap` reads the font's cmap with fontTools and
lists every subtitle character the font lacks, before you render anything.

## Development

```bash
python3 -m unittest discover -s tests -v
```

## 中文说明

把中英双语 SRT 转成带样式的 ASS 字幕，并可直接用 ffmpeg 烧进视频。
中文金字置顶、英文白字置底、目标短语橙色高亮，两行都带半透明黑衬底，
在花哨的画面上也看得清。字号不缩小：行太宽就按真实字体宽度测量后换行，
且不会把高亮短语拆到两行。`--check-cmap` 会在烧录前核对每个汉字都在
所选字体里，避免烧出空白字。这个工具来自每天更新的双语英语教学视频
工作流，已用于 150 多期已发布视频。

## License

MIT
