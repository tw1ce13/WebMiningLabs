"""Локальный поиск по событиям с переходом к кадру или слову."""

import argparse
from pathlib import Path
from urllib.parse import quote

import gradio as gr

from common import DATA, RESULTS, load, videos


def catalog():
    stats = {v["id"]: v for v in load(RESULTS / "vision_summary.json")["videos"]}
    include = {v["id"]: v for v in videos()}
    topics = load(RESULTS / "topics.json")
    allowed, entries = [], []
    for entry in topics["videos"]:
        key = entry["id"]
        if key not in include or key not in stats or Path(key).name != key:
            continue
        video = include[key]
        report = load(RESULTS / key / "events.json")
        if report["sha256"] != video["sha256"]:
            continue
        path = (DATA / key / video["file"]).resolve()
        url = ""
        if path.is_file() and path.is_relative_to(DATA.resolve()) and path.stem == "source":
            allowed.append(str(path))
            url = "/gradio_api/file=" + quote(path.as_posix(), safe="/:")
        entries.append(
            {
                **entry,
                "url": url,
                "duration": video["duration"],
                "objects": stats[key]["classes"],
                "events": report["events"],
                "status": load(RESULTS / key / "speech.json")["status"],
            }
        )
    if not entries:
        raise SystemExit("Нет обработанных видео. Запустите этапы до topics.py включительно.")
    return {"clips": entries, "topics": topics["clusters"]}, allowed


TEMPLATE = """
<div class="archive">
  <h1>Поиск по видеозаписям</h1>
  <div class="filters">
    <label>Найти в коллекции<input type="search" placeholder="Слово, объект или сцена"></label>
    <label>События<select id="kind"><option value="">Все типы</option></select></label>
  </div>
  <div class="columns">
    <div><div class="count" aria-live="polite"></div><div class="library"></div></div>
    <section>
      <h2></h2><div class="summary"></div>
      <video controls playsinline preload="metadata"></video><p class="notice"></p>
      <div class="tracks"></div><div class="hits"></div>
    </section>
  </div>
</div>
"""

STYLE = """
.archive {font-family: var(--font); color: var(--body-text-color); line-height:1.5; padding:14px}
h1 {font-size:1.6rem; margin:0 0 18px} h2 {font-size:1.2rem}
.filters,.columns {display:grid; gap:18px; grid-template-columns: minmax(220px,1fr) 2fr}
.filters {grid-template-columns: 2fr 1fr; margin-bottom:22px}
label,.count,.summary,.notice {font-size:14px}
input,select,button {display:block; width:100%; padding:10px; font:inherit; text-align:left;
 color:inherit; background:var(--block-background-fill); border:1px solid var(--border-color-primary);
 border-radius:7px; margin-top:6px}
button {cursor:pointer} button:hover,button.selected {border-color:#159b90; box-shadow:inset 3px 0 #159b90}
button small {display:block; opacity:.85}
video {width:100%; max-height:360px; background:#152439; margin:14px 0; border-radius:8px}
video[hidden] {display:none}
.row {display:grid; grid-template-columns:78px auto; align-items:center; font-size:13px}
.track {height:18px; background:#80808021; border-radius:4px; position:relative; margin:4px 0}
.track button {position:absolute; height:18px; padding:0; margin:0; border:none; opacity:.85; border-radius:3px}
.track button:hover {opacity:1; outline:2px solid currentColor}
.hits {max-height:280px; overflow:auto; padding-top:8px}
.hits button {font-size:14px; padding:8px; border-left-width:4px}
@media (max-width:700px) {.filters,.columns {grid-template-columns:1fr; gap:12px} .library {max-height:180px;overflow:auto}}
"""


def build():
    data, allowed = catalog()
    with gr.Blocks(title="Поиск по видеозаписям", analytics_enabled=False) as app:
        gr.HTML(
            value=data,
            html_template=TEMPLATE,
            css_template=STYLE,
            js_on_load=Path(__file__).with_name("timeline.js").read_text(encoding="utf-8"),
        )
    return app, allowed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=7860)
    args = parser.parse_args()
    app, allowed = build()
    app.launch(server_name="127.0.0.1", server_port=args.port, allowed_paths=allowed, share=False)
