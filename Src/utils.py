import csv
import json
import sys
from pathlib import Path

csv.field_size_limit(sys.maxsize)  # your chat log has huge cells (long messages)


def load_chat_log(path: Path) -> list[dict]:
    """Load the raw chat log CSV into a list of dicts."""
    rows = []
    with open(path, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(row)
    return rows


def load_json(path: Path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def write_jsonl(path: Path, records: list[dict]):
    """Write a list of dicts to a .jsonl file, one JSON object per line."""
    with open(path, 'w', encoding='utf-8') as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')


def read_jsonl(path: Path) -> list[dict]:
    records = []
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records