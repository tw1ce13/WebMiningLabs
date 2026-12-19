const {clips, topics} = props.value;
const find = selector => element.querySelector(selector);
const search = find("input"), kind = find("#kind"), player = find("video");
const types = {scene:"Сцена", object:"Объект", speech:"Речь", sound:"Звук"};
const colors = {scene:"#697998", object:"#097b83", speech:"#6d57bc", sound:"#cd7823"};
const aliases = {train:"поезд", bird:"птица", person:"человек", car:"автомобиль машина",
                 cup:"чашка", mouse:"мышь", "dining table":"стол", clock:"часы", dog:"собака", cat:"кошка", bus:"автобус"};
const normalize = text => text.toLowerCase().replaceAll("ё", "е");
const pad = n => String(n).padStart(2, "0");
const time = t => pad(Math.floor(t/60)) + ":" + pad(Math.floor(t%60)) + "." + Math.floor(t*10+1e-8)%10;
let current;
function add(parent, tag, text, style = "") {
    const node = document.createElement(tag);
    node.className = style;
    node.textContent = text;
    parent.append(node);
    return node;
}
for (const [key, label] of Object.entries(types)) add(kind, "option", label).value = key;

function play(t) {
    if (!current.url) return;
    player.currentTime = t;
    player.play().catch(() => find(".notice").textContent = "Для запуска нажмите кнопку воспроизведения.");
}

function show(clip, events, query) {
    if (clip !== current) {
        current = clip;
        player.pause();
        player.hidden = !clip.url;
        if (clip.url) player.src = clip.url;
        else player.removeAttribute("src");
        player.load();
    }
    find("h2").textContent = clip.title;
    find(".notice").textContent = clip.url ? "" : "Для воспроизведения подготовьте исходные видео и выполните collect.py.";
    const stats = Object.entries(clip.objects).map(([name, count]) => name + " × " + count);
    find(".summary").textContent = [time(clip.duration), "Речь — " + clip.status, ...stats].join("  ·  ");
    const tracks = find(".tracks"), hits = find(".hits");
    tracks.replaceChildren();
    hits.replaceChildren();
    const lanes = {};
    for (const [key, label] of Object.entries(types)) {
        if (kind.value && kind.value !== key) continue;
        const row = add(tracks, "div", "", "row");
        add(row, "span", label);
        lanes[key] = add(row, "div", "", "track");
    }
    const objectEnds = [];
    for (const event of events) {
        const word = query && event.words?.find(w => normalize(w.text).includes(query));
        const start = word ? word.time : event.start;
        const label = time(start) + " – " + time(event.end) + "  ·  " + types[event.type] + "  ·  " + event.text;
        const mark = add(lanes[event.type], "button", "");
        if (event.type === "object") {
            let index = objectEnds.findIndex(end => end <= start);
            if (index < 0) index = objectEnds.length;
            objectEnds[index] = event.end;
            mark.style.top = (index * 20) + "px";
            lanes.object.style.height = (objectEnds.length * 20 - 2) + "px";
        }
        mark.title = label;
        mark.setAttribute("aria-label", label);
        mark.style.background = colors[event.type];
        mark.style.left = 100*start/clip.duration + "%";
        mark.style.width = Math.max(.35, 100*(event.end-start)/clip.duration) + "%";
        const button = add(hits, "button", label);
        button.style.borderLeftColor = colors[event.type];
        button.disabled = mark.disabled = !clip.url;
        button.onclick = mark.onclick = () => play(start);
    }
    if (!events.length) hits.textContent = "Событий нет";
}

function filter(preferred) {
    const query = normalize(search.value.trim());
    const library = find(".library");
    library.replaceChildren();
    const matches = clips.map(clip => ({
        clip, events: clip.events.filter(e => (!kind.value || e.type === kind.value) &&
            normalize([e.text, aliases[e.text] || "", types[e.type]].join(" ")).includes(query))
    })).filter(row => row.events.length || (!query && !kind.value));
    find(".count").textContent = "Найдено роликов — " + matches.length;
    find("section").hidden = !matches.length;
    if (!matches.length) { player.pause(); return; }
    const selected = matches.find(row => row.clip === preferred) || matches[0];
    for (const {clip, events} of matches) {
        const button = add(library, "button", clip.title, selected.clip === clip ? "selected" : "");
        const topic = topics.find(t => t.cluster === clip.cluster);
        add(button, "small", "Тема " + (clip.cluster + 1) + " · " + topic.keywords.slice(0,3).join(", "));
        add(button, "small", "Событий — " + events.length);
        button.onclick = () => filter(clip);
    }
    show(selected.clip, selected.events, query);
}
kind.onchange = search.oninput = () => filter(current);
filter();
