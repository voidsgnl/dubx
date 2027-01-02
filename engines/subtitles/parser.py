"""Dependency-free parsers for common subtitle formats."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SubtitleFormat = Literal["srt", "vtt", "ass", "ssa"]
_TIMESTAMP = re.compile(r"^(?:(?P<h>\d{1,2}):)?(?P<m>\d{2}):(?P<s>\d{2})[,.](?P<ms>\d{1,3})$")
_TAGS = re.compile(r"<[^>]+>")
_ASS_TAGS = re.compile(r"\{[^}]*\}")

class SubtitleParseError(ValueError):
    """Raised when subtitle content cannot be parsed safely."""

class SubtitleCue(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cue_id: str = Field(min_length=1, max_length=120)
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(gt=0, allow_inf_nan=False)
    text: str = Field(min_length=1, max_length=20_000)
    settings: str | None = None
    @model_validator(mode="after")
    def validate_range(self) -> SubtitleCue:
        if self.end <= self.start:
            raise ValueError("Subtitle cue end must be after its start.")
        if not self.text.strip():
            raise ValueError("Subtitle cue text cannot be empty.")
        return self

def _seconds(value: str) -> float:
    match = _TIMESTAMP.fullmatch(value.strip())
    if match is None:
        raise SubtitleParseError(f"Invalid subtitle timestamp: {value!r}")
    hours, minutes, seconds = int(match.group("h") or 0), int(match.group("m")), int(match.group("s"))
    if minutes >= 60 or seconds >= 60:
        raise SubtitleParseError(f"Out-of-range subtitle timestamp: {value!r}")
    millis = int(match.group("ms").ljust(3, "0"))
    return hours * 3600 + minutes * 60 + seconds + millis / 1000

def _clean_text(value: str, *, ass: bool = False) -> str:
    if ass:
        value = _ASS_TAGS.sub("", value).replace(r"\N", "\n").replace(r"\n", "\n")
    else:
        value = _TAGS.sub("", value)
    return "\n".join(line.strip() for line in value.replace("\r", "").split("\n") if line.strip()).strip()

def _make_cue(cue_id: str, start: str, end: str, text: str, settings: str | None = None, *, ass: bool = False) -> SubtitleCue:
    try:
        return SubtitleCue(cue_id=cue_id, start=_seconds(start), end=_seconds(end),
                           text=_clean_text(text, ass=ass), settings=settings or None)
    except ValueError as exc:
        raise SubtitleParseError(str(exc)) from exc

def parse_srt(content: str) -> list[SubtitleCue]:
    normalized = content.replace("\r\n", "\n").replace("\r", "\n").strip()
    cues: list[SubtitleCue] = []
    for block in re.split(r"\n\s*\n", normalized):
        lines = [line.strip("\ufeff") for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        timing_index = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if timing_index is None:
            continue
        match = re.fullmatch(r"(.+?)\s+-->\s+(.+?)(?:\s+.*)?", lines[timing_index])
        if match is None:
            raise SubtitleParseError("Malformed SRT cue timing line.")
        cue_id = lines[0] if timing_index else str(len(cues) + 1)
        cues.append(_make_cue(cue_id, match.group(1), match.group(2), "\n".join(lines[timing_index + 1:])))
    if not cues:
        raise SubtitleParseError("No valid SRT cues were found.")
    return cues

def parse_vtt(content: str) -> list[SubtitleCue]:
    lines = content.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff").splitlines()
    if not lines or not lines[0].strip().startswith("WEBVTT"):
        raise SubtitleParseError("WebVTT content must begin with WEBVTT.")
    cues: list[SubtitleCue] = []
    index = 1
    while index < len(lines):
        line = lines[index].strip()
        if not line:
            index += 1
            continue
        if line.startswith(("NOTE", "STYLE", "REGION")):
            index += 1
            while index < len(lines) and lines[index].strip():
                index += 1
            continue
        cue_id = str(len(cues) + 1)
        if "-->" not in line:
            cue_id = line[:120]
            index += 1
            if index >= len(lines):
                break
            line = lines[index].strip()
        match = re.fullmatch(r"(.+?)\s+-->\s+(.+?)(?:\s+(.*))?", line)
        if match is None:
            index += 1
            continue
        start, end, settings = match.group(1), match.group(2), match.group(3)
        index += 1
        text_lines = []
        while index < len(lines) and lines[index].strip():
            text_lines.append(lines[index])
            index += 1
        cues.append(_make_cue(cue_id, start, end, "\n".join(text_lines), settings))
    if not cues:
        raise SubtitleParseError("No valid WebVTT cues were found.")
    return cues

def parse_ass(content: str) -> list[SubtitleCue]:
    section, fields = "", None
    cues: list[SubtitleCue] = []
    for raw in content.replace("\r", "").splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line.lower()
            continue
        if section != "[events]":
            continue
        if line.lower().startswith("format:"):
            fields = [field.strip().lower() for field in line.split(":", 1)[1].split(",")]
        elif line.lower().startswith("dialogue:"):
            if not fields:
                raise SubtitleParseError("ASS Events section is missing its Format declaration.")
            values = line.split(":", 1)[1].split(",", len(fields) - 1)
            if len(values) != len(fields):
                raise SubtitleParseError("Malformed ASS Dialogue row.")
            row = dict(zip(fields, values))
            if not all(key in row for key in ("start", "end", "text")):
                raise SubtitleParseError("ASS Format must include Start, End and Text fields.")
            cues.append(_make_cue(str(len(cues) + 1), row["start"], row["end"], row["text"], ass=True))
    if not cues:
        raise SubtitleParseError("No valid ASS/SSA Dialogue cues were found.")
    return cues

def parse_subtitles(content: str, subtitle_format: SubtitleFormat) -> list[SubtitleCue]:
    if not content.strip():
        raise SubtitleParseError("Subtitle file is empty.")
    parsers = {"srt": parse_srt, "vtt": parse_vtt, "ass": parse_ass, "ssa": parse_ass}
    try:
        return parsers[subtitle_format](content)
    except KeyError as exc:
        raise SubtitleParseError(f"Unsupported subtitle format: {subtitle_format}") from exc
