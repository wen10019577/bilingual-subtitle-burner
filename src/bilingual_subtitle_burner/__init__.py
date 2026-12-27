"""Bilingual (Chinese/English) subtitle builder and burner."""

from .core import (
    PRESETS, Cue, Style, build_ass, burn, check_cmap, parse_srt,
    split_srt, validate_cues,
)

__version__ = "0.2.0"
__all__ = ["PRESETS", "Cue", "Style", "build_ass", "burn", "check_cmap",
           "parse_srt", "split_srt", "validate_cues", "__version__"]
