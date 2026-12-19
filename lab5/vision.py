"""Детекция объектов и оценка изменений между соседними кадрами."""

from collections import Counter
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from common import ROOT, arguments, cached, load, process, save


@lru_cache(maxsize=1)
def detector(model):
    from ultralytics import YOLO

    return YOLO(model)


def analyze(video, folder, _, args):
    source = load(folder / "decomposition.json")
    if source["settings"]["sha256"] != video["sha256"]:
        raise ValueError("Повторите decompose.py")
    settings = {**source["settings"], "model": args.model.name, "confidence": args.confidence}
    path = folder / "objects.json"
    records = cached(path, settings, args.force)
    if not records:
        model = detector(str(args.model))
        previous, frames = None, []
        for sample in source["frames"]:
            image = cv2.imdecode(np.fromfile(folder / sample["file"], dtype=np.uint8), 1)
            gray = cv2.cvtColor(cv2.resize(image, (32, 18), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
            delta = 0 if previous is None else cv2.absdiff(gray, previous).mean() / 255
            previous = gray
            result = model.predict(image, conf=args.confidence, device="cpu", verbose=False)[0]
            objects = []
            for x1, y1, x2, y2, score, label in result.boxes.data.tolist():
                objects.append(
                    {
                        "class": result.names[int(label)],
                        "score": round(score, 4),
                        "xyxy": [round(x) for x in (x1, y1, x2, y2)],
                    }
                )
            frames.append(
                {
                    "time": sample["time"],
                    "brightness": round(float(gray.mean()), 2),
                    "change": round(float(delta), 4),
                    "objects": objects,
                }
            )
        records = {"settings": settings, "frames": frames}
        save(path, records)
    frames = records["frames"]
    counts = Counter(obj["class"] for f in frames for obj in f["objects"])
    return {
        "frames": len(frames),
        "detections": counts.total(),
        "classes": dict(counts),
        "mean_brightness": round(sum(f["brightness"] for f in frames) / len(frames), 1),
    }


if __name__ == "__main__":
    parser = arguments(__doc__)
    parser.add_argument("--model", type=Path, default=ROOT / "models" / "yolov8n.pt")
    parser.add_argument("--confidence", type=float, default=0.4)
    args = parser.parse_args()
    if not 0 < args.confidence < 1:
        parser.error("Порог уверенности должен быть между 0 и 1")
    args.model.parent.mkdir(parents=True, exist_ok=True)
    process("vision", lambda *item: analyze(*item, args))
