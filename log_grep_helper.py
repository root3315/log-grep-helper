#!/usr/bin/env python3
"""
log-grep-helper - Quick grep utility to search and filter log files
"""

import argparse
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional


def parse_log_line(line: str) -> tuple[Optional[datetime], str]:
    """Extract timestamp from log line if present."""
    patterns = [
        r'(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?)',
        r'(\d{2}/\w{3}/\d{4}:\d{2}:\d{2}:\d{2})',
        r'(\w{3}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2})',
    ]
    
    for pattern in patterns:
        match = re.search(pattern, line)
        if match:
            ts_str = match.group(1)
            for fmt in ['%Y-%m-%dT%H:%M:%S', '%Y-%m-%d %H:%M:%S', 
                        '%d/%b/%Y:%H:%M:%S', '%b %d %H:%M:%S']:
                try:
                    ts = datetime.strptime(ts_str, fmt)
                    ts = ts.replace(year=datetime.now().year) if fmt == '%b %d %H:%M:%S' else ts
                    return ts, line
                except ValueError:
                    continue
    return None, line


def filter_by_time(lines: list[str], start: Optional[datetime], 
                   end: Optional[datetime]) -> list[str]:
    """Filter lines within time range."""
    if not start and not end:
        return lines
    
    filtered = []
    for line in lines:
        ts, _ = parse_log_line(line)
        if ts:
            if start and ts < start:
                continue
            if end and ts > end:
                continue
        filtered.append(line)
    return filtered


def filter_by_level(lines: list[str], levels: list[str]) -> list[str]:
    """Filter lines by log level."""
    if not levels:
        return lines
    
    level_pattern = '|'.join(re.escape(l.upper()) for l in levels)
    pattern = re.compile(rf'\b({level_pattern})\b', re.IGNORECASE)
    return [line for line in lines if pattern.search(line)]


def highlight_matches(lines: list[str], pattern: str, use_color: bool) -> list[str]:
    """Highlight matched patterns in output."""
    if not use_color:
        return lines
    
    try:
        regex = re.compile(f'({pattern})', re.IGNORECASE)
        return [regex.sub('\033[1;31m\\1\033[0m', line) for line in lines]
    except re.error:
        return lines


def format_output(lines: list[str], show_line_numbers: bool, 
                  max_lines: Optional[int]) -> str:
    """Format output with optional line numbers."""
    if max_lines:
        lines = lines[:max_lines]
    
    if show_line_numbers:
        return '\n'.join(f'{i+1:6d} | {line}' for i, line in enumerate(lines))
    return '\n'.join(lines)


def count_matches(lines: list[str], pattern: str) -> dict[str, int]:
    """Count occurrences of pattern per line."""
    counts = {}
    try:
        regex = re.compile(pattern, re.IGNORECASE)
        for line in lines:
            matches = len(regex.findall(line))
            if matches > 0:
                counts[line[:50]] = matches
    except re.error:
        pass
    return counts


def search_files(file_paths: list[Path], pattern: str, recursive: bool) -> list[tuple[str, str]]:
    """Search pattern in files, return (filepath, line) tuples."""
    results = []
    
    files = []
    for fp in file_paths:
        if fp.is_dir() and recursive:
            files.extend(fp.glob('**/*.log'))
            files.extend(fp.glob('**/*.txt'))
        elif fp.is_file():
            files.append(fp)
    
    for file_path in files:
        try:
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                for line in f:
                    line = line.rstrip('\n\r')
                    if re.search(pattern, line, re.IGNORECASE):
                        results.append((str(file_path), line))
        except (IOError, PermissionError) as e:
            print(f"Warning: Could not read {file_path}: {e}", file=sys.stderr)
    
    return results


def aggregate_by_hour(lines: list[str]) -> dict[str, int]:
    """Aggregate log counts by hour."""
    hourly = {}
    for line in lines:
        ts, _ = parse_log_line(line)
        if ts:
            hour_key = ts.strftime('%Y-%m-%d %H:00')
            hourly[hour_key] = hourly.get(hour_key, 0) + 1
    return dict(sorted(hourly.items()))


def main():
    parser = argparse.ArgumentParser(
        description='Quick grep utility to search and filter log files',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
Examples:
  %(prog)s -p "error" app.log
  %(prog)s -p "timeout" -l ERROR -l WARN logs/
  %(prog)s -p "500" --start "2024-01-01 00:00:00" --end "2024-01-31 23:59:59"
  %(prog)s -p "exception" --stats --aggregate
        '''
    )
    
    parser.add_argument('files', nargs='+', type=Path, 
                        help='Log files or directories to search')
    parser.add_argument('-p', '--pattern', required=True, 
                        help='Search pattern (regex supported)')
    parser.add_argument('-l', '--level', action='append', dest='levels',
                        choices=['DEBUG', 'INFO', 'WARN', 'WARNING', 'ERROR', 'CRITICAL', 'FATAL'],
                        help='Filter by log level')
    parser.add_argument('-r', '--recursive', action='store_true',
                        help='Search recursively in directories')
    parser.add_argument('--start', type=str, 
                        help='Start time filter (YYYY-MM-DD HH:MM:SS)')
    parser.add_argument('--end', type=str,
                        help='End time filter (YYYY-MM-DD HH:MM:SS)')
    parser.add_argument('-n', '--line-numbers', action='store_true',
                        help='Show line numbers in output')
    parser.add_argument('-c', '--count', action='store_true',
                        help='Show only match count')
    parser.add_argument('--stats', action='store_true',
                        help='Show statistics about matches')
    parser.add_argument('--aggregate', action='store_true',
                        help='Aggregate results by hour')
    parser.add_argument('--max-lines', type=int,
                        help='Maximum number of lines to display')
    parser.add_argument('--no-color', action='store_true',
                        help='Disable colored output')
    
    args = parser.parse_args()
    
    use_color = not args.no_color and sys.stdout.isatty()
    
    start_time = None
    end_time = None
    if args.start:
        try:
            start_time = datetime.strptime(args.start, '%Y-%m-%d %H:%M:%S')
        except ValueError:
            print(f"Error: Invalid start time format: {args.start}", file=sys.stderr)
            sys.exit(1)
    if args.end:
        try:
            end_time = datetime.strptime(args.end, '%Y-%m-%d %H:%M:%S')
        except ValueError:
            print(f"Error: Invalid end time format: {args.end}", file=sys.stderr)
            sys.exit(1)
    
    results = search_files(args.files, args.pattern, args.recursive)
    lines = [line for _, line in results]
    
    lines = filter_by_time(lines, start_time, end_time)
    lines = filter_by_level(lines, args.levels or [])
    
    if args.count:
        print(len(lines))
        sys.exit(0)
    
    if args.stats:
        print(f"Total matches: {len(lines)}")
        match_counts = count_matches(lines, args.pattern)
        if match_counts:
            print(f"Lines with matches: {len(match_counts)}")
            total = sum(match_counts.values())
            print(f"Total pattern occurrences: {total}")
    
    if args.aggregate:
        print("\nHourly distribution:")
        hourly = aggregate_by_hour(lines)
        for hour, count in hourly.items():
            bar = '█' * min(count, 50)
            print(f"  {hour}: {bar} ({count})")
        print()
    
    if not args.stats and not args.aggregate:
        lines = highlight_matches(lines, args.pattern, use_color)
        output = format_output(lines, args.line_numbers, args.max_lines)
        if output:
            print(output)
    
    sys.exit(0)


if __name__ == '__main__':
    main()
