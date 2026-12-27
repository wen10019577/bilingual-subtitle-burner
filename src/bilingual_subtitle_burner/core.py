"""Core logic: parse a bilingual SRT, build a styled ASS, optionally burn it.

The layout this tool produces comes from a daily bilingual English-learning
video workflow: the Chinese line sits at the top of the frame in bold gold,
the English line at the bottom in white, both on a semi-transparent black
backing so they stay readable over busy artwork. Target phrases in the
English line are highlighted in orange.

Two rules are enforced mechanically instead of by eyeballing frames:

1. Never shrink the font to fit. Lines are measured with real font metrics
   (Pillow) and re-wrapped at word boundaries when they exceed the usable
   width. Wrapping is phrase-aware: a highlighted phrase is never split
   across lines, because that would break the highlight.
2. Never burn a glyph the font does not have. ``check_cmap`` verifies every
   CJK character in the subtitles exists in the chosen font's cmap, which
   catches the classic "blank box / missing character" failure before render.
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
TIMING_RE = re.compile(
    r"(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})"
)

HIGHLIGHT_OPEN = "{\\c&H0B82F5&\\b1}"   # orange #F5820B, bold (ASS BGR order)
HIGHLIGHT_CLOSE = "{\\c&HFFFFFF&\\b0}"  # back to white, normal weight
ASS_LINE_BREAK = "\\N"  # ASS hard line break inside one dialogue event


@dataclass
class Cue:
    start: str  # SRT timestamp HH:MM:SS,mmm
    end: str
    zh_lines: list[str] = field(default_factory=list)
    en_lines: list[str] = field(default_factory=list)


@dataclass
class Style:
    width: int = 1280
    height: int = 720
    font_size: int = 64
    margin: int = 60
    zh_font_name: str = "Noto Sans CJK SC"
    en_font_name: str = "ZCOOL XiaoWei"
    zh_font_path: str | None = None   # for measuring; falls back to estimate
    en_font_path: str | None = None
    zh_font_index: int = 0            # TTC face index, if zh_font_path is a TTC
    en_font_index: int = 0
    top_margin: int = 40              # px from the top edge (Chinese line)
    bottom_margin: int = 45           # px from the bottom edge (English line);
                                      # raise it to clear platform UI on
                                      # vertical video (captions, buttons)

    @property
    def max_line_width(self) -> int:
        return self.width - 2 * self.margin


def parse_srt(text: str) -> list[Cue]:
    """Parse a bilingual SRT. Each cue may contain Chinese and English lines
    in any order; lines are classified by whether they contain CJK chars."""
    cues: list[Cue] = []
    blocks = re.split(r"\n\s*\n", text.strip())
    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        timing_at = next(
            (i for i, ln in enumerate(lines) if TIMING_RE.search(ln)), None
        )
        if timing_at is None:
            continue
        m = TIMING_RE.search(lines[timing_at])
        cue = Cue(start=m.group(1), end=m.group(2))
        for ln in lines[timing_at + 1:]:
            if CJK_RE.search(ln):
                cue.zh_lines.append(ln)
            else:
                cue.en_lines.append(ln)
        cues.append(cue)
    return cues


class Measurer:
    """Measures rendered line width. Uses Pillow with a real font file when
    available; otherwise falls back to a per-character estimate."""

    def __init__(self, font_path: str | None, size: int, index: int = 0):
        self.size = size
        self._font = None
        if font_path and Path(font_path).exists():
            from PIL import ImageFont

            self._font = ImageFont.truetype(font_path, size, index=index)

    def width(self, text: str) -> float:
        if self._font is not None:
            return self._font.getlength(text)
        return sum(
            self.size if CJK_RE.match(ch) else self.size * 0.5 for ch in text
        )


def _phrase_split_point(cur_words: list[str], next_word: str,
                        phrases: list[str]) -> int | None:
    """If appending ``next_word`` would split a highlighted phrase across
    lines, return how many trailing words of ``cur_words`` belong to that
    phrase (so they can move to the next line together)."""
    strip = lambda w: w.lower().strip(".,!?\"'")
    for phrase in phrases:
        pw = phrase.lower().split()
        for k in range(len(pw) - 1, 0, -1):
            if len(cur_words) >= k and \
                    [strip(w) for w in cur_words[-k:]] == pw[:k] and \
                    strip(next_word) == pw[k]:
                return k
    return None


def wrap_english(line: str, measurer: Measurer, max_width: float,
                 phrases: list[str]) -> list[str]:
    """Wrap an over-wide English line at word boundaries. The font size is
    never reduced; highlighted phrases are kept intact on one line."""
    if measurer.width(line) <= max_width:
        return [line]
    out: list[str] = []
    cur = ""
    for word in line.split(" "):
        trial = f"{cur} {word}".strip()
        if measurer.width(trial) <= max_width:
            cur = trial
            continue
        if not cur:
            cur = word
            continue
        k = _phrase_split_point(cur.split(" "), word, phrases)
        if k:
            keep = " ".join(cur.split(" ")[:-k])
            if keep:
                out.append(keep)
                cur = " ".join(cur.split(" ")[-k:] + [word])
                continue
        out.append(cur)
        cur = word
    if cur:
        out.append(cur)
    return out


def highlight(text: str, phrases: list[str]) -> str:
    if not phrases:
        return text
    pattern = re.compile(
        "(?:" + "|".join(
            re.escape(p) for p in sorted(phrases, key=len, reverse=True)
        ) + ")",
        re.I,
    )
    return pattern.sub(
        lambda m: HIGHLIGHT_OPEN + m.group(0) + HIGHLIGHT_CLOSE, text
    )


def _ass_time(srt_time: str) -> str:
    h, m, rest = srt_time.split(":")
    sec, ms = rest.split(",")
    return f"{int(h)}:{m}:{sec}.{ms[:2]}"


def build_ass(cues: list[Cue], style: Style,
              phrases: list[str] | None = None) -> tuple[str, dict]:
    """Return (ASS document, stats). Raises ValueError if a Chinese line is
    wider than the usable width, so the caller can split it in the SRT."""
    phrases = phrases or []
    en_measurer = Measurer(style.en_font_path, style.font_size,
                           style.en_font_index)
    zh_measurer = Measurer(style.zh_font_path, style.font_size,
                           style.zh_font_index)
    header = f"""[Script Info]
Title: Bilingual subtitles - ZH gold top / EN white bottom, semi-transparent backing
ScriptType: v4.00+
PlayResX: {style.width}
PlayResY: {style.height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Top, {style.zh_font_name}, {style.font_size}, &H0000CCFF, &H00FFFFFF, &H80000000, &H00000000, -1, 0, 0, 0, 100, 100, 0, 0, 3, 6, 0, 8, {style.margin}, {style.margin}, {style.top_margin}, 1
Style: Bottom, {style.en_font_name}, {style.font_size}, &H00FFFFFF, &H00D8D2C8, &H80000000, &H00000000, 1, 0, 0, 0, 100, 100, 0, 0, 3, 6, 0, 2, {style.margin}, {style.margin}, {style.bottom_margin}, 1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events: list[str] = []
    highlights = 0
    rewrapped = 0
    for cue in cues:
        for ln in cue.zh_lines:
            if zh_measurer.width(ln) > style.max_line_width:
                raise ValueError(
                    f"Chinese line too wide at {style.font_size}pt "
                    f"({zh_measurer.width(ln):.0f}px > "
                    f"{style.max_line_width}px): {ln!r}. "
                    "Split it in the SRT; the font size is never shrunk."
                )
        en_lines: list[str] = []
        for ln in cue.en_lines:
            wrapped = wrap_english(ln, en_measurer, style.max_line_width,
                                   phrases)
            if len(wrapped) > 1:
                rewrapped += 1
            en_lines.extend(wrapped)
        rendered = []
        for ln in en_lines:
            hl = highlight(ln, phrases)
            highlights += hl.count(HIGHLIGHT_OPEN)
            rendered.append(hl)
        if cue.zh_lines:
            events.append(
                f"Dialogue: 0,{_ass_time(cue.start)},{_ass_time(cue.end)},"
                f"Top,,0,0,0,,{ASS_LINE_BREAK.join(cue.zh_lines)}"
            )
        if rendered:
            events.append(
                f"Dialogue: 0,{_ass_time(cue.start)},{_ass_time(cue.end)},"
                f"Bottom,,0,0,0,,{ASS_LINE_BREAK.join(rendered)}"
            )
    stats = {
        "cues": len(cues),
        "dialogue_lines": len(events),
        "highlights": highlights,
        "rewrapped_lines": rewrapped,
    }
    return header + "\n".join(events) + "\n", stats


def check_cmap(cues: list[Cue], font_path: str, index: int = 0) -> list[str]:
    """Return CJK characters used in the subtitles that the font lacks.
    Requires fontTools. An empty list means every glyph will render."""
    from fontTools.ttLib import TTCollection, TTFont

    chars = sorted({
        ch for cue in cues for ln in cue.zh_lines
        for ch in ln if CJK_RE.match(ch)
    })
    if font_path.lower().endswith(".ttc"):
        font = TTCollection(font_path).fonts[index]
    else:
        font = TTFont(font_path)
    cmap = font.getBestCmap()
    return [ch for ch in chars if ord(ch) not in cmap]


def split_srt(cues: list[Cue], lang: str) -> str:
    """Export one language as its own SRT track.

    Platforms such as YouTube take separate subtitle tracks per language,
    while the burned-in version uses both at once. ``lang`` is "zh" or "en".
    Cues without a line in that language are skipped and numbering is
    regenerated.
    """
    if lang not in ("zh", "en"):
        raise ValueError(f"lang must be 'zh' or 'en', got {lang!r}")
    blocks: list[str] = []
    for cue in cues:
        lines = cue.zh_lines if lang == "zh" else cue.en_lines
        if not lines:
            continue
        blocks.append(
            f"{len(blocks) + 1}\n{cue.start} --> {cue.end}\n"
            + "\n".join(lines)
        )
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def burn(video: str, ass_path: str, output: str,
         fonts_dir: str | None = None) -> None:
    """Burn an ASS file into a video with ffmpeg (libass)."""
    vf = f"ass={ass_path}"
    if fonts_dir:
        vf += f":fontsdir={fonts_dir}"
    cmd = [
        "ffmpeg", "-y", "-i", video,
        "-vf", vf,
        "-c:v", "libx264", "-crf", "18", "-preset", "medium",
        "-c:a", "copy", output,
    ]
    subprocess.run(cmd, check=True)


# Canvas presets matching the formats bilingual creators actually publish.
# The vertical preset lifts the English line well clear of the caption and
# button overlays short-video platforms draw over the bottom of the frame.
PRESETS: dict[str, dict] = {
    "landscape": {"width": 1280, "height": 720, "font_size": 64,
                  "margin": 60, "top_margin": 40, "bottom_margin": 45},
    "vertical": {"width": 1080, "height": 1920, "font_size": 58,
                 "margin": 56, "top_margin": 120, "bottom_margin": 340},
    "square": {"width": 1080, "height": 1080, "font_size": 58,
               "margin": 56, "top_margin": 64, "bottom_margin": 120},
}


def _seconds(srt_time: str) -> float:
    h, m, rest = srt_time.split(":")
    sec, ms = rest.split(",")
    return int(h) * 3600 + int(m) * 60 + int(sec) + int(ms) / 1000


def validate_cues(cues: list[Cue]) -> list[str]:
    """Sanity-check parsed cues; return human-readable warnings.

    Catches the mistakes that otherwise surface only after burning:
    cues that end before they start, overlapping cues, empty cues, and
    cues missing one of the two languages.
    """
    warnings: list[str] = []
    prev_end: float | None = None
    for i, cue in enumerate(cues, 1):
        start, end = _seconds(cue.start), _seconds(cue.end)
        if end <= start:
            warnings.append(f"cue {i}: ends at or before it starts "
                            f"({cue.start} --> {cue.end})")
        if prev_end is not None and start < prev_end:
            warnings.append(f"cue {i}: overlaps the previous cue "
                            f"(starts {cue.start})")
        if not cue.zh_lines and not cue.en_lines:
            warnings.append(f"cue {i}: empty")
        elif not cue.zh_lines:
            warnings.append(f"cue {i}: no Chinese line")
        elif not cue.en_lines:
            warnings.append(f"cue {i}: no English line")
        prev_end = max(prev_end or 0.0, end)
    return warnings
