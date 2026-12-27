"""Tests for multi-format WhatsApp export parsing."""
import tempfile
from datetime import datetime
from pathlib import Path

import pytest

from wa_link_parser.parser import parse_chat_file, _detect_format, FORMATS


class TestFormatDetection:
    def test_detects_indian_format(self):
        lines = [
            "[20/10/2025, 10:28:45 AM] ~ Messages and calls are end-to-end encrypted.",
            "[20/10/2025, 10:29:01 AM] ~ Burhan Yousuf: Hey everyone!",
        ]
        fmt = _detect_format(lines)
        assert fmt is not None
        assert fmt.name == "india_bracket_tilde"

    def test_detects_us_bracket_format(self):
        lines = [
            "[1/15/25, 3:45:30 PM] Messages and calls are end-to-end encrypted.",
            "[1/15/25, 3:46:00 PM] John Smith: Hello everyone!",
        ]
        fmt = _detect_format(lines)
        assert fmt is not None
        assert fmt.name == "us_bracket_short_year"

    def test_detects_no_bracket_24h_format(self):
        lines = [
            "20/10/2025, 14:30 - Messages and calls are end-to-end encrypted.",
            "20/10/2025, 14:31 - Alice: Hey there!",
        ]
        fmt = _detect_format(lines)
        assert fmt is not None
        assert fmt.name == "intl_no_bracket_24h"

    def test_detects_us_no_bracket_12h(self):
        lines = [
            "1/15/25, 3:45 PM - Messages and calls are end-to-end encrypted.",
            "1/15/25, 3:46 PM - John Smith: Hello!",
        ]
        fmt = _detect_format(lines)
        assert fmt is not None
        assert fmt.name == "us_no_bracket_12h"

    def test_detects_german_format(self):
        lines = [
            "20.10.25, 14:30 - Nachrichten sind verschlüsselt.",
            "20.10.25, 14:31 - Hans: Hallo!",
        ]
        fmt = _detect_format(lines)
        assert fmt is not None
        assert fmt.name == "german_dots"

    def test_returns_none_for_garbage(self):
        lines = ["This is not a chat file", "Just random text"]
        fmt = _detect_format(lines)
        assert fmt is None


class TestMultiFormatParsing:
    def _write_and_parse(self, content):
        """Write content to a temp file and parse it."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as f:
            f.write(content)
            f.flush()
            return parse_chat_file(f.name)

    def test_indian_format_full(self):
        content = (
            "[20/10/2025, 10:28:45 AM] ~ Messages and calls are end-to-end encrypted.\n"
            "[20/10/2025, 10:29:01 AM] ~ Burhan Yousuf: Hey everyone!\n"
            "[20/10/2025, 10:29:15 AM] ~ Narendra: Check this https://youtube.com\n"
        )
        messages = self._write_and_parse(content)
        assert len(messages) == 3
        assert messages[0].is_system
        assert messages[1].sender == "Burhan Yousuf"
        assert messages[2].sender == "Narendra"

    def test_no_bracket_24h_format(self):
        content = (
            "20/10/2025, 14:30 - Messages and calls are end-to-end encrypted.\n"
            "20/10/2025, 14:31 - Alice: Hey there!\n"
            "20/10/2025, 14:32 - Bob: How are you?\n"
        )
        messages = self._write_and_parse(content)
        assert len(messages) == 3
        assert messages[0].is_system
        assert messages[1].sender == "Alice"
        assert messages[1].timestamp == datetime(2025, 10, 20, 14, 31)

    def test_us_no_bracket_12h_format(self):
        content = (
            "1/15/25, 3:45 PM - Messages and calls are end-to-end encrypted.\n"
            "1/15/25, 3:46 PM - John Smith: Hello!\n"
            "1/15/25, 3:47 PM - Jane: Hi John!\n"
        )
        messages = self._write_and_parse(content)
        assert len(messages) == 3
        assert messages[0].is_system
        assert messages[1].sender == "John Smith"
        assert messages[1].timestamp == datetime(2025, 1, 15, 15, 46)

    def test_german_format(self):
        content = (
            "20.10.25, 14:30 - Nachrichten sind verschlüsselt.\n"
            "20.10.25, 14:31 - Hans: Hallo!\n"
            "20.10.25, 14:32 - Greta: Guten Tag!\n"
        )
        messages = self._write_and_parse(content)
        assert len(messages) == 3
        assert messages[0].is_system
        assert messages[1].sender == "Hans"

    def test_multiline_in_no_bracket_format(self):
        content = (
            "20/10/2025, 14:30 - Messages and calls are end-to-end encrypted.\n"
            "20/10/2025, 14:31 - Alice: This is a long message\n"
            "that continues on the next line\n"
            "and even a third line\n"
            "20/10/2025, 14:32 - Bob: Got it!\n"
        )
        messages = self._write_and_parse(content)
        assert len(messages) == 3
        assert "continues on the next line" in messages[1].raw_text
        assert "third line" in messages[1].raw_text

    def test_us_bracket_short_year_format(self):
        content = (
            "[1/15/25, 3:45:30 PM] Messages and calls are end-to-end encrypted.\n"
            "[1/15/25, 3:46:00 PM] John Smith: Hello!\n"
            "[1/15/25, 3:47:00 PM] Jane: Hi!\n"
        )
        messages = self._write_and_parse(content)
        assert len(messages) == 3
        assert messages[0].is_system
        assert messages[1].sender == "John Smith"
        assert messages[1].timestamp == datetime(2025, 1, 15, 15, 46, 0)


class TestInvisibleMarks:
    """WhatsApp puts invisible marks (e.g. U+200E) before some timestamps."""

    def _parse(self, tmp_path, content):
        path = tmp_path / "chat.txt"
        path.write_text(content, encoding="utf-8")
        return parse_chat_file(str(path))

    @pytest.mark.parametrize("mark", ["\u200e", "\u200f", "\u202a", "\ufeff", "\u200e\u200e"])
    def test_marked_message_is_not_merged_into_previous(self, tmp_path, mark):
        messages = self._parse(tmp_path, (
            "[1/15/25, 3:46:00 PM] Alice: Just started\n"
            f"{mark}[1/15/25, 3:59:00 PM] Bob: https://example.com/a \u200eimage omitted\n"
            "[1/15/25, 4:05:00 PM] Alice: Thanks\n"
        ))
        assert [m.sender for m in messages] == ["Alice", "Bob", "Alice"]
        assert messages[0].raw_text == "Just started"
        assert messages[1].timestamp == datetime(2025, 1, 15, 15, 59)
        assert "https://example.com/a" in messages[1].raw_text

    def test_marked_message_in_no_bracket_format(self, tmp_path):
        messages = self._parse(tmp_path, (
            "20/10/2025, 14:31 - Alice: Hey\n"
            "\u200e20/10/2025, 14:32 - Bob: Hi\n"
        ))
        assert [m.sender for m in messages] == ["Alice", "Bob"]

    def test_format_detected_when_every_line_is_marked(self, tmp_path):
        messages = self._parse(tmp_path, (
            "\u200e[1/15/25, 3:46:00 PM] Alice: Hey\n"
            "\u200e[1/15/25, 3:47:00 PM] Bob: Hi\n"
        ))
        assert [m.sender for m in messages] == ["Alice", "Bob"]

    def test_marked_continuation_line_is_kept_as_is(self, tmp_path):
        messages = self._parse(tmp_path, (
            "[1/15/25, 3:46:00 PM] Alice: First line\n"
            "\u200esecond line\n"
        ))
        assert len(messages) == 1
        assert messages[0].raw_text == "First line\n\u200esecond line"
