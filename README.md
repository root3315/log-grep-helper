# log-grep-helper

Quick grep utility I wrote because I kept forgetting grep flags and wanted something tailored for log files.

## Why

Regular `grep` is great but sometimes I need:
- Time range filtering (show me errors between 2pm and 4pm)
- Log level filtering (just ERROR and WARN, skip the DEBUG noise)
- Pretty output with highlighted matches
- Quick stats on how many matches per hour

This does that without a bunch of pipes and awk incantations.

## Installation

```bash
pip install -r requirements.txt
```

Or just run it directly if you're lazy:
```bash
python log_grep_helper.py -p "error" app.log
```

## Usage

Basic search:
```bash
python log_grep_helper.py -p "timeout" app.log
python log_grep_helper.py -p "500" logs/
python log_grep_helper.py -p "exception" logs/ -r
```

Filter by log level:
```bash
python log_grep_helper.py -p "failed" -l ERROR -l WARN app.log
```

Time range filtering:
```bash
python log_grep_helper.py -p "error" app.log --start "2024-01-15 10:00:00" --end "2024-01-15 14:00:00"
```

Get stats:
```bash
python log_grep_helper.py -p "error" app.log --stats
python log_grep_helper.py -p "error" app.log --stats --aggregate
```

Just count matches:
```bash
python log_grep_helper.py -p "error" app.log -c
```

## Options

| Option | Description |
|--------|-------------|
| `-p, --pattern` | Search pattern (regex supported) |
| `-l, --level` | Filter by log level (DEBUG, INFO, WARN, ERROR, CRITICAL) |
| `-r, --recursive` | Search directories recursively |
| `--start` | Start time filter |
| `--end` | End time filter |
| `-n, --line-numbers` | Show line numbers |
| `-c, --count` | Show only match count |
| `--stats` | Show match statistics |
| `--aggregate` | Show hourly distribution |
| `--max-lines` | Limit output lines |
| `--no-color` | Disable colored output |

## Supported timestamp formats

- `2024-01-15T10:30:45`
- `2024-01-15 10:30:45`
- `15/Jan/2024:10:30:45`
- `Jan 15 10:30:45`

## Notes

- Case-insensitive matching by default
- Colors only when outputting to terminal
- Handles UTF-8 files, ignores binary garbage
- Recursively finds `.log` and `.txt` files in directories

## Running Tests

```bash
pytest test_log_grep_helper.py -v
```
