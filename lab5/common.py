"""Общие пути и журнал обработки отдельных роликов."""

import argparse
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(os.environ.get("VIDEO_LAB_ROOT", Path(__file__).parent)).resolve()
DATA = ROOT / "data"
RESULTS = ROOT / "results"


def arguments(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--force", action="store_true", help="Пересчитать этап")
    return parser


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".tmp")
    part.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    part.replace(path)


def run(*cmd):
    result = subprocess.run(cmd, check=False, capture_output=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise ValueError(
            result.stderr.strip().splitlines()[-1]
            if result.stderr.strip()
            else f"{cmd[0]} завершился с кодом {result.returncode}"
        )
    return result


def videos():
    return load(RESULTS / "collection.json")["videos"]


def process(stage, action):
    """Ошибка отдельного файла остаётся в отчёте, остальные продолжают обрабатываться."""
    successes, errors = [], []
    for video in videos():
        key = video["id"]
        try:
            summary = action(video, DATA / key, RESULTS / key)
            successes.append({"id": key, **summary})
            print(key, summary)
        except (OSError, ValueError, RuntimeError, KeyError, ImportError) as exc:
            errors.append({"id": key, "error": str(exc)})
            print(f"{key} пропущен. {exc}")
    save(RESULTS / f"{stage}_summary.json", {"videos": successes, "errors": errors})
    if not successes:
        raise SystemExit(f"Нет результатов этапа {stage}. Проверьте журнал.")


def cached(path, settings, force):
    if not force and path.is_file():
        value = load(path)
        if value.get("settings") == settings:
            return value
    return None
