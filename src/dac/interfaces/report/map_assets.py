"""Inline style and script of the `dac map` page.

Kept apart from the renderer so the page's behaviour can be read in one place. The script
reads the embedded JSON model and draws the views: the layer overview (declared flow and the
layer map), one page per package, and search; the mind map lives in `map_mindmap`. It uses the
DOM only, no library; the page calls `route()` once both scripts are defined.
"""

STYLE = """
:root { --bg: #fbfbfa; --fg: #1d1d1f; --muted: #6b6b70; --line: #d9d9de; --card: #ffffff;
  --accent: #3a5ccc; --out: #1f8a4c; --out-bg: #e3f4ea; --in: #2f6fd6; --in-bg: #e3ecfb;
  --both-bg: #efe6fb; --warn: #b3261e; --warn-bg: #fbe9e7; --chip: #eef0f6; }
@media (prefers-color-scheme: dark) {
  :root { --bg: #16171a; --fg: #e8e8ea; --muted: #9a9aa3; --line: #34363c; --card: #1f2024;
    --accent: #8aa4ff; --out: #6fd39b; --out-bg: #1d3327; --in: #8db4ff; --in-bg: #1d2840;
    --both-bg: #2d2540; --warn: #ff8a80; --warn-bg: #3b2220; --chip: #262833; } }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--fg);
  font: 15px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; }
header { position: sticky; top: 0; z-index: 2; display: flex; gap: 16px; align-items: center;
  padding: 10px 16px; background: var(--bg); border-bottom: 1px solid var(--line); }
header .home { font-weight: 700; color: var(--fg); text-decoration: none; white-space: nowrap; }
#search { flex: 1; max-width: 560px; padding: 7px 10px; border: 1px solid var(--line);
  border-radius: 8px; background: var(--card); color: var(--fg); font: inherit; }
#results { position: absolute; top: 52px; left: 16px; right: 16px; max-width: 900px;
  max-height: 70vh; overflow: auto; background: var(--card); border: 1px solid var(--line);
  border-radius: 8px; box-shadow: 0 8px 24px rgba(0,0,0,.18); }
#results:empty { display: none; }
.hit { display: grid; grid-template-columns: 70px minmax(0, 2fr) minmax(0, 3fr); gap: 10px;
  padding: 6px 10px; color: var(--fg); text-decoration: none;
  border-bottom: 1px solid var(--line); }
.hit:hover { background: var(--chip); }
.kind { color: var(--muted); font-size: 12px; text-transform: uppercase; }
main { padding: 16px; max-width: 1400px; margin: 0 auto; }
h2 { margin: 18px 0 6px; font-size: 18px; } h3 { margin: 18px 0 6px; font-size: 15px; }
a { color: var(--accent); }
code { font-family: ui-monospace, "Cascadia Mono", Consolas, monospace; font-size: 13px; }
.meta, .hint, .num, .path { color: var(--muted); font-size: 13px; }
.sum { color: var(--fg); opacity: .85; font-size: 13px; }
.group { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin: 4px 0; }
.glabel { width: 120px; color: var(--muted); font-size: 12px; text-transform: uppercase; }
.step { display: inline-flex; flex-direction: column; padding: 5px 9px; border-radius: 8px;
  background: var(--chip); color: var(--fg); text-decoration: none; border: 1px solid var(--line); }
.step:hover { border-color: var(--accent); }
.step small { color: var(--muted); }
.band { display: grid; grid-template-columns: 120px 1fr; gap: 10px; padding: 10px 0;
  border-top: 1px dashed var(--line); }
.blabel { color: var(--muted); font-size: 12px; text-transform: uppercase; padding-top: 6px; }
.boxes { display: flex; flex-wrap: wrap; gap: 10px; }
.box, .card { display: flex; flex-direction: column; gap: 3px; min-height: 84px; padding: 9px 11px;
  border: 1px solid var(--line); border-radius: 10px; background: var(--card); color: var(--fg);
  text-decoration: none; flex-grow: 0; flex-shrink: 1; transition: opacity .12s; }
.box .sum, .card .sum { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical;
  overflow: hidden; }
.box.focus { border-color: var(--accent); box-shadow: 0 0 0 2px var(--accent); }
.box.dep-out { background: var(--out-bg); border-color: var(--out); }
.box.dep-in { background: var(--in-bg); border-color: var(--in); }
.box.dep-both { background: var(--both-bg); border-color: var(--accent); }
.box.dim { opacity: .35; }
.box.cycle { border-style: dashed; border-color: var(--warn); }
.cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 10px; }
.crumbs { color: var(--muted); font-size: 13px; }
details.module { border: 1px solid var(--line); border-radius: 8px; background: var(--card);
  margin: 6px 0; padding: 6px 10px; }
details.module > summary { cursor: pointer; }
.symbols { margin: 6px 0 4px; padding-left: 18px; }
.violation { color: var(--warn); background: var(--warn-bg); padding: 4px 8px; border-radius: 6px;
  font-size: 13px; }
.deps { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 16px; }
.deps ul { margin: 0; padding-left: 18px; }
@media (max-width: 640px) { .band { grid-template-columns: 1fr; } .glabel { width: auto; }
  .hit { grid-template-columns: 1fr; } header { flex-wrap: wrap; } }
"""

SCRIPT = r"""
"use strict";
const D = JSON.parse(document.getElementById("map-data").textContent);
const P = new Map(D.packages.map(p => [p.name, p]));
const M = new Map(D.modules.map(m => [m.name, m]));
const view = document.getElementById("view");
const fmt = n => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
const short = n => n === D.root ? D.root
  : (n.startsWith(D.root + ".") ? n.slice(D.root.length + 1) : n);
function el(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") e.className = v;
    else if (k === "text") e.textContent = v;
    else e.setAttribute(k, v);
  }
  for (const k of kids) if (k !== null && k !== undefined) e.append(k);
  return e;
}
const href = (pkg, mod) => "#p=" + encodeURIComponent(pkg)
  + (mod ? "&m=" + encodeURIComponent(mod) : "");
const link = (name, label) => el("a", {href: href(name), text: label || short(name)});
const out = new Map(), inn = new Map();
for (const [a, b] of D.top_edges) {
  if (!out.has(a)) out.set(a, new Set()); out.get(a).add(b);
  if (!inn.has(b)) inn.set(b, new Set()); inn.get(b).add(a);
}
const cyclic = new Set(D.top_cycles.flat());
const flatLines = D.modules.filter(m => m.package === D.root).reduce((s, m) => s + m.lines, 0);
const hasFlat = D.modules.some(m => m.package === D.root && m.name !== D.root);
const topLines = t => t === D.root ? flatLines : P.get(t).lines;

function focusTop(t) {
  for (const b of document.querySelectorAll(".box")) {
    const n = b.dataset.top;
    b.classList.remove("dep-out", "dep-in", "dep-both", "dim", "focus");
    if (!t) continue;
    const o = (out.get(t) || new Set()).has(n), i = (inn.get(t) || new Set()).has(n);
    b.classList.add(n === t ? "focus" : o && i ? "dep-both" : o ? "dep-out" : i ? "dep-in" : "dim");
  }
}

function flowSection() {
  const sec = el("section", {}, el("h2", {text: "What it does: the declared flow"}));
  let group = null, row = null;
  D.flow.forEach((s, i) => {
    if (row === null || s.group !== group) {
      group = s.group;
      row = el("div", {class: "group"}, el("span", {class: "glabel", text: group}));
      sec.append(row);
    }
    const chip = el("a", {class: "step", href: href(s.package, s.module), title: s.target},
      el("b", {text: (i + 1) + ". " + s.name}), el("small", {text: short(s.package)}));
    const top = P.get(s.package).top;
    chip.addEventListener("mouseenter", () => focusTop(top));
    chip.addEventListener("mouseleave", () => focusTop(null));
    row.append(chip);
  });
  return sec;
}

function layerSection() {
  const sec = el("section", {}, el("h2", {text: "Where code lives: layers, highest on top"}),
    el("p", {class: "hint", text: "Point at a package: green = it imports, blue = imports it, " +
      "violet = both. Box width follows lines of code; a dashed red border marks a " +
      "package cycle."}));
  const shown = t => t !== D.root || hasFlat;
  const all = D.layers.flat().concat(D.unlayered).filter(shown);
  const max = Math.max(1, ...all.map(topLines));
  const bands = D.layers.map((tops, i) => ({label: "layer " + i, tops})).reverse();
  if (D.unlayered.filter(shown).length) bands.push({label: "not in a layer", tops: D.unlayered});
  for (const band of bands) {
    const boxes = el("div", {class: "boxes"});
    for (const t of band.tops.filter(shown)) {
      const p = P.get(t), lines = topLines(t);
      const width = Math.round(130 + 290 * Math.sqrt(lines / max));
      const box = el("a", {class: "box" + (cyclic.has(t) ? " cycle" : ""), href: href(t),
        "data-top": t, style: "flex-basis:" + width + "px"},
        el("strong", {text: t === D.root ? D.root + " (flat modules)" : short(t)}),
        el("span", {class: "num", text: fmt(lines) + " lines" +
          (p.violations ? " · " + p.violations + " violations" : "")}),
        el("span", {class: "sum", text: p.summary}));
      for (const [on, off] of [["mouseenter", "mouseleave"], ["focus", "blur"]]) {
        box.addEventListener(on, () => focusTop(t));
        box.addEventListener(off, () => focusTop(null));
      }
      boxes.append(box);
    }
    sec.append(el("div", {class: "band"}, el("div", {class: "blabel", text: band.label}), boxes));
  }
  return sec;
}

function overview() {
  const total = D.modules.reduce((s, m) => s + m.lines, 0);
  view.replaceChildren(el("p", {class: "meta", text: D.modules.length + " modules · " +
    D.packages.length + " packages · " + fmt(total) + " lines"}));
  if (D.flow.length) view.append(flowSection());
  view.append(layerSection());
  window.scrollTo(0, 0);
}

function depList(title, names) {
  const list = el("ul", {});
  for (const n of names) list.append(el("li", {}, link(n)));
  return el("div", {}, el("h3", {text: title + " (" + names.length + ")"}), list);
}

function packagePage(name, focus) {
  const p = P.get(name);
  if (!p) { view.replaceChildren(el("p", {text: "Unknown package " + name})); return; }
  const crumbs = el("nav", {class: "crumbs"}, link(D.root, D.root));
  const parts = name.split(".");
  let acc = parts[0];
  for (const part of parts.slice(1)) {
    acc += "." + part;
    if (P.has(acc)) crumbs.append(" / ", acc === name ? el("span", {text: part}) : link(acc, part));
  }
  view.replaceChildren(crumbs, el("h2", {text: name}), el("p", {class: "sum", text: p.summary}),
    el("p", {class: "meta", text: fmt(p.lines) + " lines in this subtree · " + p.modules.length +
      " modules here · " + p.children.length + " subpackages" +
      (p.violations ? " · " + p.violations + " violations" : "")}));
  if (p.children.length) {
    const cards = el("div", {class: "cards"});
    for (const c of p.children) {
      const cp = P.get(c);
      cards.append(el("a", {class: "card", href: href(c)}, el("strong", {text: c.split(".").pop()}),
        el("span", {class: "num", text: fmt(cp.lines) + " lines"}),
        el("span", {class: "sum", text: cp.summary})));
    }
    view.append(el("h3", {text: "Subpackages"}), cards);
  }
  if (p.modules.length) view.append(el("h3", {text: "Modules"}));
  for (const mn of p.modules) {
    const m = M.get(mn);
    const d = el("details", {class: "module", id: "m-" + mn},
      el("summary", {}, el("code", {text: mn.split(".").pop()}),
        el("span", {class: "num", text: "  " + fmt(m.lines) + " lines  "}),
        el("span", {class: "sum", text: m.summary})),
      el("p", {class: "path", text: m.path}));
    for (const v of m.violations) d.append(el("p", {class: "violation", text: v}));
    if (m.symbols.length) {
      const list = el("ul", {class: "symbols"});
      for (const s of m.symbols) list.append(el("li", {},
        el("code", {text: (s.kind === "class" ? "class " : "") + s.name}),
        el("span", {class: "num", text: "  line " + s.line + "  "}),
        el("span", {class: "sum", text: s.summary})));
      d.append(list);
    } else d.append(el("p", {class: "hint", text: "no public top-level functions or classes"}));
    if (mn === focus) d.open = true;
    view.append(d);
  }
  view.append(el("div", {class: "deps"}, depList("Depends on", p.depends_on),
    depList("Used by", p.used_by)));
  const target = focus && document.getElementById("m-" + focus);
  if (target) target.scrollIntoView({block: "center"}); else window.scrollTo(0, 0);
}

function route() {
  const h = new URLSearchParams(location.hash.slice(1));
  const tab = h.get("p") || location.hash === "#layers" ? "layers" : "mindmap";
  for (const a of document.querySelectorAll(".tabs a")) a.classList.toggle("on", a.dataset.tab === tab);
  if (h.get("p")) packagePage(h.get("p"), h.get("m"));
  else if (location.hash === "#layers") overview();
  else mindmap();
}

const index = [];
for (const p of D.packages) {
  index.push({kind: "package", label: p.name, pkg: p.name, mod: null, sum: p.summary});
}
for (const m of D.modules) {
  index.push({kind: "module", label: m.name, pkg: m.package, mod: m.name, sum: m.summary});
  for (const s of m.symbols) {
    index.push({kind: s.kind, label: m.name + ":" + s.name, pkg: m.package, mod: m.name,
      sum: s.summary});
  }
}
for (const it of index) it.text = (it.label + " " + it.sum).toLowerCase();
const input = document.getElementById("search"), results = document.getElementById("results");
const rank = {package: 0, module: 1, class: 2, function: 3};
input.addEventListener("input", () => {
  const words = input.value.toLowerCase().split(/\s+/).filter(Boolean);
  results.replaceChildren();
  if (!words.length) return;
  const hits = index.filter(it => words.every(w => it.text.includes(w)));
  const named = it => words.some(w => it.label.toLowerCase().includes(w)) ? 0 : 1;
  hits.sort((a, b) => named(a) - named(b) || rank[a.kind] - rank[b.kind]
    || (a.label < b.label ? -1 : 1));
  for (const it of hits.slice(0, 60)) {
    results.append(el("a", {class: "hit", href: href(it.pkg, it.mod)},
      el("span", {class: "kind", text: it.kind}), el("code", {text: short(it.label)}),
      el("span", {class: "sum", text: it.sum})));
  }
  if (!hits.length) results.append(el("p", {class: "hint", text: "  no match"}));
});
const closeSearch = () => { results.replaceChildren(); input.value = ""; };
results.addEventListener("click", closeSearch);
input.addEventListener("keydown", e => { if (e.key === "Escape") closeSearch(); });
window.addEventListener("hashchange", route);
"""
