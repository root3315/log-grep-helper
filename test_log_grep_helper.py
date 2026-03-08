#!/usr/bin/env python3
"""Unit tests for log_grep_helper core functions."""

import sys
import tempfile
from datetime import datetime
from pathlib import Path
from io import StringIO

import pytest

from log_grep_helper import (
    parse_log_line,
    filter_by_time,
    filter_by_level,
    highlight_matches,
    format_output,
    count_matches,
    search_files,
    aggregate_by_hour,
)


class TestParseLogLine:
    """Tests for parse_log_line function."""

    def test_iso_format_with_t(self):
        line = "2024-01-15T10:30:45 INFO Application started"
        ts, remaining = parse_log_line(line)
        assert ts is not None
        assert ts.year == 2024
        assert ts.month == 1
        assert ts.day == 15
        assert ts.hour == 10
        assert ts.minute == 30
        assert ts.second == 45

    def test_iso_format_with_space(self):
        line = "2024-01-15 10:30:45 ERROR Something failed"
        ts, remaining = parse_log_line(line)
        assert ts is not None
        assert ts.year == 2024
        assert ts.month == 1
        assert ts.day == 15
        assert ts.hour == 10

    def test_apache_format(self):
        line = "15/Jan/2024:10:30:45 GET /api/users 500"
        ts, remaining = parse_log_line(line)
        assert ts is not None
        assert ts.year == 2024
        assert ts.month == 1
        assert ts.day == 15
        assert ts.hour == 10

    def test_syslog_format(self):
        line = "Jan 15 10:30:45 hostname process[1234]: message"
        ts, remaining = parse_log_line(line)
        assert ts is not None
        assert ts.month == 1
        assert ts.day == 15
        assert ts.hour == 10
        assert ts.minute == 30
        assert ts.second == 45

    def test_no_timestamp(self):
        line = "This line has no timestamp at all"
        ts, remaining = parse_log_line(line)
        assert ts is None
        assert remaining == line

    def test_timestamp_with_milliseconds(self):
        line = "2024-01-15T10:30:45.123 DEBUG Detailed message"
        ts, remaining = parse_log_line(line)
        assert ts is None


class TestFilterByTime:
    """Tests for filter_by_time function."""

    def test_no_filters_returns_all(self):
        lines = [
            "2024-01-15 10:00:00 INFO First",
            "2024-01-15 12:00:00 ERROR Second",
            "2024-01-15 14:00:00 WARN Third",
        ]
        result = filter_by_time(lines, None, None)
        assert result == lines

    def test_start_filter(self):
        lines = [
            "2024-01-15 08:00:00 INFO Before start",
            "2024-01-15 10:00:00 INFO At start",
            "2024-01-15 12:00:00 ERROR After start",
        ]
        start = datetime(2024, 1, 15, 10, 0, 0)
        result = filter_by_time(lines, start, None)
        assert len(result) == 2
        assert "At start" in result[0]
        assert "After start" in result[1]

    def test_end_filter(self):
        lines = [
            "2024-01-15 10:00:00 INFO Before end",
            "2024-01-15 12:00:00 ERROR At end",
            "2024-01-15 14:00:00 WARN After end",
        ]
        end = datetime(2024, 1, 15, 12, 0, 0)
        result = filter_by_time(lines, None, end)
        assert len(result) == 2
        assert "Before end" in result[0]
        assert "At end" in result[1]

    def test_start_and_end_filter(self):
        lines = [
            "2024-01-15 08:00:00 INFO Too early",
            "2024-01-15 10:00:00 INFO In range",
            "2024-01-15 11:00:00 ERROR Also in range",
            "2024-01-15 14:00:00 WARN Too late",
        ]
        start = datetime(2024, 1, 15, 10, 0, 0)
        end = datetime(2024, 1, 15, 12, 0, 0)
        result = filter_by_time(lines, start, end)
        assert len(result) == 2
        assert all("In range" in line or "Also in range" in line for line in result)

    def test_lines_without_timestamp_included(self):
        lines = [
            "2024-01-15 10:00:00 INFO With timestamp",
            "No timestamp here",
        ]
        start = datetime(2024, 1, 15, 8, 0, 0)
        result = filter_by_time(lines, start, None)
        assert len(result) == 2
        assert "With timestamp" in result[0]
        assert "No timestamp" in result[1]


class TestFilterByLevel:
    """Tests for filter_by_level function."""

    def test_no_levels_returns_all(self):
        lines = ["INFO msg", "ERROR msg", "DEBUG msg"]
        result = filter_by_level(lines, [])
        assert result == lines

    def test_single_level(self):
        lines = [
            "2024-01-15 10:00:00 INFO Information message",
            "2024-01-15 10:00:00 ERROR Error message",
            "2024-01-15 10:00:00 DEBUG Debug message",
        ]
        result = filter_by_level(lines, ["ERROR"])
        assert len(result) == 1
        assert "Error message" in result[0]

    def test_multiple_levels(self):
        lines = [
            "2024-01-15 10:00:00 INFO Information",
            "2024-01-15 10:00:00 ERROR Error",
            "2024-01-15 10:00:00 WARN Warning",
            "2024-01-15 10:00:00 DEBUG Debug",
        ]
        result = filter_by_level(lines, ["ERROR", "WARN"])
        assert len(result) == 2
        assert any("Error" in line for line in result)
        assert any("Warning" in line for line in result)

    def test_case_insensitive(self):
        lines = [
            "2024-01-15 10:00:00 info lowercase level",
            "2024-01-15 10:00:00 ERROR uppercase level",
            "2024-01-15 10:00:00 Info mixed case",
        ]
        result = filter_by_level(lines, ["INFO"])
        assert len(result) == 2

    def test_level_as_word_boundary(self):
        lines = [
            "2024-01-15 10:00:00 ERROR Real error",
            "2024-01-15 10:00:00 INFO No error here",
        ]
        result = filter_by_level(lines, ["ERROR"])
        assert len(result) == 2
        assert "ERROR Real error" in result[0]
        assert "No error here" in result[1]


class TestHighlightMatches:
    """Tests for highlight_matches function."""

    def test_no_color_returns_unchanged(self):
        lines = ["ERROR Something failed", "INFO Normal message"]
        result = highlight_matches(lines, "ERROR", False)
        assert result == lines

    def test_highlight_with_color(self):
        lines = ["ERROR Something failed"]
        result = highlight_matches(lines, "ERROR", True)
        assert "\033[1;31m" in result[0]
        assert "\033[0m" in result[0]
        assert "ERROR" in result[0]

    def test_invalid_pattern_returns_unchanged(self):
        lines = ["Some text with [invalid regex"]
        result = highlight_matches(lines, "[invalid", True)
        assert result == lines

    def test_multiple_matches_highlighted(self):
        lines = ["ERROR ERROR double"]
        result = highlight_matches(lines, "ERROR", True)
        assert result[0].count("\033[1;31m") == 2


class TestFormatOutput:
    """Tests for format_output function."""

    def test_basic_formatting(self):
        lines = ["Line 1", "Line 2", "Line 3"]
        result = format_output(lines, False, None)
        assert result == "Line 1\nLine 2\nLine 3"

    def test_with_line_numbers(self):
        lines = ["First", "Second", "Third"]
        result = format_output(lines, True, None)
        expected = "     1 | First\n     2 | Second\n     3 | Third"
        assert result == expected

    def test_max_lines_limit(self):
        lines = ["Line 1", "Line 2", "Line 3", "Line 4", "Line 5"]
        result = format_output(lines, False, 3)
        assert result == "Line 1\nLine 2\nLine 3"

    def test_max_lines_with_line_numbers(self):
        lines = ["First", "Second", "Third", "Fourth"]
        result = format_output(lines, True, 2)
        expected = "     1 | First\n     2 | Second"
        assert result == expected

    def test_empty_lines(self):
        result = format_output([], False, None)
        assert result == ""


class TestCountMatches:
    """Tests for count_matches function."""

    def test_count_single_occurrences(self):
        lines = ["ERROR Something", "INFO Normal", "ERROR Another error"]
        result = count_matches(lines, "ERROR")
        assert len(result) == 2
        assert sum(result.values()) == 3

    def test_count_multiple_per_line(self):
        lines = ["ERROR ERROR double"]
        result = count_matches(lines, "ERROR")
        assert len(result) == 1
        assert list(result.values())[0] == 2

    def test_case_insensitive_count(self):
        lines = ["error lowercase", "ERROR uppercase"]
        result = count_matches(lines, "error")
        assert len(result) == 2

    def test_no_matches_empty_dict(self):
        lines = ["INFO message", "DEBUG something"]
        result = count_matches(lines, "ERROR")
        assert result == {}

    def test_invalid_pattern_returns_empty(self):
        lines = ["Some text"]
        result = count_matches(lines, "[invalid")
        assert result == {}

    def test_key_is_truncated_line(self):
        lines = ["ERROR " + "x" * 100]
        result = count_matches(lines, "ERROR")
        assert len(list(result.keys())[0]) <= 50


class TestSearchFiles:
    """Tests for search_files function."""

    def test_search_single_file(self, tmp_path):
        log_file = tmp_path / "app.log"
        log_file.write_text("INFO Starting\nERROR Failed\nINFO Done\n")

        results = search_files([log_file], "ERROR", False)
        assert len(results) == 1
        assert results[0][0] == str(log_file)
        assert "ERROR Failed" in results[0][1]

    def test_search_no_matches(self, tmp_path):
        log_file = tmp_path / "app.log"
        log_file.write_text("INFO Starting\nINFO Done\n")

        results = search_files([log_file], "ERROR", False)
        assert len(results) == 0

    def test_search_directory_recursive(self, tmp_path):
        subdir = tmp_path / "subdir"
        subdir.mkdir()
        file1 = tmp_path / "app.log"
        file2 = subdir / "debug.log"
        file1.write_text("ERROR Error in root\n")
        file2.write_text("ERROR Error in subdir\n")

        results = search_files([tmp_path], "ERROR", True)
        assert len(results) == 2

    def test_search_directory_non_recursive(self, tmp_path):
        subdir = tmp_path / "subdir"
        subdir.mkdir()
        file1 = tmp_path / "app.log"
        file2 = subdir / "debug.log"
        file1.write_text("ERROR Error in root\n")
        file2.write_text("ERROR Error in subdir\n")

        results = search_files([tmp_path], "ERROR", False)
        assert len(results) == 0

    def test_search_txt_files(self, tmp_path):
        txt_file = tmp_path / "notes.txt"
        txt_file.write_text("ERROR Found in txt\n")

        results = search_files([tmp_path], "ERROR", True)
        assert len(results) == 1

    def test_search_pattern_case_insensitive(self, tmp_path):
        log_file = tmp_path / "app.log"
        log_file.write_text("error lowercase\nERROR uppercase\n")

        results = search_files([log_file], "error", False)
        assert len(results) == 2

    def test_unreadable_file_warning(self, tmp_path, capsys):
        import os
        if os.geteuid() == 0:
            pytest.skip("Test not applicable when running as root")

        log_file = tmp_path / "unreadable.log"
        log_file.write_text("ERROR test\n")
        log_file.chmod(0o000)

        results = search_files([log_file], "ERROR", False)
        captured = capsys.readouterr()
        assert "Warning" in captured.err
        assert len(results) == 0

        log_file.chmod(0o644)


class TestAggregateByHour:
    """Tests for aggregate_by_hour function."""

    def test_aggregate_single_hour(self):
        lines = [
            "2024-01-15 10:00:00 INFO First",
            "2024-01-15 10:30:00 ERROR Second",
            "2024-01-15 10:45:00 WARN Third",
        ]
        result = aggregate_by_hour(lines)
        assert len(result) == 1
        assert "2024-01-15 10:00" in result
        assert result["2024-01-15 10:00"] == 3

    def test_aggregate_multiple_hours(self):
        lines = [
            "2024-01-15 10:00:00 INFO Hour 10",
            "2024-01-15 11:00:00 ERROR Hour 11",
            "2024-01-15 11:30:00 WARN Hour 11 again",
            "2024-01-15 12:00:00 INFO Hour 12",
        ]
        result = aggregate_by_hour(lines)
        assert len(result) == 3
        assert result["2024-01-15 10:00"] == 1
        assert result["2024-01-15 11:00"] == 2
        assert result["2024-01-15 12:00"] == 1

    def test_aggregate_multiple_days(self):
        lines = [
            "2024-01-15 10:00:00 INFO Day 1",
            "2024-01-16 10:00:00 ERROR Day 2",
        ]
        result = aggregate_by_hour(lines)
        assert len(result) == 2
        assert result["2024-01-15 10:00"] == 1
        assert result["2024-01-16 10:00"] == 1

    def test_aggregate_ignores_no_timestamp(self):
        lines = [
            "2024-01-15 10:00:00 INFO With timestamp",
            "No timestamp here",
        ]
        result = aggregate_by_hour(lines)
        assert len(result) == 1
        assert result["2024-01-15 10:00"] == 1

    def test_aggregate_sorted_by_time(self):
        lines = [
            "2024-01-15 12:00:00 INFO Noon",
            "2024-01-15 08:00:00 ERROR Morning",
            "2024-01-15 10:00:00 WARN Mid-morning",
        ]
        result = aggregate_by_hour(lines)
        keys = list(result.keys())
        assert keys == sorted(keys)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
