"""Повторяемый офлайн-анализ двух экспортов Scrapy."""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from scipy.stats import zscore

BASE = Path(__file__).resolve().parent


def prepare(frame, label):
    frame = frame.replace(r"^\s*$", pd.NA, regex=True).copy()
    if "price" in frame:
        price = pd.to_numeric(frame.price, errors="coerce")
        frame["price"] = price.where(np.isfinite(price) & (price > 0))
    missing = frame.isna().sum()
    logs = [label, f"Строк в экспорте — {len(frame)}",
            "Пропуски по столбцам — " + ", ".join(f"{k} ({n})" for k, n in missing.items())]
    valid = frame.title.notna() & frame.url.str.match(r"^https?://[^/\s]+", na=False)
    logs.append(f"Без названия или ссылки — {(~valid).sum()}")
    frame = frame.loc[valid].copy()
    logs.append(f"Повторных URL — {frame.url.duplicated().sum()}")
    frame = frame.drop_duplicates(subset="url").copy()
    for field in ("tags", "summary", "description", "normalized_description", "published"):
        if field in frame:
            frame[field] = frame[field].fillna("")
    return frame, logs


def describe_prices(products):
    products = products.copy()
    median = products.price.median()
    if pd.isna(median):
        raise ValueError("Нет положительных цен для расчёта медианы")
    products["price"] = products.price.fillna(median)
    modes = products.category.mode()
    products["category"] = products.category.fillna(modes.iloc[0] if len(modes) else "unknown")
    values = products.price.astype(float)
    q1, q3 = values.quantile([0.25, 0.75])
    iqr = q3 - q1
    low, high = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    extreme = ~values.between(low, high)
    z = np.abs(zscore(values.to_numpy())) > 3 if values.nunique() > 1 else np.zeros(len(values), bool)
    logs = [
        f"Медиана — {median:.2f} USD",
        f"Квартили Q1 и Q3 — {q1:.2f} и {q3:.2f} USD",
        f"IQR — {iqr:.2f} USD. Границы от {low:.2f} до {high:.2f} USD",
        f"За пределами трёх стандартных отклонений — {z.sum()}",
        f"За пределами правила 1,5 IQR — {extreme.sum()}",
        f"Исключено по объединению двух критериев — {(z | extreme).sum()}",
    ]
    return products.loc[~(z | extreme)], values, logs


def boxplot(values, filename):
    sns.set_theme(style="whitegrid")
    fig, ax = plt.subplots(figsize=(9, 3.5), layout="constrained")
    sns.boxplot(x=values, width=.45, color="#78C3C3", ax=ax)
    sns.stripplot(x=values, color="#0D364B", size=3, alpha=.65, jitter=False, ax=ax)
    ax.set(xlabel="Цена, USD", yticks=[])
    ax.set_title(f"Цены до фильтрации  ·  {len(values)} товаров", loc="left", pad=20, weight="bold")
    ax.text(values.median(), -.30, f"Медиана {values.median():.2f}", ha="center", color="#0D364B")
    sns.despine(left=True)
    fig.savefig(filename, dpi=160)
    plt.close(fig)


def main():
    news, news_info = prepare(pd.read_json(BASE / "news.json"), "Новости")
    rows, product_info = prepare(pd.read_csv(BASE / "products.csv"), "Товары")
    products, values, price_info = describe_prices(rows)
    for label, data in (("news", news), ("products", products)):
        data.to_csv(BASE / f"{label}_clean.csv", index=False, encoding="utf-8-sig")
    boxplot(values, BASE / "price_boxplot.png")
    lines = [*news_info, f"После очистки — {len(news)}", "",
             *product_info, *price_info, f"После очистки — {len(products)}"]
    report = "\n".join(lines) + "\n"
    (BASE / "analysis.txt").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
