#!/usr/bin/env python3
"""Naming of translated subtitle files — one implementation for both paths.

There are two places a translated file gets its name: `translate/cli.py`
(`whisperjav-translate`, which the GUI's Translator tab spawns) and
`translate/service.py` (the `--translate` hook on a transcription run). Each used to keep
its own hand-written list of language suffixes to strip, and both had drifted: cli.py knew
only japanese/english/ja/en/jp, so re-translating `x.french.srt` to English produced
`x.french.english.srt`, and service.py was missing portuguese and french.

Both now call in here. Adding a language to SUPPORTED_TARGETS is enough; no list needs
editing. Standard library plus `.providers`, so this is importable in a test without
running cli.py's argument parser or loading a provider.
"""
import re
import shutil
import sys
from pathlib import Path
from typing import Union

from .providers import SUPPORTED_TARGETS

# Suffixes WhisperJAV itself writes onto a subtitle stem: every supported target, plus the
# source-language spellings used by the transcription side.
SOURCE_LANGUAGE_SUFFIXES = {"japanese", "ja", "en", "jp"}


def language_suffixes() -> set:
    """Every stem suffix that names a language rather than part of the title."""
    return SUPPORTED_TARGETS | SOURCE_LANGUAGE_SUFFIXES


def strip_language_suffix(stem: str) -> str:
    """Drop a trailing `.<language>` from a subtitle stem, if there is one.

    `SONE-853.french` -> `SONE-853`; `SONE-853.v2` -> `SONE-853.v2` (not a language).
    """
    parts = stem.split(".")
    if len(parts) > 1 and parts[-1].lower() in language_suffixes():
        return ".".join(parts[:-1])
    return stem


def generate_output_path(input_path: Union[str, Path], target_lang: str) -> str:
    """Where a translation of `input_path` into `target_lang` should be written."""
    input_path = Path(input_path)
    stem = strip_language_suffix(input_path.stem)
    return str(input_path.parent / f"{stem}.{target_lang}.srt")


# --- --match-video-name (owner W630: name the translation after the video) ---
# The suffixes a WhisperJAV subtitle stem carries on top of the video's own name,
# in the order they appear on an Ensemble/2-pass file: a merged final is
# `<name>.<lang>.merged.whisperjav.srt`, a pass file `<name>.<lang>.pass<N>.srt`,
# a single-pass final `<name>.<lang>.whisperjav.srt`.
VIDEO_NAME_SUFFIXES = (".merged.whisperjav", ".whisperjav")
_PASS_TAG_RE = re.compile(r"pass\d+$", re.IGNORECASE)
# The transcription side tags pass/merged files with an ISO-style short code
# (ensemble/utils.py resolve_language_code: the ASR config's `language` value —
# zh for Chinese audio, ja for Japanese...), not the full name. `v2`-style title
# fragments carry a digit and never match, so a 2-3 ASCII-letter part after the
# video's stem is read as a language.
_SHORT_LANG_CODE_RE = re.compile(r"^[a-z]{2,3}$")


def video_stem(stem: str) -> str:
    """The video file's stem that a WhisperJAV subtitle `stem` was built from.

    `SONE-853.ja.merged.whisperjav` -> `SONE-853`; `SONE-853.zh.pass2` -> `SONE-853`
    (Chinese-audio run); `SONE-853.ja` -> `SONE-853`; `SONE-853.v2.ja.pass1` ->
    `SONE-853.v2` (a `v2` in the video's own name is not a language, so it stays).
    """
    for suffix in VIDEO_NAME_SUFFIXES:
        if stem.lower().endswith(suffix):
            stem = stem[: -len(suffix)]
            break
    parts = stem.split(".")
    if len(parts) > 1 and _PASS_TAG_RE.fullmatch(parts[-1]):
        stem = ".".join(parts[:-1])
        parts = stem.split(".")
    # a full language name (japanese, chinese...) first, then a short code (zh, en)
    if len(parts) > 1 and parts[-1].lower() in language_suffixes():
        stem = ".".join(parts[:-1])
    elif len(parts) > 1 and _SHORT_LANG_CODE_RE.fullmatch(parts[-1].lower()):
        stem = ".".join(parts[:-1])
    return stem


def generate_video_output_path(input_path: Union[str, Path]) -> str:
    """Where a `--match-video-name` translation of `input_path` should be written:
    the video's own stem with a subtitle suffix, so a player finds it at once."""
    input_path = Path(input_path)
    return str(input_path.parent / f"{video_stem(input_path.stem)}.srt")


def same_video_subtitle_files(folder: Union[str, Path], input_path: Union[str, Path]) -> list[Path]:
    """The subtitle files beside `input_path` that belong to the same video and are
    NOT the video-named translation itself: WhisperJAV's own pass/merged/whisperjav
    files and their language-tagged siblings (`<name>.<lang>.srt`, the raw pass
    copy of a single-pass run). `<name>.v2.srt` (a title that happens to carry a
    dot) is not one of them — the tag after the video's stem must name a language.
    The input file itself is in the list when it is still beside them."""
    input_path = Path(input_path)
    stem = re.escape(video_stem(input_path.stem))
    # the token after the video's stem: a full language name, or a short code the
    # transcription side wrote (zh/kor/chi — ensemble/utils.py resolve_language_code)
    langs = "|".join(sorted(language_suffixes(), key=len, reverse=True))
    pattern = re.compile(
        rf"^{stem}\.({langs}|[a-z]{{2,3}})(?:\.pass\d+|\.merged\.whisperjav|\.whisperjav)?\.srt$",
        re.IGNORECASE,
    )
    folder = Path(folder)
    return sorted(p for p in folder.glob("*.srt") if pattern.match(p.name))


def move_same_video_subtitles(input_path: Union[str, Path]) -> list[str]:
    """`--match-video-name` (owner W630): after the translation was saved under the
    video's own name, move that video's OTHER subtitle files beside it into
    `raw_subs/` (created when absent): the pass files `<name>.<lang>.pass<N>.srt`,
    the merged final `<name>.<lang>.merged.whisperjav.srt`, the language-tagged
    `<name>.<lang>.srt`, and each moved file's `.subtrans` project state, which
    keeps a later re-translation of a moved file resumable (the resume lookup is
    `<file path>.subtrans`). Moved, not copied; a same-named file already in
    `raw_subs` is replaced. Returns the moved file names, in order."""
    input_path = Path(input_path)
    moved: list[str] = []
    raw_subs = input_path.parent / "raw_subs"
    for srt in same_video_subtitle_files(input_path.parent, input_path):
        for candidate in (srt, srt.with_name(srt.name + ".subtrans")):
            if not candidate.is_file():
                continue
            try:
                raw_subs.mkdir(exist_ok=True)
                target = raw_subs / candidate.name
                if target.exists():
                    target.unlink()   # an earlier run's copy of the same name is replaced
                shutil.move(str(candidate), str(target))
                moved.append(candidate.name)
            except OSError as e:
                print(f"[TRANSLATE]   Warning: could not move {candidate.name} into "
                      f"raw_subs: {e}", file=sys.stderr)
    return moved
