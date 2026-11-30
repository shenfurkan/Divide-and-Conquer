"""Inline style and script of the `dac map` mind map: the default view of the page.

The tree grows from the root package to the declared flow's groups, their steps, and for each
step the function that runs it, its package and the modules it imports. Without a declared
flow the root opens onto its top-level packages. Branches open on click; the canvas zooms and
pans; the side panel explains the clicked node from its docstring and the import scan, and
names where each statement comes from. It reuses the helpers of `map_assets.SCRIPT`.
"""

MINDMAP_STYLE = """
.tabs { display: flex; gap: 4px; }
.tabs a { padding: 5px 10px; border-radius: 8px; color: var(--fg); text-decoration: none; }
.tabs a.on { background: var(--chip); font-weight: 600; }
.mm-wrap { display: grid; grid-template-columns: minmax(0, 1fr) 380px; gap: 12px; }
.mm-stage { position: relative; border: 1px solid var(--line); border-radius: 10px;
  background: var(--card); overflow: hidden; }
.mm-canvas { height: calc(100vh - 150px); min-height: 420px; cursor: grab; touch-action: none; }
.mm-canvas.dragging { cursor: grabbing; }
.mm-tools { position: absolute; top: 8px; left: 8px; z-index: 1; display: flex; gap: 6px; }
.mm-tools button { min-width: 34px; padding: 4px 9px; border: 1px solid var(--line);
  border-radius: 7px; background: var(--bg); color: var(--fg); font: inherit; cursor: pointer; }
.mm .link { fill: none; stroke-width: 1.5; opacity: .45; }
.mm .node { cursor: pointer; }
.mm .node rect { fill: var(--card); stroke-width: 2; }
.mm .node.root rect { fill: var(--chip); }
.mm .node.selected rect { stroke: var(--accent) !important; stroke-width: 3; }
.mm .node:hover rect { fill: var(--chip); }
.mm .t { font: 600 13px system-ui, sans-serif; fill: var(--fg); }
.mm .s { font: 11px system-ui, sans-serif; fill: var(--muted); }
.mm .tog { font: 700 15px system-ui, sans-serif; fill: var(--muted); }
.mm-panel { border: 1px solid var(--line); border-radius: 10px; background: var(--card);
  padding: 12px 14px; height: calc(100vh - 150px); min-height: 420px; overflow: auto; }
.mm-panel h3 { margin: 0 0 6px; }
.mm-panel .doc { white-space: pre-wrap; font: 13px/1.45 system-ui, sans-serif;
  background: var(--chip); padding: 8px 10px; border-radius: 8px; margin: 4px 0 10px; }
.mm-panel ul { padding-left: 18px; margin: 4px 0 10px; }
.mm-panel .src { color: var(--muted); font-size: 12px; border-top: 1px solid var(--line);
  padding-top: 8px; margin-top: 12px; }
.mm-panel .label { font-weight: 600; margin: 10px 0 2px; }
@media (max-width: 900px) { .mm-wrap { grid-template-columns: 1fr; }
  .mm-canvas, .mm-panel { height: 60vh; } }
"""

MINDMAP_SCRIPT = r"""
const MM = {x: 30, y: 30, k: 1, root: null, selected: null, fitted: false};
const NODES = new Map();
const WIDTHS = [190, 230, 250, 270, 290, 300];
const NODE_H = 50, GAP = 12, STEP_X = 60;
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;",
  '"': "&quot;"})[c]);
const clip = (s, n) => s.length > n ? s.slice(0, Math.max(1, n - 1)) + "…" : s;
const pathOf = name => M.has(name) ? M.get(name).path : "";
let canvas = null, panel = null, nextId = 0;

function node(kind, label, sub, info, kids, extra) {
  const n = Object.assign({id: ++nextId, kind, label, sub: sub || "", info, kids: kids || null,
    open: false, children: null}, extra || {});
  NODES.set(n.id, n);
  return n;
}
function kidsOf(n) {
  if (n.children === null && n.kids) n.children = n.kids();
  return n.children || [];
}
function moduleNode(name) {
  const m = M.get(name);
  return node("module", name.split(".").pop(), m.summary, () => moduleInfo(m), null);
}
function packageNode(name, label) {
  const p = P.get(name);
  const kids = p.children.length || p.modules.length
    ? () => [...p.children.map(c => packageNode(c, c.split(".").pop())), ...p.modules.map(moduleNode)]
    : null;
  return node("package", label || short(name), p.summary, () => packageInfo(p), kids);
}
function stepNode(s, i) {
  const m = M.get(s.module);
  return node("step", (i + 1) + ". " + s.name, s.summary, () => stepInfo(s, i), () => [
    node("function", s.target.split(":")[1] + "()", s.summary, () => stepInfo(s, i), null),
    packageNode(s.package, "in " + short(s.package)),
    node("uses", "reads from " + m.imports.length + " modules", "imports of " + short(s.module),
      () => usesInfo(s), m.imports.length ? () => m.imports.map(moduleNode) : null),
  ]);
}
function buildTree() {
  const tops = D.layers.flat().concat(D.unlayered).filter(t => t !== D.root);
  let kids;
  if (D.flow.length) {
    const groups = [], byName = new Map();
    D.flow.forEach((s, i) => {
      if (!byName.has(s.group)) { byName.set(s.group, {name: s.group || "steps", steps: []}); groups.push(byName.get(s.group)); }
      byName.get(s.group).steps.push([s, i]);
    });
    kids = groups.map(g => node("group", g.name, g.steps.map(([s]) => s.name).join(" · "),
      () => groupInfo(g), () => g.steps.map(([s, i]) => stepNode(s, i)), {open: true}));
    const used = new Set(D.flow.map(s => P.get(s.package).top));
    const infra = tops.filter(t => !used.has(t));
    if (infra.length) kids.push(node("group", "Shared infrastructure", infra.map(short).join(" · "),
      () => infraInfo(infra), () => infra.map(t => packageNode(t))));
  } else {
    kids = tops.map(t => packageNode(t));
  }
  return node("root", D.root, D.flow.length ? "what the program does, step by step" : "top-level packages",
    rootInfo, () => kids, {open: true});
}

function layout(root) {
  const nodes = [], links = [];
  let row = 0;
  (function walk(n, depth, x) {
    n.x = x; n.w = WIDTHS[Math.min(depth, WIDTHS.length - 1)];
    const kids = n.open ? kidsOf(n) : [];
    if (!kids.length) { n.y = row * (NODE_H + GAP); row++; }
    else {
      for (const c of kids) { walk(c, depth + 1, x + n.w + STEP_X); links.push([n, c]); }
      n.y = (kids[0].y + kids[kids.length - 1].y) / 2;
    }
    nodes.push(n);
  })(root, 0, 0);
  return {nodes, links};
}
// Branches are told apart by position and labels, not by hue: one neutral stroke, and the
// accent only for the node the reader selected.
const colour = n => n.kind === "root" ? "var(--fg)" : "var(--muted)";
const transform = () => "translate(" + MM.x + "," + MM.y + ") scale(" + MM.k + ")";

function draw() {
  const {nodes, links} = layout(MM.root);
  let s = '<svg class="mm" width="100%" height="100%"><g id="mm-g" transform="' + transform() + '">';
  for (const [a, b] of links) {
    const x1 = a.x + a.w, y1 = a.y + NODE_H / 2, x2 = b.x, y2 = b.y + NODE_H / 2, mx = (x1 + x2) / 2;
    s += '<path class="link" stroke="' + colour(b) + '" d="M' + x1 + "," + y1 + " C" + mx + "," + y1 +
      " " + mx + "," + y2 + " " + x2 + "," + y2 + '"/>';
  }
  for (const n of nodes) {
    const chars = Math.floor((n.w - 30) / 7);
    s += '<g class="node ' + n.kind + (MM.selected === n.id ? " selected" : "") + '" data-id="' + n.id +
      '" transform="translate(' + n.x + "," + n.y + ')"><rect width="' + n.w + '" height="' + NODE_H +
      '" rx="9" style="stroke:' + colour(n) + '"/><text class="t" x="10" y="20">' + esc(clip(n.label, chars)) +
      '</text><text class="s" x="10" y="38">' + esc(clip(n.sub, chars + 6)) + "</text>" +
      (n.kids ? '<text class="tog" x="' + (n.w - 16) + '" y="20">' + (n.open ? "\u2212" : "+") + "</text>" : "") +
      "<title>" + esc(n.label + "\n" + n.sub) + "</title></g>";
  }
  canvas.innerHTML = s + "</g></svg>";
}
function setTransform() { const g = document.getElementById("mm-g"); if (g) g.setAttribute("transform", transform()); }
function zoom(factor, cx, cy) {
  const r = canvas.getBoundingClientRect();
  cx = cx === undefined ? r.width / 2 : cx; cy = cy === undefined ? r.height / 2 : cy;
  const k = Math.min(3, Math.max(0.15, MM.k * factor));
  MM.x = cx - (cx - MM.x) * (k / MM.k); MM.y = cy - (cy - MM.y) * (k / MM.k); MM.k = k;
  setTransform();
}
function fit() {
  const {nodes} = layout(MM.root), r = canvas.getBoundingClientRect();
  const w = Math.max(...nodes.map(n => n.x + n.w)), h = Math.max(...nodes.map(n => n.y + NODE_H));
  MM.k = Math.max(0.15, Math.min(1.1, (r.width - 40) / w, (r.height - 60) / h));
  MM.x = 20; MM.y = Math.max(50, (r.height - h * MM.k) / 2);
  setTransform();
}
function collapse() {
  for (const n of NODES.values()) n.open = n.kind === "root";
  draw(); fit();
}

function listOf(names) {
  const list = el("ul", {});
  for (const n of names) {
    const target = P.has(n) ? n : (M.has(n) ? M.get(n).package : n);
    list.append(el("li", {}, el("a", {href: href(target, M.has(n) ? n : null), text: short(n)}),
      el("span", {class: "sum", text: "  " + (M.has(n) ? M.get(n).summary : P.has(n) ? P.get(n).summary : "")})));
  }
  return list;
}
const label = text => el("p", {class: "label", text});
const docBlock = text => el("div", {class: "doc", text: text || "(no docstring)"});
const source = text => el("p", {class: "src", text: "Where this comes from: " + text});
function stepInfo(s, i) {
  const m = M.get(s.module), name = s.target.split(":")[1];
  return [el("h3", {text: "Step " + (i + 1) + " of " + D.flow.length + ": " + s.name}),
    el("p", {}, "Runs ", el("code", {text: name + s.signature}), " in ", el("code", {text: m.path + ":" + s.line})),
    label("What it does and how it computes (the function's docstring)"), docBlock(s.doc),
    label("Where its data and code come from: " + short(s.module) + " imports " + m.imports.length + " project modules"),
    listOf(m.imports),
    el("p", {}, el("a", {href: href(s.package, s.module), text: "Open the package page"})),
    source("step order and target from the map configuration ([tool.dac.map] flow); text from the " +
      "docstring of " + name + " at " + m.path + ":" + s.line + "; imports from dac's static scan of " + m.path + ".")];
}
function moduleInfo(m) {
  return [el("h3", {text: m.name}), el("p", {class: "meta", text: m.path + " · " + fmt(m.lines) + " lines"}),
    label("What it does (module docstring)"), docBlock(m.doc),
    label("Public functions and classes (" + m.symbols.length + ")"),
    el("ul", {}, ...m.symbols.map(s => el("li", {}, el("code", {text: s.name}), el("span", {class: "sum", text: "  " + s.summary})))),
    label("Imports (" + m.imports.length + " project modules)"), listOf(m.imports),
    el("p", {}, el("a", {href: href(m.package, m.name), text: "Open the package page"})),
    source("docstrings of " + m.path + "; imports from dac's static scan of that file.")];
}
function packageInfo(p) {
  const own = M.get(p.name);
  return [el("h3", {text: p.name}), el("p", {class: "meta", text: fmt(p.lines) + " lines in this subtree · " +
      p.modules.length + " modules · " + p.children.length + " subpackages"}),
    label("What it is for (package docstring)"), docBlock(own ? own.doc : ""),
    label("Uses (" + p.depends_on.length + ")"), listOf(p.depends_on),
    label("Used by (" + p.used_by.length + ")"), listOf(p.used_by),
    el("p", {}, el("a", {href: href(p.name), text: "Open the package page"})),
    source("docstring of " + (own ? own.path : p.name) + "; uses and used-by from imports that cross this " +
      "package's boundary in dac's static scan.")];
}
function usesInfo(s) {
  return [el("h3", {text: "What step " + s.name + " reads from"}),
    el("p", {text: short(s.module) + " imports these project modules. They are the code and data " +
      "sources the step can reach directly; open one to read what it provides."}),
    listOf(M.get(s.module).imports), source("dac's static import scan of " + M.get(s.module).path + ".")];
}
function groupInfo(g) {
  return [el("h3", {text: g.name}), el("ul", {}, ...g.steps.map(([s, i]) => el("li", {},
    el("b", {text: (i + 1) + ". " + s.name}), el("span", {class: "sum", text: "  " + s.summary})))),
    source("the group label and step order from the map configuration; summaries from docstrings.")];
}
function infraInfo(tops) {
  return [el("h3", {text: "Shared infrastructure"}),
    el("p", {text: "Top-level packages that no declared step runs in. The steps use them through imports."}),
    listOf(tops), source("packages from dac's scan; summaries from their docstrings.")];
}
function rootInfo() {
  return [el("h3", {text: D.root}), el("p", {class: "meta", text: D.modules.length + " modules · " +
      D.packages.length + " packages · " + fmt(D.modules.reduce((t, m) => t + m.lines, 0)) + " lines"}),
    docBlock(M.has(D.root) ? M.get(D.root).doc : ""),
    el("p", {text: "Click a node to open its branch and read it here. Scroll or use + and \u2212 to zoom, " +
      "drag to move, Fit to see everything."}),
    source("every text on this map is a docstring from the code, every link an import found by " +
      "dac's static scan; only the step list and its groups are written in the map configuration.")];
}
function showInfo(n) { panel.replaceChildren(...n.info()); }

function mindmap() {
  if (!MM.root) MM.root = buildTree();
  const button = (text, action, title) => {
    const b = el("button", {type: "button", text, title}); b.addEventListener("click", action); return b;
  };
  canvas = el("div", {class: "mm-canvas"});
  panel = el("aside", {class: "mm-panel"});
  view.replaceChildren(el("div", {class: "mm-wrap"}, el("div", {class: "mm-stage"},
    el("div", {class: "mm-tools"}, button("+", () => zoom(1.25), "zoom in"), button("\u2212", () => zoom(0.8), "zoom out"),
      button("Fit", fit, "fit to screen"), button("Collapse", collapse, "close every branch")), canvas), panel));
  canvas.addEventListener("click", e => {
    if (MM.moved) return;
    const g = e.target.closest("g.node");
    const n = g && NODES.get(Number(g.dataset.id));
    if (!n) return;
    if (n.kids) n.open = !n.open;
    MM.selected = n.id;
    draw(); showInfo(n);
  });
  canvas.addEventListener("wheel", e => {
    e.preventDefault();
    const r = canvas.getBoundingClientRect();
    zoom(e.deltaY < 0 ? 1.15 : 1 / 1.15, e.clientX - r.left, e.clientY - r.top);
  }, {passive: false});
  canvas.addEventListener("pointerdown", e => {
    MM.drag = {x: e.clientX, y: e.clientY, ox: MM.x, oy: MM.y}; MM.moved = false;
  });
  draw();
  if (!MM.fitted) { fit(); MM.fitted = true; }
  showInfo(NODES.get(MM.selected) || MM.root);
  window.scrollTo(0, 0);
}
window.addEventListener("pointermove", e => {
  if (!MM.drag || !canvas) return;
  const dx = e.clientX - MM.drag.x, dy = e.clientY - MM.drag.y;
  if (Math.abs(dx) + Math.abs(dy) > 4) { MM.moved = true; canvas.classList.add("dragging"); }
  MM.x = MM.drag.ox + dx; MM.y = MM.drag.oy + dy; setTransform();
});
window.addEventListener("pointerup", () => {
  MM.drag = null;
  if (canvas) canvas.classList.remove("dragging");
  setTimeout(() => { MM.moved = false; }, 0);
});
"""
