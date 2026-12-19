"""Подготовка коротких примеров с русской озвучкой. Исходные файлы остаются локально."""

import os
import shutil
import sys
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from common import DATA, arguments, run

COMMONS = "https://upload.wikimedia.org/wikipedia/commons/"
# Имя, источник, название, длительность, эталон для проверки транскрипции.
VIDEOS = [
    (
        "station",
        "d/d6/Dampflokomotive_010509-8.webm",
        "На станции",
        9.5,
        "Поезд подходит к станции. У паровоза красные колёса. За ним видны зелёные вагоны.",
    ),
    (
        "wall",
        "9/9d/First_Great_Western_43004_in_Dawlish_2015.webm",
        "Каменная стена",
        9.5,
        "Поезд идёт вдоль каменной стены. Обратите внимание на синие вагоны и красные двери.",
    ),
    (
        "swiss",
        "5/59/Swiss_train.webm",
        "Швейцария",
        25,
        (
            "Перед нами железная дорога в Швейцарии. Сначала за травой видны только рельсы и дома. "
            "Из-за поворота появляется пассажирский поезд. На фоне зелёной горы хорошо видны белые вагоны. Поезд уходит вправо."
        ),
    ),
    (
        "geese",
        "2/2b/Geese_in_Jinjiangli_02.webm",
        "Гуси в Китае",
        15,
        (
            "В загоне собрались молодые гуси. Птицы тянутся к плетёной кормушке. Обратите внимание на "
            "серый цвет оперения. Сколько птиц подошло к кормушке?"
        ),
    ),
    (
        "gull",
        "1/12/Seagull_Feeding_Young_Croatia.webm",
        "Чайка в Хорватии",
        19,
        (
            "На камне у воды сидят птицы. Взрослая чайка кормит своих птенцов. Посмотрите, "
            "как птица наклоняет голову. Рядом с ней можно заметить двух птенцов."
        ),
    ),
    (
        "park",
        "3/3c/Bird_feeding_King_James_Park.webm",
        "В лондонском парке",
        22,
        (
            "Сегодня мы наблюдаем за птицами в парке. У самого берега собрались лебеди и утки. "
            "Можно посмотреть на поведение птиц во время кормления. Обратите внимание на клюв и крылья."
        ),
    ),
]


SLIDES = [
    (
        "focus",
        ("camera", "clock_motion"),
        "Фокус и движение",
        13,
        (
            "Чтобы сделать резкую фотографию, фотограф поставил камеру на штатив. "
            "А на следующем снимке видны следы движения камеры. Часы на стене получились размытыми."
        ),
    ),
    (
        "light",
        ("coffee", "camera"),
        "Свет и тень",
        12,
        (
            "На цветной фотографии свет отражается от чашки и ложки. "
            "На второй фотографии хорошо виден тёмный силуэт человека с камерой на фоне светлого неба."
        ),
    ),
    (
        "texture",
        ("chelsea", "coffee"),
        "Детали крупным планом",
        14,
        (
            "На фотографии кошки видны отдельные волоски. Фотограф выбрал крупный план. "
            "На следующей фотографии можно сравнить гладкую поверхность чашки и рисунок дерева на столе."
        ),
    ),
]


def get_source(relative, directory):
    path = directory / Path(relative).name
    if path.is_file():
        return path
    url = (
        COMMONS + relative
        if relative.endswith(".webm")
        else "https://raw.githubusercontent.com/scikit-image/scikit-image/v0.24.0/skimage/data/" + relative
    )
    request = Request(url, headers={"User-Agent": "WebMiningLab/1.0 (classroom research)"})
    try:
        with urlopen(request, timeout=90) as source, path.with_suffix(".part").open("wb") as target:
            shutil.copyfileobj(source, target)
    except HTTPError as exc:
        if exc.code == 429:
            delay = exc.headers.get("Retry-After", "600")
            raise SystemExit(f"Лимит запросов. Повторите команду через {delay} с. Загрузки сохранены.")
        raise
    path.with_suffix(".part").replace(path)
    return path


def narrate(base, text):
    if sys.platform == "darwin":
        path = base.with_suffix(".aiff")
        run("say", "-v", "Milena", "-o", path, text)
    else:
        path = base.with_suffix(".wav")
        if os.name == "nt":
            script = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                "$s.SelectVoiceByHints('NotSet', 'NotSet', 0, [cultureinfo]'ru-RU'); "
                "$s.SetOutputToWaveFile($env:DEMO_WAV); $s.Speak($env:DEMO_TEXT); $s.Dispose()"
            )
            os.environ.update(DEMO_TEXT=text, DEMO_WAV=str(path))
            run("powershell", "-NoProfile", "-Command", script)
        else:
            run("espeak-ng", "-v", "ru", "-w", path, text)
    if path.stat().st_size <= 4096:
        raise ValueError("Проверьте наличие русского голоса в системе")
    return path


def make_video(source, voice, title, length, output):
    temp = output.with_suffix(".part.mp4")
    run(
        "ffmpeg",
        "-loglevel",
        "error",
        "-nostdin",
        "-y",
        "-i",
        source,
        "-i",
        voice,
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-vf",
        "scale=640:-2",
        "-af",
        "adelay=400,apad",
        "-t",
        str(length),
        "-metadata",
        f"title={title}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-movflags",
        "+faststart",
        temp,
    )
    temp.replace(output)


def make_slides(sources, voice, title, length, output):
    """Ровно одна монтажная склейка в середине каждой пары снимков."""
    temp = output.with_suffix(".part.mp4")
    filt = (
        "scale=640:420:force_original_aspect_ratio=decrease,"
        "pad=640:420:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p"
    )
    run(
        "ffmpeg",
        "-loglevel",
        "error",
        "-nostdin",
        "-y",
        "-loop",
        "1",
        "-t",
        str(length / 2),
        "-i",
        sources[0],
        "-loop",
        "1",
        "-t",
        str(length / 2),
        "-i",
        sources[1],
        "-i",
        voice,
        "-filter_complex",
        f"[0:v]{filt}[a];[1:v]{filt}[b];[a][b]concat=n=2:v=1:a=0[v]",
        "-map",
        "[v]",
        "-map",
        "2:a",
        "-af",
        "adelay=400,apad",
        "-t",
        str(length),
        "-metadata",
        f"title={title}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        temp,
    )
    temp.replace(output)


def main():
    parser = arguments(__doc__)
    parser.add_argument("--source-dir", type=Path, default=DATA / "originals")
    args = parser.parse_args()
    destination = DATA / "demo"
    destination.mkdir(parents=True, exist_ok=True)
    args.source_dir.mkdir(parents=True, exist_ok=True)
    downloaded = False
    for name, relative, title, length, text in VIDEOS + SLIDES:
        output = destination / f"{name}.mp4"
        if output.exists() and not args.force:
            continue
        if isinstance(relative, tuple):
            sources = [get_source(photo + ".png", args.source_dir) for photo in relative]
            make_slides(sources, narrate(destination / name, text), title, length, output)
        else:
            if not (args.source_dir / Path(relative).name).exists():
                if downloaded:
                    time.sleep(50)
                downloaded = True
            source = get_source(relative, args.source_dir)
            make_video(source, narrate(destination / name, text), title, length, output)
        print(output.name, "готово")


if __name__ == "__main__":
    main()
