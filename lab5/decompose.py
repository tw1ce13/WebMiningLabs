"""Извлечение кадров с исходными PTS и синхронной звуковой дорожки."""

import re

from common import arguments, cached, process, run, save


def extract(video, folder, _, args):
    step = args.step or round(max(0.5, min(1, video["duration"] / 20), video["duration"] / 300), 3)
    settings = {"sha256": video["sha256"], "step": step}
    path = folder / "decomposition.json"
    data = cached(path, settings, args.force)
    if (
        not data
        or (data["audio"] and not (folder / data["audio"]).is_file())
        or any(not (folder / f["file"]).is_file() for f in data["frames"])
    ):
        source = folder / video["file"]
        frames = folder / "frames"
        frames.mkdir(exist_ok=True)
        cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-y", "-i", source]
        filters = (
            f"select='isnan(prev_selected_t)+gte(t-prev_selected_t,{step})',scale='min(960,iw)':-2,showinfo"
        )
        log = run(
            *cmd,
            "-map",
            f"0:{video['stream']}",
            "-vf",
            filters,
            "-vsync",
            "vfr",
            "-q:v",
            "3",
            "-start_number",
            "0",
            frames / "%06d.jpg",
        ).stderr
        pts = re.findall(r"\bn:\s*(\d+)\s+pts:\s*-?\d+\s+pts_time:\s*([-+\d.eE]+)", log)
        samples = [
            {"time": max(0, round(float(t), 3)), "file": f"frames/{int(i):06}.jpg"}
            for i, t in pts
            if float(t) < video["duration"]
        ]
        if not samples or any(not (folder / f["file"]).is_file() for f in samples):
            raise ValueError("Не удалось сопоставить кадры и временные метки")
        audio = "audio.wav" if video["has_audio"] else None
        if audio:
            run(
                *cmd,
                "-map",
                "0:a:0",
                "-af",
                "aresample=async=1:first_pts=0",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "pcm_s16le",
                folder / audio,
            )
        data = {"settings": settings, "frames": samples, "audio": audio}
        save(path, data)
    return {"frames": len(data["frames"]), "step": step, "audio": bool(data["audio"])}


if __name__ == "__main__":
    parser = arguments(__doc__)
    parser.add_argument("--step", type=float, help="Интервал между кадрами в секундах")
    args = parser.parse_args()
    if args.step is not None and not 0 < args.step < float("inf"):
        parser.error("--step должен быть положительным числом")
    process("decomposition", lambda *item: extract(*item, args))
