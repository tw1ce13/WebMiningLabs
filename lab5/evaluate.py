"""Сопоставление распознанных слов с репликами демонстрационного набора."""

import re

from common import RESULTS, load, save, videos
from demo import SLIDES, VIDEOS


def words(text):
    return re.findall(r"[а-яa-z0-9]+", text.casefold().replace("ё", "е"))


def distance(reference, prediction):
    """Редакционное расстояние по последовательностям слов."""
    row = list(range(len(prediction) + 1))
    for i, original in enumerate(reference, 1):
        previous, row = row, [i]
        for j, guessed in enumerate(prediction, 1):
            row.append(min(previous[j] + 1, row[j - 1] + 1, previous[j - 1] + (original != guessed)))
    return row[-1]


if __name__ == "__main__":
    scripts = {name + ".mp4": words(text) for name, _, _, _, text in VIDEOS + SLIDES}
    rows = []
    for video in videos():
        if video["source"] not in scripts:
            continue
        speech = load(RESULTS / video["id"] / "speech.json")
        if speech["settings"]["sha256"] != video["sha256"]:
            raise SystemExit("Перед проверкой выполните speech.py")
        reference = scripts[video["source"]]
        actual = words(" ".join(s["text"] for s in speech["segments"]))
        errors = distance(reference, actual)
        rows.append(
            {
                "title": video["title"],
                "words": len(reference),
                "edits": errors,
                "wer": round(errors / len(reference), 4),
            }
        )
    if not rows:
        raise SystemExit("Этот расчёт применим только к видео из demo.py")
    wer = round(sum(r["edits"] for r in rows) / sum(r["words"] for r in rows), 4)
    save(RESULTS / "evaluation.json", {"videos": rows, "wer": wer})
    print("WER", wer)
