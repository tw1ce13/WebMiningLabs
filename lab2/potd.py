"""Фотография дня Wikimedia Commons с подписью и атрибуцией."""

import argparse
from datetime import date
from pathlib import Path

from bs4 import BeautifulSoup

from lab2 import COMMONS, ROOT, SESSION, api, files


def caption(markup):
    soup = BeautifulSoup(markup, "html.parser")
    content = soup.select_one(".description") or soup
    text = content.get_text(" ", strip=True).partition("Template:Potd/")[0].strip()
    return (
        text.replace("( ", "(").replace(" )", ")").replace(" ,", ",").replace(" .", ".")
    )


def picture(day):
    title = f"Template:Potd/{day}"
    data = api(COMMONS, titles=title, prop="images", imlimit="max")
    images = data["query"]["pages"][0].get("images", [])
    if not images:
        raise ValueError(f"На {day} нет изображения")
    found = files([images[0]["title"]], 1280)
    if not found:
        raise ValueError(f"Нет метаданных изображения за {day}")
    item = found[0]
    description = item["description"]
    for lang in ["ru", "en"]:
        page = f"{title} ({lang})"
        try:
            text = caption(
                api(COMMONS, action="parse", page=page, prop="text")["parse"]["text"]
            )
        except ValueError:
            continue
        if text:
            description = text
            break
    if not description:
        raise ValueError("Описание не найдено")
    r = SESSION.get(item["image_url"], timeout=50)
    r.raise_for_status()
    suffix = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}.get(
        r.headers["Content-Type"].split(";")[0]
    )
    if not suffix:
        raise ValueError("Сервер не вернул растровый файл")
    path = (
        ROOT
        / Path(item["title"].split(":", 1)[1].replace(" ", "_"))
        .with_suffix(suffix)
        .name
    )
    credits = f"{description}\n\nWikimedia Commons · {day}\n{item['author']}\n{item['license']} {item['license_url']}\n{item['url']}\n"
    path.write_bytes(r.content)
    path.with_suffix(".txt").write_text(credits, encoding="utf8")
    print(path.name, credits)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--date", type=date.fromisoformat, default=date.today())
    picture(p.parse_args().date)
