"""Подготовка отдельных корпусов без изменения исходных JSON."""

import re
from functools import lru_cache

from bs4 import BeautifulSoup
from ftfy import fix_text
from pymorphy3 import MorphAnalyzer
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

from files import DATA, load, save, unique

MORPH = MorphAnalyzer()
STOP = set("""
это этот тот он она они оно который какой другой свой их наш нам вы ваш весь любой один два три пять
как так прежде быть для или где что ещё еще только все уже чем при без среди нет также когда после
мочь стать такой год месяц день заявить пройти пройдёт состояться свой каждый самый являться
сфу сибирский федеральный университет красноярск красноярский
""".split()) | ENGLISH_STOP_WORDS
TOKEN = re.compile(r"[а-яё]{3,}(?:-[а-яё]{3,})*|[a-z][a-z0-9]{2,}", flags=re.IGNORECASE)


@lru_cache(maxsize=60000)
def lemma(word):
    return MORPH.parse(word)[0].normal_form if not word.isascii() else word


def tokenize(text):
    plain = BeautifulSoup(fix_text(text), "html.parser").get_text(" ").casefold()
    words = (lemma(t) for t in TOKEN.findall(plain))
    return [word for word in words if len(word) >= 3 and word not in STOP]


def prepare(rows):
    documents = []
    for row in unique(sorted(rows, key=lambda r: r["url"])):
        text = " ".join(row.get(key, "") or "" for key in ("title", "summary", "description", "review_text"))
        tokens = tokenize(text)
        if len(tokens) >= 5:
            documents.append({"url": row["url"], "title": row["title"], "tokens": tokens})
    return documents


def main():
    for dataset in ("news", "products"):
        source = load(DATA / f"{dataset}.json")
        rows = prepare(source)
        save(DATA / f"{dataset}_tokens.json", rows)
        print(f"{dataset} — из {len(source)} документов осталось {len(rows)}")


if __name__ == "__main__":
    main()
