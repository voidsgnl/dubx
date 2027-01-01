import pytest
from engines.subtitles.parser import SubtitleParseError, parse_subtitles

def test_parse_srt_preserves_order_and_milliseconds():
    cues = parse_subtitles("1\n00:00:01,250 --> 00:00:02,500\nHello <i>there</i>!\n\n2\n00:00:03,000 --> 00:00:04,000\nSecond line", "srt")
    assert len(cues) == 2
    assert cues[0].start == 1.25 and cues[0].end == 2.5
    assert cues[0].text == "Hello there!"
    assert cues[1].cue_id == "2"

def test_parse_vtt_supports_identifier_settings_and_optional_hours():
    cues = parse_subtitles("WEBVTT\n\nintro\n00:01.000 --> 00:02.500 align:start\nWelcome\n\n00:00:03.000 --> 00:00:04.000\nNext", "vtt")
    assert cues[0].cue_id == "intro"
    assert cues[0].start == 1
    assert cues[0].settings == "align:start"
    assert cues[1].start == 3

def test_parse_ass_uses_declared_field_order_and_strips_override_tags():
    cues = parse_subtitles("[Script Info]\nTitle: test\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\nDialogue: 0,0:00:01.20,0:00:02.50,Default,,0,0,0,,{\\i1}Hello\\Nworld", "ass")
    assert cues[0].start == 1.2
    assert cues[0].text == "Hello\nworld"

@pytest.mark.parametrize("fmt,content", [
    ("srt", "1\n00:00:03,000 --> 00:00:02,000\nBackwards"),
    ("vtt", "not a webvtt file"),
    ("ass", "[Events]\nDialogue: 0,0:00:01.00,0:00:02.00,Default,,0,0,0,,Hi"),
])
def test_rejects_malformed_or_invalid_subtitles(fmt, content):
    with pytest.raises(SubtitleParseError):
        parse_subtitles(content, fmt)

def test_rejects_empty_subtitle_content():
    with pytest.raises(SubtitleParseError):
        parse_subtitles("  ", "srt")
