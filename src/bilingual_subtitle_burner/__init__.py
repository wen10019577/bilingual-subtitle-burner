"""Bilingual (Chinese/English) subtitle builder and burner."""

from .core import (
    Cue, Style, build_ass, burn, check_cmap, parse_srt, split_srt,
)

__version__ = "0.1.0"
__all__ = ["Cue", "Style", "build_ass", "burn", "check_cmap", "parse_srt",
           "split_srt", "__version__"]
