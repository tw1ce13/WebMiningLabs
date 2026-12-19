"""Синхронизация речи, громкости, детекций и смен сцен."""

from collections import Counter
from itertools import groupby

from common import arguments, load, process, save


def timeline(frames, speech, duration, cut):
    items = [{"type": "speech", **segment} for segment in speech["segments"]]
    if speech["threshold"] is not None:
        for loud, group in groupby(speech["volume"], lambda w: w["rms"] >= speech["threshold"]):
            if loud:
                windows = list(group)
                if windows[0]["start"] < duration:
                    items.append(
                        {
                            "type": "sound",
                            "text": "Громкий фрагмент",
                            "start": windows[0]["start"],
                            "end": min(duration, windows[-1]["end"]),
                            "peak_rms": max(w["rms"] for w in windows),
                        }
                    )

    # Интервал класса длится до первого кадра, на котором этот класс исчез.
    active, scene = {}, None
    for number, frame in enumerate(frames):
        t = frame["time"]
        end = frames[number + 1]["time"] if number + 1 < len(frames) else duration
        if scene is None or frame["change"] >= cut:
            scene = {"type": "scene", "text": "", "start": t, "end": end, "classes": Counter()}
            items.append(scene)
        scene["end"] = end
        present = Counter(obj["class"] for obj in frame["objects"])
        scene["classes"].update(present.keys())
        active = {name: event for name, event in active.items() if name in present}
        for name, count in present.items():
            if name not in active:
                active[name] = {"type": "object", "text": name, "start": t, "max_count": 0}
                items.append(active[name])
            active[name]["end"] = end
            active[name]["max_count"] = max(count, active[name]["max_count"])

    for index, scene in enumerate((i for i in items if i["type"] == "scene"), 1):
        labels = ", ".join(label for label, _ in scene.pop("classes").most_common(3))
        scene["text"] = f"Сцена {index} · {labels or 'нет детекций'}"
    return sorted(items, key=lambda x: (x["start"], x["type"]))


def combine(video, folder, out, args):
    vision, speech = load(folder / "objects.json"), load(out / "speech.json")
    if any(result["settings"]["sha256"] != video["sha256"] for result in (vision, speech)):
        raise ValueError("Входной ролик изменился. Повторите распознавание.")
    items = timeline(vision["frames"], speech, video["duration"], args.cut)
    save(out / "events.json", {"sha256": video["sha256"], "cut": args.cut, "events": items})
    return {"events": len(items), "counts": dict(Counter(e["type"] for e in items))}


if __name__ == "__main__":
    parser = arguments(__doc__)
    parser.add_argument("--cut", type=float, default=0.15, help="Порог изменения яркости")
    args = parser.parse_args()
    if not 0 < args.cut <= 1:
        parser.error("Порог смены сцены должен лежать в (0, 1]")
    process("events", lambda *item: combine(*item, args))
