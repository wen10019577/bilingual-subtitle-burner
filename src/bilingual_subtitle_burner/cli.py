"""Command line interface.

Examples:
    bilingual-subtitle-burner episode.srt -o episode.ass \
        --highlight "it takes me" --highlight "i spend"

    bilingual-subtitle-burner episode.srt -o episode.ass \
        --highlight-file highlights.txt \
        --zh-font-path /usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc \
        --zh-font-index 2 --check-cmap \
        --burn raw.mp4 --burn-output final.mp4
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .core import (PRESETS, Style, build_ass, burn, check_cmap, parse_srt,
                   split_srt, validate_cues)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="bilingual-subtitle-burner",
        description="Turn a bilingual (Chinese/English) SRT into a styled "
                    "ASS subtitle file, and optionally burn it into a video.",
    )
    p.add_argument("srt", help="input bilingual .srt file")
    p.add_argument("-o", "--output", help="output .ass file "
                   "(default: input name with .ass extension)")
    p.add_argument("--highlight", action="append", default=[],
                   metavar="PHRASE",
                   help="English phrase to highlight in orange; repeatable")
    p.add_argument("--highlight-file",
                   help="text file with one highlight phrase per line")
    p.add_argument("--version", action="version",
                   version=f"%(prog)s {__version__}")
    p.add_argument("--preset", choices=sorted(PRESETS), default="landscape",
                   help="canvas preset: landscape 1280x720 (default), "
                        "vertical 1080x1920 with the English line lifted "
                        "clear of short-video platform UI, square 1080x1080; "
                        "explicit size flags override the preset")
    p.add_argument("--width", type=int)
    p.add_argument("--height", type=int)
    p.add_argument("--font-size", type=int)
    p.add_argument("--margin", type=int)
    p.add_argument("--top-margin", type=int,
                   help="px from the top edge to the Chinese line")
    p.add_argument("--bottom-margin", type=int,
                   help="px from the bottom edge to the English line")
    p.add_argument("--check", action="store_true",
                   help="warn about overlapping, empty, or single-language "
                        "cues before writing output")
    p.add_argument("--zh-font-name", default="Noto Sans CJK SC")
    p.add_argument("--en-font-name", default="ZCOOL XiaoWei")
    p.add_argument("--zh-font-path",
                   help="font file used to measure Chinese lines")
    p.add_argument("--en-font-path",
                   help="font file used to measure English lines")
    p.add_argument("--zh-font-index", type=int, default=0,
                   help="TTC face index for --zh-font-path")
    p.add_argument("--en-font-index", type=int, default=0,
                   help="TTC face index for --en-font-path")
    p.add_argument("--check-cmap", action="store_true",
                   help="verify every CJK character exists in "
                        "--zh-font-path before writing output")
    p.add_argument("--burn", metavar="VIDEO",
                   help="also burn the subtitles into this video")
    p.add_argument("--burn-output", metavar="VIDEO",
                   help="output video for --burn")
    p.add_argument("--fonts-dir",
                   help="directory with fonts for ffmpeg/libass when burning")
    p.add_argument("--export-zh", metavar="SRT",
                   help="also write the Chinese lines as a standalone SRT "
                        "track (e.g. for YouTube)")
    p.add_argument("--export-en", metavar="SRT",
                   help="also write the English lines as a standalone SRT "
                        "track (e.g. for YouTube)")
    args = p.parse_args(argv)

    srt_path = Path(args.srt)
    if not srt_path.exists():
        print(f"SRT not found: {srt_path}", file=sys.stderr)
        return 1
    cues = parse_srt(srt_path.read_text(encoding="utf-8"))

    phrases = list(args.highlight)
    if args.highlight_file:
        phrases += [
            ln.strip() for ln in
            Path(args.highlight_file).read_text(encoding="utf-8").splitlines()
            if ln.strip()
        ]

    if args.check_cmap:
        if not args.zh_font_path:
            print("--check-cmap needs --zh-font-path", file=sys.stderr)
            return 1
        missing = check_cmap(cues, args.zh_font_path, args.zh_font_index)
        if missing:
            print(f"font lacks {len(missing)} character(s): "
                  f"{''.join(missing)}", file=sys.stderr)
            return 1
        print("cmap check: all CJK characters present in font")

    if args.check:
        for warning in validate_cues(cues):
            print(f"warning: {warning}", file=sys.stderr)

    preset = PRESETS[args.preset]
    style = Style(
        width=args.width or preset["width"],
        height=args.height or preset["height"],
        font_size=args.font_size or preset["font_size"],
        margin=args.margin or preset["margin"],
        top_margin=(args.top_margin if args.top_margin is not None
                    else preset["top_margin"]),
        bottom_margin=(args.bottom_margin if args.bottom_margin is not None
                       else preset["bottom_margin"]),
        zh_font_name=args.zh_font_name,
        en_font_name=args.en_font_name, zh_font_path=args.zh_font_path,
        en_font_path=args.en_font_path, zh_font_index=args.zh_font_index,
        en_font_index=args.en_font_index,
    )
    try:
        ass, stats = build_ass(cues, style, phrases)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 1

    out = Path(args.output) if args.output else srt_path.with_suffix(".ass")
    out.write_text(ass, encoding="utf-8")
    print(f"wrote {out}: {stats['cues']} cues, "
          f"{stats['dialogue_lines']} dialogue lines, "
          f"{stats['highlights']} highlights, "
          f"{stats['rewrapped_lines']} lines re-wrapped")

    for lang, path in (("zh", args.export_zh), ("en", args.export_en)):
        if path:
            Path(path).write_text(split_srt(cues, lang), encoding="utf-8")
            print(f"wrote {lang} subtitle track {path}")

    if args.burn:
        if not args.burn_output:
            print("--burn needs --burn-output", file=sys.stderr)
            return 1
        burn(args.burn, str(out), args.burn_output, args.fonts_dir)
        print(f"burned subtitles into {args.burn_output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
