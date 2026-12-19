"""Распознавание русской речи и оценка громкости в секундных окнах."""

import wave
from functools import lru_cache
from pathlib import Path

import numpy as np

from common import ROOT, arguments, cached, load, process, save


@lru_cache(maxsize=1)
def recognizer(model):
    from faster_whisper import WhisperModel

    return WhisperModel(
        model, download_root=str(ROOT / "models"), device="cpu", compute_type="int8", cpu_threads=3
    )


def volume(audio):
    levels = []
    with wave.open(str(audio), "rb") as wav:
        hz = wav.getframerate()
        while chunk := wav.readframes(hz):
            samples = np.frombuffer(chunk, dtype="<i2") / 32768.0
            rms = float(np.sqrt(np.mean(samples**2)))
            levels.append(
                {"start": len(levels), "end": round(len(levels) + len(samples) / hz, 3), "rms": round(rms, 5)}
            )
    threshold = max(0.02, float(np.percentile([r["rms"] for r in levels], 85))) if levels else 0.02
    return levels, round(threshold, 5)


def transcribe(video, folder, out, args):
    parts = load(folder / "decomposition.json")
    if parts["settings"]["sha256"] != video["sha256"]:
        raise ValueError("Повторите decompose.py")
    settings = {"model": Path(args.model).name, "language": args.language, "sha256": video["sha256"]}
    path = out / "speech.json"
    data = cached(path, settings, args.force)
    if not data:
        data = {
            "settings": settings,
            "status": "нет звуковой дорожки",
            "segments": [],
            "volume": [],
            "threshold": None,
        }
        if parts["audio"]:
            audio = folder / parts["audio"]
            data["volume"], data["threshold"] = volume(audio)
            data["status"] = "речь не обнаружена"
            if any(r["rms"] > 0.0001 for r in data["volume"]):
                segments, info = recognizer(args.model).transcribe(
                    str(audio),
                    language=None if args.language == "auto" else args.language,
                    vad_filter=True,
                    word_timestamps=True,
                    condition_on_previous_text=False,
                )
                data["language"] = info.language
                for segment in segments:
                    end = min(segment.end, video["duration"])
                    if not segment.text.strip() or end <= segment.start:
                        continue
                    data["segments"].append(
                        {
                            "start": round(segment.start, 3),
                            "end": round(end, 3),
                            "text": segment.text.strip(),
                            "words": [
                                {"text": w.word.strip(), "time": round(w.start, 3)}
                                for w in segment.words or []
                                if segment.start <= w.start < end
                            ],
                        }
                    )
                if data["segments"]:
                    data["status"] = "распознано"
        save(path, data)
    text = " ".join(s["text"] for s in data["segments"])
    (out / "transcript.txt").write_text(text + "\n", encoding="utf-8")
    return {"status": data["status"], "segments": len(data["segments"])}


if __name__ == "__main__":
    parser = arguments(__doc__)
    parser.add_argument("--model", default="base")
    parser.add_argument("--language", default="ru")
    args = parser.parse_args()
    process("speech", lambda *item: transcribe(*item, args))
