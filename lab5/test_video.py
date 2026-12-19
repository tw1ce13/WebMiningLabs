"""Регрессионные проверки. Не скачивают модели и не меняют results."""

import shutil
import tempfile
import unittest
import wave
from argparse import Namespace
from pathlib import Path

from collect import probe, public_source
from common import load, run
from decompose import extract
from evaluate import distance, words
from events import timeline
from speech import transcribe, volume
from topics import group


class PipelineTests(unittest.TestCase):
    def test_interrupted_detection(self):
        def frame(t, n, change=0):
            return {"time": t, "objects": [{"class": "train"}] * n, "change": change}

        frames = [frame(0, 1), frame(0.59, 3), frame(1.1, 0, 0.41), frame(1.8, 1)]
        items = timeline(frames, {"segments": [], "threshold": None}, 2.1, 0.2)
        objects = [e for e in items if e["type"] == "object"]
        self.assertEqual(
            [(e["start"], e["end"], e["max_count"]) for e in objects], [(0, 1.1, 3), (1.8, 2.1, 1)]
        )
        self.assertEqual([e["start"] for e in items if e["type"] == "scene"], [0, 1.1])

    def test_loud_interval(self):
        windows = [{"start": i, "end": i + 1, "rms": x} for i, x in enumerate([0.02, 0.08, 0.12])]
        speech = {"segments": [], "volume": windows, "threshold": 0.08}
        self.assertEqual(
            timeline([], speech, 2.5, 0.2),
            [{"type": "sound", "text": "Громкий фрагмент", "start": 1, "end": 2.5, "peak_rms": 0.12}],
        )

    def test_no_voice_and_short_tail(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "silence.wav"
            with wave.open(str(path), "wb") as wav:
                wav.setparams((1, 2, 16000, 0, "NONE", ""))
                wav.writeframes(bytes(40000))
            levels, threshold = volume(path)
            self.assertEqual(levels[-1], {"start": 1, "end": 1.25, "rms": 0})
            self.assertGreater(threshold, 0)

    def test_word_errors(self):
        self.assertEqual(distance(words("Зелёные вагоны."), words("зеленые вагоны")), 0)
        self.assertEqual(distance(words("у паровоза"), words("упровозы")), 2)

    def test_degenerate_topics(self):
        report = group([{}, {}], ["вагон поезд", "вагон поезд"], 10)
        self.assertEqual(len(report["clusters"]), 1)
        self.assertIsNone(report["silhouette"])

    def test_sources(self):
        self.assertEqual(public_source("a/b.mp4"), "b.mp4")
        self.assertEqual(public_source("https://example.org/test?a=7"), "https://example.org/test")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Нужен FFmpeg")
    def test_video_without_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder / "тест без звука.mp4"
            run(
                "ffmpeg",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=c=blue:size=128x96:duration=1.2:rate=7",
                "-an",
                "-c:v",
                "mpeg4",
                path,
            )
            video = dict(probe(path), file=path.name, sha256="test")
            self.assertFalse(video["has_audio"])
            options = Namespace(step=0.5, force=False, model="base", language="ru")
            extract(video, folder, folder, options)
            samples = load(folder / "decomposition.json")["frames"]
            self.assertEqual(len(samples), 3)
            self.assertAlmostEqual(samples[1]["time"], 4 / 7, places=3)
            result = transcribe(video, folder, folder, options)
            self.assertEqual(result["status"], "нет звуковой дорожки")
            self.assertEqual(result["segments"], 0)


if __name__ == "__main__":
    unittest.main()
