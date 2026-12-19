"""Сбор локальных и сетевых видео с техническими метаданными."""

import hashlib
import json
import math
import re
import shutil
from pathlib import Path
from urllib.parse import urlsplit

from common import DATA, RESULTS, ROOT, arguments, load, run, save


def probe(path):
    info = json.loads(
        run("ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path).stdout
    )
    streams, fmt = info["streams"], info["format"]
    v = next(
        (
            s
            for s in streams
            if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")
        ),
        None,
    )
    if v is None:
        raise ValueError("Видеопоток отсутствует")
    length = float(fmt.get("duration", v.get("duration", 0)))
    if not math.isfinite(length) or length <= 0:
        raise ValueError("Неизвестная длительность")
    return {
        "duration": round(length, 3),
        "width": v["width"],
        "height": v["height"],
        "codec": v["codec_name"],
        "stream": v["index"],
        "fps": v.get("avg_frame_rate"),
        "size": path.stat().st_size,
        "bit_rate": fmt.get("bit_rate"),
        "has_audio": any(s["codec_type"] == "audio" for s in streams),
        "title": fmt.get("tags", {}).get("title"),
    }


def download(url, folder, force):
    from yt_dlp import YoutubeDL
    from yt_dlp.utils import DownloadError

    options = {
        "outtmpl": str(folder / "source.%(ext)s"),
        "noplaylist": True,
        "format": "bv*[height<=720]+ba/b[height<=720]/b",
        "merge_output_format": "mp4",
        "overwrites": force,
        "quiet": True,
        "socket_timeout": 30,
    }
    with YoutubeDL(options) as client:
        try:
            response = client.extract_info(url, download=True)
        except DownloadError as exc:
            raise ValueError("Площадка не предоставила видео. Проверьте доступность ссылки.") from exc
        source = Path(
            response.get("requested_downloads", [{}])[0].get("filepath") or client.prepare_filename(response)
        )
        metadata = {
            k: response.get(k)
            for k in ("title", "description", "upload_date", "view_count", "tags", "uploader")
        }
    return source, metadata


def collect(line, directory, force):
    remote = line.startswith(("https://", "http://"))
    path = None if remote else (directory / Path(line).expanduser()).resolve()
    stem = "url" if remote else re.sub(r"[^\w-]", "_", path.stem)[:50] or "video"
    key = stem + "-" + hashlib.sha256(line.encode()).hexdigest()[:8]
    folder = DATA / key
    folder.mkdir(parents=True, exist_ok=True)
    manifest = folder / "metadata.json"
    if not remote and not path.is_file():
        raise ValueError("Файл не найден")
    stamp = None if remote else path.stat().st_mtime_ns
    if not force and manifest.exists():
        before = load(manifest)
        if before["stamp"] == stamp and (folder / before["video"]["file"]).is_file():
            return before["video"]
    if remote:
        source, meta = download(line, folder, force)
    else:
        source = folder / ("source" + path.suffix.lower())
        if source != path:
            shutil.copyfile(path, source)
        meta = {}
    item = probe(source)
    meta["title"] = meta.get("title") or item["title"] or (key if remote else path.stem)
    with source.open("rb") as fp:
        digest = hashlib.file_digest(fp, "sha256").hexdigest()
    item.update(id=key, file=source.name, source=public_source(line), sha256=digest, **meta)
    save(manifest, {"stamp": stamp, "video": item})
    return item


def public_source(line):
    if line.startswith(("https://", "http://")):
        url = urlsplit(line)
        return f"{url.scheme}://{url.hostname}{url.path}"
    return Path(line).name


def main():
    parser = arguments(__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "videos.txt")
    args = parser.parse_args()
    lines = args.input.read_text(encoding="utf-8-sig").splitlines()
    videos, errors = [], []
    for line in dict.fromkeys(s.strip() for s in lines):
        if not line or line.startswith("#"):
            continue
        try:
            item = collect(line, args.input.parent, args.force)
            videos.append(item)
            print(item["title"], item["duration"], "с")
        except (OSError, ValueError, RuntimeError, KeyError, ImportError) as exc:
            print(f"{public_source(line)} пропущен. {exc}")
            errors.append(
                {"source": public_source(line), "error": str(exc).replace(line, public_source(line))}
            )
    if videos:
        save(RESULTS / "collection.json", {"videos": videos, "errors": errors})
    else:
        save(RESULTS / "collection_errors.json", errors)
        raise SystemExit("Нет доступных роликов. Проверьте videos.txt и журнал ошибок.")


if __name__ == "__main__":
    main()
