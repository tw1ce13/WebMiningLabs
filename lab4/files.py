"""Пути и ввод-вывод общие для обоих заданий."""

import csv
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
LAB3 = ROOT.parent / "lab3"
DATA = ROOT / "data"
OUTPUT = ROOT / "output"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, value):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def export_name(prefix):
    if not prefix or Path(prefix).name != prefix or prefix in {".", ".."}:
        raise ValueError("Префикс должен быть простым именем файла")
    OUTPUT.mkdir(exist_ok=True)
    return OUTPUT / prefix


def from_lab3(name):
    with (LAB3 / f"{name}_clean.csv").open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def scrape(spider, *options):
    with TemporaryDirectory() as temp:
        target = Path(temp) / "items.json"
        subprocess.run([sys.executable, str(LAB3 / "run_spider.py"), "--spider", spider,
                        "--output", str(target), *options], check=True)
        return load(target)


def unique(rows):
    seen_urls, seen_text = set(), set()
    for row in rows:
        key = (row["title"].casefold(), (row.get("summary") or row.get("description") or "").casefold())
        if row["url"] in seen_urls or key in seen_text:
            continue
        seen_urls.add(row["url"])
        seen_text.add(key)
        yield row
