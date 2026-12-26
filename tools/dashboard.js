// Your Goldfang dashboard (goldfang.gg/me.html; tools/build_site.py writes it out as me.js with the share server's
// address in place of __GOLDFANG_API__). 2026-12-02: logged in from the companion, tables of what you share beside
// everyone's. 2026-12-03 (the owner: "Dashboard is very weak, I think we can do a lot more improvements with the stats
// they would give us? even just more visuals to represent the data"; "All three"): charts for all of it, your history
// over time, and a map of where you've walked. Every chart has its hover and a table of the same numbers; names and
// anything a player wrote go in as text only (textContent), never as HTML.
(function () {
  "use strict";
  var API = __GOLDFANG_API__;
  var q = new URLSearchParams(location.search);
  if (/^(localhost|127\.0\.0\.1)$/.test(location.hostname) && /^http:\/\/(localhost|127\.0\.0\.1):\d+$/.test(q.get("api") || "")) {
    API = q.get("api");   // (the local preview, pointed at a local test server)
  }
  var KEY = "goldfang_session";
  var NS = "http://www.w3.org/2000/svg";
  var $ = function (id) { return document.getElementById(id); };
  var names = {quests: null, items: {}, npcs: {}, maps: null};
  var data = null, mapState = {map: null, edges: null};

  // ------------------------------------------------------------------ small helpers
  function store(v) { try { if (v) localStorage.setItem(KEY, v); else localStorage.removeItem(KEY); } catch (e) {} }
  function session() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
  function el(tag, text, cls) { var e = document.createElement(tag); if (text != null) e.textContent = text; if (cls) e.className = cls; return e; }
  function svg(tag, attrs, parent) {
    var e = document.createElementNS(NS, tag);
    for (var k in attrs) if (attrs[k] != null) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  function text(parent, x, y, s, cls, anchor) {
    var t = svg("text", {x: x, y: y, "class": cls || "viz-label", "text-anchor": anchor || "start"}, parent);
    t.textContent = s;
    return t;
  }
  function money(c) {
    c = Math.max(0, Math.floor(c || 0));
    var g = Math.floor(c / 10000), s = Math.floor(c / 100) % 100;
    if (g) return g.toLocaleString("en") + "g" + (s && g < 100 ? " " + s + "s" : "");
    return s ? s + "s" : (c % 100) + "c";
  }
  function gold(c) {   // (axes: whole gold from 10g up, gold and silver under it, 0 at the baseline)
    c = Math.round(c || 0);
    return !c ? "0" : c >= 100000 ? Math.round(c / 10000).toLocaleString("en") + "g" : money(c);
  }
  function num(n) { return (Math.round(n || 0)).toLocaleString("en"); }
  function compact(n) {
    n = Math.round(n || 0);
    if (Math.abs(n) >= 1e6) return (n / 1e6).toFixed(n >= 1e7 ? 0 : 1).replace(/\.0$/, "") + "M";
    if (Math.abs(n) >= 1e4) return Math.round(n / 1e3) + "K";
    return n.toLocaleString("en");
  }
  function band(b) { return b + "-" + (b + 4); }
  function cap(s) { s = String(s || ""); return s.charAt(0) + s.slice(1).toLowerCase(); }
  function dayLabel(d) { return new Date(d * 86400000).toLocaleDateString(undefined, {month: "short", day: "numeric"}); }
  function niceMax(v) {
    if (!(v > 0)) return 1;
    var p = Math.pow(10, Math.floor(Math.log10(v))), m = v / p;
    return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 5 ? 5 : 10) * p;   // (no 2.5: its half, 1.25, isn't a clean tick)
  }
  // the room a chart has: its card's content box (padding left out, or it's drawn wide and shrunk). A card in a grid
  // takes its column's width, worked out from the grid (the next card isn't there yet when the first is drawn)
  var GRID_MIN = 340, GRID_GAP = 16;
  function widthOf(node) {
    var cs = getComputedStyle(node), pad = parseFloat(cs.paddingLeft || 0) + parseFloat(cs.paddingRight || 0);
    var w = node.clientWidth || 640, g = node.parentNode;
    if (g && g.classList && g.classList.contains("viz-grid")) {
      var gw = g.clientWidth, cols = Math.max(1, Math.floor((gw + GRID_GAP) / (GRID_MIN + GRID_GAP)));
      w = (gw - GRID_GAP * (cols - 1)) / cols;
    }
    return Math.max(260, Math.min(1080, Math.floor(w - pad)));
  }
  function questName(id) { return (names.quests && names.quests[id]) || ("Quest " + id); }
  function chunked(kind, id) { var c = names[kind][Math.floor(id / 4000)]; return c && c[id]; }
  function itemName(id) { return chunked("items", id) || ("Item " + id); }
  function npcName(id) { return chunked("npcs", id) || ("Mob " + id); }

  // ------------------------------------------------------------------ the page's frame
  function show(which) { ["dash-login", "dash-main", "dash-wait", "dash-swap"].forEach(function (id) { $(id).hidden = id !== which; }); }
  function section(title, lead) {
    var s = el("section", null, "dash-sec"); s.appendChild(el("h2", title)); if (lead) s.appendChild(el("p", lead, "muted"));
    $("dash-body").appendChild(s); return s;
  }
  function card(parent, title, sub) {
    var c = el("div", null, "viz-card");
    if (title) c.appendChild(el("h3", title));
    if (sub) c.appendChild(el("p", sub, "muted viz-sub"));
    parent.appendChild(c);
    return c;
  }
  function grid(parent) { var g = el("div", null, "viz-grid"); parent.appendChild(g); return g; }
  function table(head, rows) {
    var t = el("table", null, "lb dash"), tr = el("tr");
    head.forEach(function (h, i) { tr.appendChild(el("th", h, i ? "n" : "")); });
    var th = el("thead"); th.appendChild(tr); t.appendChild(th);
    var tb = el("tbody");
    rows.forEach(function (r) { var tr2 = el("tr"); r.forEach(function (c, i) { tr2.appendChild(el("td", c, i ? "n" : "")); }); tb.appendChild(tr2); });
    t.appendChild(tb);
    var wrap = el("div", null, "dash-scroll");   // (a wide table scrolls on its own on a phone, the page doesn't)
    wrap.appendChild(t);
    return wrap;
  }
  // every chart's numbers as a table, folded away under it
  function asTable(parent, head, rows) {
    if (!rows.length) return;
    var d = el("details", null, "viz-table"), s = el("summary", "Show as a table");
    d.appendChild(s); d.appendChild(table(head, rows)); parent.appendChild(d);
  }
  function legend(parent, items) {   // [[label, swatch class, "dot"|"bar"|"line"]]
    var l = el("div", null, "viz-legend");
    items.forEach(function (it) {
      var i = el("span", null, "viz-legend-item");
      i.appendChild(el("span", null, "viz-swatch " + (it[2] || "bar") + " " + it[1]));
      i.appendChild(document.createTextNode(it[0]));
      l.appendChild(i);
    });
    parent.appendChild(l);
  }
  function empty(parent, s) { parent.appendChild(el("p", s, "muted")); }

  // ------------------------------------------------------------------ hover: one tooltip a chart, values first
  function tipLayer(wrap) {
    var t = el("div", null, "viz-tip"); t.hidden = true; wrap.appendChild(t);
    return t;
  }
  function place(wrap, tip, x, y) {
    var w = wrap.clientWidth, tw = tip.offsetWidth || 160;
    tip.style.left = Math.max(0, Math.min(w - tw, x + 12)) + "px";
    tip.style.top = Math.max(0, y - 10 - (tip.offsetHeight || 40)) + "px";
  }
  function fillTip(tip, title, rows) {   // rows: [[value, label, swatch class]]
    tip.replaceChildren();
    if (title) tip.appendChild(el("div", title, "viz-tip-title"));
    rows.forEach(function (r) {
      var row = el("div", null, "viz-tip-row");
      if (r[2]) row.appendChild(el("span", null, "viz-swatch line " + r[2]));
      row.appendChild(el("strong", r[0]));
      if (r[1]) row.appendChild(el("span", " " + r[1], "muted"));
      tip.appendChild(row);
    });
    tip.hidden = false;
  }
  // a mark (or its bigger hit area) that shows its numbers on hover and on keyboard focus
  function hover(wrap, tip, hit, mark, title, rows) {
    hit.setAttribute("tabindex", "0");
    hit.setAttribute("aria-label", title + ": " + rows.map(function (r) { return r[0] + (r[1] ? " " + r[1] : ""); }).join(", "));
    function on(ev) {
      fillTip(tip, title, rows);
      var r = wrap.getBoundingClientRect(), b = hit.getBoundingClientRect();
      var x = ev && ev.clientX != null ? ev.clientX - r.left : b.left - r.left + b.width / 2;
      var y = ev && ev.clientY != null ? ev.clientY - r.top : b.top - r.top;
      place(wrap, tip, x, y);
      if (mark) mark.classList.add("hot");
    }
    function off() { tip.hidden = true; if (mark) mark.classList.remove("hot"); }
    hit.addEventListener("pointermove", on);
    hit.addEventListener("pointerleave", off);
    hit.addEventListener("focus", function () { on(null); });
    hit.addEventListener("blur", off);
  }
  function frame(parent, w, h, label) {
    var wrap = el("div", null, "viz-wrap");
    var s = svg("svg", {width: w, height: h, viewBox: "0 0 " + w + " " + h, role: "img", "aria-label": label, "class": "viz"});
    wrap.appendChild(s); parent.appendChild(wrap);
    return {wrap: wrap, svg: s, tip: tipLayer(wrap)};
  }
  // a bar or column: 4px rounded at its data end, square at the baseline
  function barPath(x, y, w, h, horizontal) {
    var r = Math.min(4, horizontal ? h / 2 : w / 2, horizontal ? w : h);
    if (r <= 0 || w <= 0 || h <= 0) return "M" + x + "," + y + "h" + Math.max(w, 0) + "v" + Math.max(h, 0) + "h" + -Math.max(w, 0) + "Z";
    if (horizontal) return "M" + x + "," + y + "h" + (w - r) + "a" + r + "," + r + " 0 0 1 " + r + "," + r + "v" + (h - 2 * r) +
      "a" + r + "," + r + " 0 0 1 " + -r + "," + r + "h" + -(w - r) + "Z";
    return "M" + x + "," + (y + h) + "v" + -(h - r) + "a" + r + "," + r + " 0 0 1 " + r + "," + -r + "h" + (w - 2 * r) +
      "a" + r + "," + r + " 0 0 1 " + r + "," + r + "v" + (h - r) + "Z";
  }

  // ------------------------------------------------------------------ the charts
  // horizontal bars, one series: [{label, value, shown, tip: [[value, label]]}]
  function hbars(parent, rows, opts) {
    opts = opts || {};
    var w = widthOf(parent), lw = Math.min(200, Math.round(w * 0.36)), row = 30, top = 4;
    var h = top + rows.length * row + 4, max = niceMax(Math.max.apply(null, rows.map(function (r) { return r.value; }).concat([0])));
    var f = frame(parent, w, h, opts.label || "bar chart"), vw = w - lw - 70;
    rows.forEach(function (r, i) {
      var y = top + i * row, bw = Math.max(1, vw * r.value / max), bh = Math.min(18, row - 10);
      text(f.svg, lw - 8, y + row / 2 + 4, r.label.length > 28 ? r.label.slice(0, 27) + "…" : r.label, "viz-label", "end");
      var mark = svg("path", {d: barPath(lw, y + (row - bh) / 2, bw, bh, true), "class": "viz-bar " + (r.cls || opts.cls || "s-you")}, f.svg);
      text(f.svg, lw + bw + 6, y + row / 2 + 4, r.shown, "viz-value");
      var hit = svg("rect", {x: 0, y: y, width: w, height: row, "class": "viz-hit"}, f.svg);
      hover(f.wrap, f.tip, hit, mark, r.label, r.tip || [[r.shown, ""]]);
    });
    return f;
  }

  // you beside everyone on one axis, per row: [{label, you, all, fmt}] (a dumbbell: a line from everyone's to yours)
  function dumbbell(parent, rows, opts) {
    opts = opts || {};
    var w = widthOf(parent), lw = Math.min(200, Math.round(w * 0.36)), row = 30, top = 22;
    var vals = [];
    rows.forEach(function (r) { vals.push(r.you); if (r.all != null) vals.push(r.all); });
    var max = niceMax(Math.max.apply(null, vals.concat([0]))), vw = w - lw - 24, h = top + rows.length * row + 6;
    var f = frame(parent, w, h, opts.label || "you and everyone");
    var X = function (v) { return lw + vw * v / max; };
    [0, 0.5, 1].forEach(function (k) {   // (three hairline ticks: 0, half, the top)
      svg("line", {x1: X(max * k), x2: X(max * k), y1: top - 6, y2: h - 4, "class": "viz-grid-line"}, f.svg);
      text(f.svg, X(max * k), 12, opts.axis ? opts.axis(max * k) : compact(max * k), "viz-tick", k === 0 ? "start" : k === 1 ? "end" : "middle");
    });
    rows.forEach(function (r, i) {
      var y = top + i * row + row / 2;
      text(f.svg, lw - 8, y + 4, r.label.length > 28 ? r.label.slice(0, 27) + "…" : r.label, "viz-label", "end");
      var g = svg("g", {"class": "viz-mark"}, f.svg);
      if (r.all != null) {
        svg("line", {x1: X(r.all), x2: X(r.you), y1: y, y2: y, "class": "viz-link"}, g);
        svg("circle", {cx: X(r.all), cy: y, r: 5, "class": "viz-dot s-all"}, g);
      }
      svg("circle", {cx: X(r.you), cy: y, r: 6, "class": "viz-dot s-you"}, g);
      var hit = svg("rect", {x: 0, y: y - row / 2, width: w, height: row, "class": "viz-hit"}, f.svg);
      hover(f.wrap, f.tip, hit, g, r.label, [[r.fmt(r.you), "you", "s-you"]].concat(r.all != null ? [[r.fmt(r.all), "everyone (middle)", "s-all"]] : []));
    });
    legend(parent, [["You", "s-you", "dot"], ["Everyone, the middle player", "s-all", "dot"]]);
    return f;
  }

  // columns over a category axis: [{label, value, cls, tip}]; opts.axis formats the value ticks
  function columns(parent, rows, opts) {
    opts = opts || {};
    var w = widthOf(parent), h = opts.h || 190, left = 46, bottom = 24, top = 10;
    var max = niceMax(Math.max.apply(null, rows.map(function (r) { return r.value; }).concat([0])));
    var f = frame(parent, w, h, opts.label || "column chart");
    var vw = w - left - 6, vh = h - top - bottom, slot = vw / Math.max(rows.length, 1), cw = Math.min(24, slot - 2);
    [0, 0.5, 1].forEach(function (k) {
      var y = top + vh * (1 - k);
      svg("line", {x1: left, x2: w - 2, y1: y, y2: y, "class": k ? "viz-grid-line" : "viz-axis"}, f.svg);
      text(f.svg, left - 6, y + 4, (opts.axis || compact)(max * k), "viz-tick", "end");
    });
    var every = Math.max(1, Math.ceil(rows.length / Math.floor(vw / 56)));   // (x labels that fit side by side)
    rows.forEach(function (r, i) {
      var x = left + slot * i + (slot - cw) / 2, bh = vh * r.value / max;
      var mark = svg("path", {d: barPath(x, top + vh - bh, cw, bh, false), "class": "viz-bar " + (r.cls || opts.cls || "s-you")}, f.svg);
      if (i % every === 0 || rows.length <= 12) text(f.svg, x + cw / 2, h - 6, r.label, "viz-tick", "middle");
      var hit = svg("rect", {x: left + slot * i, y: top, width: slot, height: vh, "class": "viz-hit"}, f.svg);
      hover(f.wrap, f.tip, hit, mark, r.tipTitle || r.label, r.tip || [[String(r.value), ""]]);
    });
    return f;
  }

  // lines over days, with a crosshair that finds the day: series [{name, cls, pts: [[day, value]]}]
  function lines(parent, series, opts) {
    opts = opts || {};
    var w = widthOf(parent), h = opts.h || 170, left = 50, bottom = 24, top = 10, right = 10;
    var xs = [], max = 0;
    series.forEach(function (s) { s.pts.forEach(function (p) { xs.push(p[0]); max = Math.max(max, p[1]); }); });
    if (!xs.length) return null;
    var x0 = Math.min.apply(null, xs), x1 = Math.max.apply(null, xs); if (x1 === x0) x1 = x0 + 1;
    max = niceMax(max);
    var vw = w - left - right, vh = h - top - bottom;
    var X = function (d) { return left + vw * (d - x0) / (x1 - x0); }, Y = function (v) { return top + vh * (1 - v / max); };
    var f = frame(parent, w, h, opts.label || "line chart");
    [0, 0.5, 1].forEach(function (k) {
      svg("line", {x1: left, x2: w - right, y1: Y(max * k), y2: Y(max * k), "class": k ? "viz-grid-line" : "viz-axis"}, f.svg);
      text(f.svg, left - 6, Y(max * k) + 4, (opts.axis || compact)(max * k), "viz-tick", "end");
    });
    text(f.svg, left, h - 6, dayLabel(x0), "viz-tick", "start");
    text(f.svg, w - right, h - 6, dayLabel(x1), "viz-tick", "end");
    series.forEach(function (s) {
      if (opts.area && series.length === 1 && s.pts.length > 1) {
        svg("path", {d: "M" + X(s.pts[0][0]) + "," + Y(0) + s.pts.map(function (p) { return "L" + X(p[0]) + "," + Y(p[1]); }).join("") +
          "L" + X(s.pts[s.pts.length - 1][0]) + "," + Y(0) + "Z", "class": "viz-area " + s.cls}, f.svg);
      }
      svg("path", {d: s.pts.map(function (p, i) { return (i ? "L" : "M") + X(p[0]) + "," + Y(p[1]); }).join(""), "class": "viz-line " + s.cls}, f.svg);
      var last = s.pts[s.pts.length - 1];
      svg("circle", {cx: X(last[0]), cy: Y(last[1]), r: 4, "class": "viz-dot " + s.cls}, f.svg);
    });
    // the crosshair: the nearest day to the pointer, every series' value at it
    var cross = svg("line", {x1: 0, x2: 0, y1: top, y2: top + vh, "class": "viz-cross"}, f.svg);
    cross.style.display = "none";
    var days = Array.from(new Set(xs)).sort(function (a, b) { return a - b; });
    var hit = svg("rect", {x: left, y: top, width: vw, height: vh, "class": "viz-hit"}, f.svg);
    hit.setAttribute("tabindex", "0");
    hit.setAttribute("aria-label", (opts.label || "chart") + ": use the arrow keys for each day");
    var at = days.length - 1;
    function showDay(i, ev) {
      at = Math.max(0, Math.min(days.length - 1, i));
      var d = days[at];
      cross.setAttribute("x1", X(d)); cross.setAttribute("x2", X(d)); cross.style.display = "";
      fillTip(f.tip, dayLabel(d), series.map(function (s) {
        var p = null; s.pts.forEach(function (q) { if (q[0] <= d) p = q; });
        return [p ? (opts.fmt || num)(p[1]) : "-", s.name, s.cls];
      }));
      var r = f.wrap.getBoundingClientRect();
      place(f.wrap, f.tip, ev && ev.clientX != null ? ev.clientX - r.left : X(d), ev && ev.clientY != null ? ev.clientY - r.top : top + 20);
    }
    hit.addEventListener("pointermove", function (ev) {
      var r = f.svg.getBoundingClientRect(), x = (ev.clientX - r.left) * (w / r.width), best = 0;
      days.forEach(function (d, i) { if (Math.abs(X(d) - x) < Math.abs(X(days[best]) - x)) best = i; });
      showDay(best, ev);
    });
    hit.addEventListener("pointerleave", function () { f.tip.hidden = true; cross.style.display = "none"; });
    hit.addEventListener("focus", function () { showDay(at, null); });
    hit.addEventListener("blur", function () { f.tip.hidden = true; cross.style.display = "none"; });
    hit.addEventListener("keydown", function (e) {
      if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); showDay(at + (e.key === "ArrowLeft" ? -1 : 1), null); }
    });
    if (series.length > 1) legend(parent, series.map(function (s) { return [s.name, s.cls, "line"]; }));
    return f;
  }

  // where you stand among everyone: the 10th to 90th percentiles as a track, the middle half shaded, you a dot
  function strip(parent, p, you, label) {
    var w = widthOf(parent), h = 64, pad = 16;
    var lo = Math.min(p[0], you) * 0.9, hi = Math.max(p[4], you) * 1.05;
    var X = function (v) { return pad + (w - 2 * pad) * (v - lo) / Math.max(hi - lo, 1); };
    var f = frame(parent, w, h, label), y = 30;
    svg("line", {x1: X(p[0]), x2: X(p[4]), y1: y, y2: y, "class": "viz-track"}, f.svg);
    svg("rect", {x: X(p[1]), y: y - 6, width: Math.max(2, X(p[3]) - X(p[1])), height: 12, rx: 4, "class": "viz-iqr"}, f.svg);
    svg("line", {x1: X(p[2]), x2: X(p[2]), y1: y - 9, y2: y + 9, "class": "viz-median"}, f.svg);
    text(f.svg, X(p[0]), y + 26, money(p[0]), "viz-tick", "start");
    text(f.svg, X(p[4]), y + 26, money(p[4]), "viz-tick", "end");
    text(f.svg, X(p[2]), y - 14, "middle " + money(p[2]), "viz-tick", "middle");
    var dot = svg("circle", {cx: X(you), cy: y, r: 7, "class": "viz-dot s-you"}, f.svg);
    var hit = svg("rect", {x: 0, y: 0, width: w, height: h, "class": "viz-hit"}, f.svg);
    hover(f.wrap, f.tip, hit, dot, label, [[money(you), "you, an hour", "s-you"], [money(p[2]), "the middle player", "s-all"],
      [money(p[1]) + " to " + money(p[3]), "the middle half"], [money(p[0]) + " to " + money(p[4]), "most players (10th to 90th)"]]);
    return f;
  }

  // one whole in parts: a thin bar, a 2px gap between parts, a legend with each part's share
  function parts(parent, items, label) {
    var total = items.reduce(function (a, b) { return a + b.value; }, 0);
    if (!total) return;
    var w = widthOf(parent), h = 14, x = 0, live = items.filter(function (i) { return i.value > 0; });
    var f = frame(parent, w, h, label), room = w - 2 * (live.length - 1);
    live.forEach(function (it, i) {
      var pw = Math.max(2, room * it.value / total);
      var mark = svg("rect", {x: x, y: 3, width: pw, height: 8, rx: 4, "class": "viz-bar " + it.cls}, f.svg);
      var hit = svg("rect", {x: x, y: 0, width: pw + 2, height: h, "class": "viz-hit"}, f.svg);
      hover(f.wrap, f.tip, hit, mark, it.name, [[it.shown, Math.round(it.value / total * 100) + "%"]]);
      x += pw + 2;
    });
    legend(parent, items.map(function (it) { return [it.name + ": " + it.shown + " (" + Math.round(it.value / total * 100) + "%)", it.cls, "bar"]; }));
  }

  function tile(parent, label, value, sub) {
    var t = el("div", null, "viz-tile");
    t.appendChild(el("div", label, "viz-tile-label"));
    t.appendChild(el("div", value, "viz-tile-value"));
    if (sub) t.appendChild(el("div", sub, "viz-tile-sub"));
    parent.appendChild(t);
  }

  // ------------------------------------------------------------------ the sections
  function glance(d) {
    var wk = d.week || [], earned = 0, hours = 0;
    wk.forEach(function (r) { earned += r.earned; hours += r.hours; });
    var t = d.totals || {}, s = d.sales || {}, tt = s.total || {};
    var sec = section("At a glance");
    var hero = el("div", null, "viz-hero");
    hero.appendChild(el("div", "Gold earned out in the world, the last 7 days", "viz-tile-label"));
    hero.appendChild(el("div", money(earned), "viz-hero-value"));
    hero.appendChild(el("div", hours ? num(hours) + " hours out in the world · " + money(earned / Math.max(hours, 0.01)) + " an hour" :
      "Nothing this week yet", "viz-tile-sub"));
    sec.appendChild(hero);
    var row = el("div", null, "viz-tiles");
    tile(row, "Hours out in the world", num(t.hours), "since you started sharing");
    tile(row, "Gold out in the world", money(t.gold), t.hours ? money(t.gold / t.hours) + " an hour" : null);
    tile(row, "Quests done", num(t.quests), t.quest_xp ? compact(t.quest_xp) + " XP from them" : null);
    tile(row, "Mobs killed", num(t.kills), null);
    tile(row, "Auction gold", money(tt.gold), "the last " + (s.days || 30) + " days");
    sec.appendChild(row);
  }

  var STAND = ["nine in ten players earn more an hour", "you earn more an hour than one in ten players",
    "you earn more an hour than a quarter of players", "you earn more an hour than half of players",
    "you earn more an hour than three quarters of players", "you earn more an hour than nine in ten players"];
  function stand(d) {
    var w = (d.week || []).filter(function (r) { return (d.compare || {})[r.label]; });
    if (!w.length) return;
    var sec = section("Where you stand", "Your gold an hour out in the world this week (quests and loot, not the auction house), among everyone at your level.");
    w.forEach(function (r) {
      var c = d.compare[r.label], p = c.slice(0, 5), beat = p.filter(function (v) { return r.gph >= v; }).length;
      var cd = card(sec, "A level " + band(r.band) + " character", money(r.gph) + " an hour over " + r.hours + " h: " + STAND[beat] +
        " (" + num(c[5]) + " players at levels " + r.label + ").");
      strip(cd, p, r.gph, "Gold an hour at levels " + r.label);
      legend(cd, [["You", "s-you", "dot"], ["The middle half of players", "s-iqr", "bar"], ["The middle player", "s-median", "line"]]);
      asTable(cd, ["", "Gold an hour"], [["You", money(r.gph)], ["10th percentile", money(p[0])], ["25th", money(p[1])],
        ["Middle", money(p[2])], ["75th", money(p[3])], ["90th", money(p[4])]]);
    });
  }

  function overTime(d) {
    var h = d.history || [], by = ((d.sales || {}).by_day) || [];
    var sec = section("Over time", h.length > 1 ? "Day by day, from what your companion sends." :
      "Your history starts with your companion's next update: these fill in day by day.");
    var g = grid(sec);
    if (h.length > 1) {
      var gph = h.filter(function (r) { return r.week_hours > 0; }).map(function (r) { return [r.day, r.week_earned / r.week_hours]; });
      if (gph.length > 1) {
        var c1 = card(g, "Gold an hour", "Out in the world, over the 7 days before each day.");
        lines(c1, [{name: "gold an hour", cls: "s-you", pts: gph}], {area: true, fmt: money, axis: gold, label: "Gold an hour over time"});
        asTable(c1, ["Day", "Gold an hour"], gph.map(function (p) { return [dayLabel(p[0]), money(p[1])]; }));
      }
      [["Quests done", "quests", "Every quest you've handed in, added up.", num],
       ["Mobs killed", "kills", "Every kill, added up.", num],
       ["Hours out in the world", "hours", "Added up.", function (v) { return (Math.round(v * 10) / 10) + " h"; }]].forEach(function (m) {
        var pts = h.map(function (r) { return [r.day, r[m[1]] || 0]; });
        var c = card(g, m[0], m[2]);
        lines(c, [{name: m[0].toLowerCase(), cls: "s-you", pts: pts}], {area: true, fmt: m[3], label: m[0] + " over time"});
        asTable(c, ["Day", m[0]], pts.map(function (p) { return [dayLabel(p[0]), m[3](p[1])]; }));
      });
    }
    if (by.length) {
      var c5 = card(g, "Auction gold a day", "What sold, the last " + ((d.sales || {}).days || 30) + " days.");
      columns(c5, by.map(function (r) {
        return {label: dayLabel(r.day), value: r.gold, tipTitle: dayLabel(r.day),
                tip: [[money(r.gold), "sold"], [num(r.sold), "sales"], [num(r.expired), "expired"], [num(r.cancelled), "canceled"]]};
      }), {axis: gold, label: "Auction gold a day"});
      asTable(c5, ["Day", "Gold", "Sold", "Expired", "Canceled"], by.map(function (r) {
        return [dayLabel(r.day), money(r.gold), num(r.sold), num(r.expired), num(r.cancelled)]; }));
    }
    if (!h.length && !by.length) empty(sec, "Nothing yet.");
  }

  function zones(d) {
    var rs = d.rates || [];
    var sec = section("Where your time goes", "By zone and what you were doing, beside everyone's middle figure in the same zone at the same levels.");
    if (!rs.length) return empty(sec, "Nothing shared yet: turn on Gold in the companion's sharing.");
    var kinds = d.kinds || [];
    if (kinds.length > 1) {
      var c0 = card(sec, "Out in the open and in dungeons", "Hours.");
      parts(c0, kinds.map(function (k, i) {
        return {name: k.kind === "dungeon" ? "Dungeons" : "Out in the open", value: k.hours, shown: k.hours + " h", cls: i ? "s-2" : "s-you"};
      }), "Hours out in the open and in dungeons");
    }
    var top = rs.slice(0, 10), label = function (r) { return r.zone + (r.kind === "dungeon" ? " (dungeons)" : "") + " " + band(r.band); };
    var g = grid(sec);
    var c1 = card(g, "Hours", "The zones you've spent longest in.");
    hbars(c1, top.map(function (r) { return {label: label(r), value: r.hours, shown: r.hours + " h",
      tip: [[r.hours + " h", ""], [money(r.gph), "an hour"], [num(r.xph), "XP an hour"]]}; }), {label: "Hours by zone"});
    var c2 = card(g, "Gold an hour", "You and everyone.");
    dumbbell(c2, top.map(function (r) { return {label: label(r), you: r.gph, all: r.everyone ? r.everyone.gph : null, fmt: money}; }),
      {axis: gold, label: "Gold an hour by zone, you and everyone"});
    var c3 = card(g, "XP an hour", "You and everyone.");
    dumbbell(c3, top.map(function (r) { return {label: label(r), you: r.xph, all: r.everyone ? r.everyone.xph : null, fmt: num}; }),
      {label: "XP an hour by zone, you and everyone"});
    asTable(sec, ["Zone", "Levels", "Hours", "Gold an hour", "Everyone", "XP an hour", "Everyone"], rs.map(function (r) {
      var e = r.everyone || {};
      return [r.zone + (r.kind === "dungeon" ? " (dungeons)" : ""), band(r.band), String(r.hours), money(r.gph),
              e.gph != null ? money(e.gph) : "-", num(r.xph), e.xph != null ? num(e.xph) : "-"]; }));
  }

  var STEP_NAMES = ["under half the time", "half to three quarters", "a little quicker", "about the same", "a little slower",
    "a third more to twice", "over twice as long"];
  function levelling(d) {
    var qd = d.quests || {}, pc = d.pace || [];
    var sec = section("Leveling", qd.timed ? num(qd.timed) + " quests timed" + (qd.median_ratio ? "; on the same quests you take " +
      (qd.median_ratio <= 1 ? Math.round((1 - qd.median_ratio) * 100) + "% less time than most players." :
       Math.round((qd.median_ratio - 1) * 100) + "% more time than most players.") : ".") : null);
    if (!qd.timed && !(qd.by_band || []).length && !pc.length) return empty(sec, "Nothing shared yet: turn on Leveling in the companion's sharing.");
    var g = grid(sec);
    if ((qd.by_band || []).length) {
      var c1 = card(g, "Quests done", "By the quest's level.");
      var bands = [], have = {};   // (every band from the first to the last, an empty one shown as empty)
      qd.by_band.forEach(function (r) { have[r.band] = r; });
      for (var b = qd.by_band[0].band; b <= qd.by_band[qd.by_band.length - 1].band; b += 5) bands.push(have[b] || {band: b, n: 0, xp: 0, gold: 0});
      columns(c1, bands.map(function (r) {
        return {label: band(r.band), value: r.n, tipTitle: "Levels " + band(r.band), tip: [[num(r.n), "quests"], [compact(r.xp), "XP"], [money(r.gold), "gold"]]};
      }), {label: "Quests done by level"});
      asTable(c1, ["Levels", "Quests", "XP", "Gold"], qd.by_band.map(function (r) { return [band(r.band), num(r.n), num(r.xp), money(r.gold)]; }));
    }
    var st = qd.ratio_steps;
    if (st && st.n.some(function (n) { return n > 0; })) {
      var c2 = card(g, "Your quest times", "How long you took beside everyone on the same quest: quicker on the left.");
      columns(c2, st.n.map(function (n, i) {
        return {label: ["<½", "½-¾", "¾-0.9", "same", "-1.3×", "-2×", ">2×"][i], value: n, cls: i < 3 ? "s-quick" : i === 3 ? "s-same" : "s-slow",
                tipTitle: STEP_NAMES[i], tip: [[num(n), "quests"]]};
      }), {label: "Your quest times beside everyone's", h: 170});
      legend(c2, [["Quicker", "s-quick", "bar"], ["About the same", "s-same", "bar"], ["Slower", "s-slow", "bar"]]);
      asTable(c2, ["Beside everyone", "Quests"], st.n.map(function (n, i) { return [STEP_NAMES[i], num(n)]; }));
    }
    if (pc.length) {
      var c3 = card(g, "Kill pace", "Seconds a kill: the fight, the rest after it and finding the next. Fewer is quicker.");
      dumbbell(c3, pc.map(function (r) {
        return {label: cap(r.cls) + " " + band(r.band), you: r.median, all: r.everyone ? r.everyone.median : null,
                fmt: function (v) { return (Math.round(v * 10) / 10) + " s"; }};
      }), {axis: function (v) { return Math.round(v) + " s"; }, label: "Seconds a kill, you and everyone"});
      asTable(c3, ["Class", "Levels", "Kills", "You", "Everyone"], pc.map(function (r) {
        return [cap(r.cls), band(r.band), num(r.kills), r.median + " s", r.everyone && r.everyone.median != null ? r.everyone.median + " s" : "-"]; }));
    }
    [["Your quickest", qd.quickest], ["Your slowest", qd.slowest]].forEach(function (x) {
      if (!(x[1] || []).length) return;
      var c = card(sec, x[0]);
      c.appendChild(table(["Quest", "You", "Everyone"], x[1].map(function (r) { return [questName(r.quest), r.mins + " min", r.everyone + " min"]; })));
    });
  }

  function loot(d) {
    var k = d.kills || [], dr = d.drops || [], nd = d.nodes || [];
    if (!k.length && !dr.length && !nd.length) return;
    var sec = section("Kills, loot and gathering", "The most first.");
    var g = grid(sec);
    if (k.length) {
      var c1 = card(g, "Mobs you've killed");
      hbars(c1, k.map(function (r) { return {label: npcName(r.npc), value: r.n, shown: num(r.n), tip: [[num(r.n), "killed"]]}; }), {label: "Mobs killed"});
      asTable(c1, ["Mob", "Killed"], k.map(function (r) { return [npcName(r.npc), num(r.n)]; }));
    }
    if (dr.length) {
      var c2 = card(g, "What they dropped");
      hbars(c2, dr.map(function (r) { return {label: itemName(r.item), value: r.n, shown: num(r.n), cls: "s-2", tip: [[num(r.n), "looted"]]}; }), {label: "Loot"});
      asTable(c2, ["Item", "Looted"], dr.map(function (r) { return [itemName(r.item), num(r.n)]; }));
    }
    if (nd.length) {
      var c3 = card(g, "Gathering", "By zone.");
      hbars(c3, nd.map(function (r) { return {label: itemName(r.item) + ", " + r.zone, value: r.n, shown: num(r.n), cls: "s-3",
        tip: [[num(r.n), "gathered"]]}; }), {label: "Gathering"});
      asTable(c3, ["What", "Zone", "Gathered"], nd.map(function (r) { return [itemName(r.item), r.zone, num(r.n)]; }));
    }
  }

  function auctions(d) {
    var sd = d.sales || {}, tt = sd.total || {};
    var sec = section("Your auctions", "The last " + (sd.days || 30) + " days.");
    if (!(sd.items || []).length) return empty(sec, "Nothing shared yet: turn on Auctions in the companion's sharing.");
    var sold = tt.sold || 0, gone = sold + (tt.expired || 0) + (tt.cancelled || 0);
    sec.appendChild(el("p", money(tt.gold) + " from " + num(sold) + " sales; " + (gone ? Math.round(sold / gone * 100) : 0) + "% of what you listed sold."));
    var c0 = card(sec, "What happened to what you listed");
    parts(c0, [{name: "Sold", value: sold, shown: num(sold), cls: "s-you"}, {name: "Expired", value: tt.expired || 0, shown: num(tt.expired), cls: "s-2"},
               {name: "Canceled", value: tt.cancelled || 0, shown: num(tt.cancelled), cls: "s-3"}], "Sold, expired and canceled");
    var c1 = card(sec, "Your best sellers", "Gold made.");
    hbars(c1, sd.items.slice(0, 10).map(function (r) {
      return {label: itemName(r.item), value: r.gold, shown: money(r.gold), tip: [[money(r.gold), ""], [num(r.sold), "sold"], [num(r.expired), "expired"]]};
    }), {label: "Gold by item"});
    asTable(c1, ["Item", "Sold", "Expired", "Gold"], sd.items.map(function (r) { return [itemName(r.item), num(r.sold), num(r.expired), money(r.gold)]; }));
  }

  // ------------------------------------------------------------------ your numbers as spreadsheet files (2026-12-21)
  // gold as a plain number of gold (1.25 = 1g 25s), days as 2026-12-21; made in the browser, nothing asked of the server
  function goldNum(c) { return Math.round(c || 0) / 10000; }
  function isoDay(d) { return new Date(d * 86400000).toISOString().slice(0, 10); }
  function csvCell(v) {
    if (typeof v === "number") return isFinite(v) ? String(v) : "";
    var s = String(v == null ? "" : v);
    if (/^[=+\-@\t\r]/.test(s)) s = "'" + s;   // (never a formula when a spreadsheet opens it)
    return /[",\r\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }
  function saveCsv(name, head, rows) {
    var body = [head].concat(rows).map(function (r) { return r.map(csvCell).join(","); }).join("\r\n") + "\r\n";
    var url = URL.createObjectURL(new Blob(["\ufeff" + body], {type: "text/csv;charset=utf-8"}));
    var a = el("a"); a.href = url; a.download = "goldfang-" + name + "-" + isoDay(Date.now() / 86400000) + ".csv";
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 10000);
  }
  function downloads(d) {
    var s = d.sales || {}, items = s.items || [], by = s.by_day || [], hist = d.history || [];
    if (!items.length && !by.length && !hist.length) return;
    var sec = section("Your numbers in a spreadsheet", "Each button saves a CSV file, which opens in Excel or Google Sheets. Gold is a plain number, so 1.25 is 1g 25s.");
    var row = el("div", null, "dash-csv");
    function add(label, name, head, rows) {
      if (!rows.length) return;
      var b = el("button", label, "btn"); b.type = "button";
      b.addEventListener("click", function () { saveCsv(name, head, rows); });
      row.appendChild(b);
    }
    // (every item sold; a server from before 2026-12-21 sends only the first few)
    var all = s.all || items.map(function (r) { return [r.item, r.sold, r.expired, r.cancelled, r.gold]; });
    add("Sales by item", "sales-by-item", ["Item", "Item ID", "Sold", "Expired", "Canceled", "Gold"],
      all.map(function (r) { return [itemName(r[0]), r[0], r[1] || 0, r[2] || 0, r[3] || 0, goldNum(r[4])]; }));
    add("Sales by day", "sales-by-day", ["Day", "Gold", "Sold", "Expired", "Canceled"],
      by.map(function (r) { return [isoDay(r.day), goldNum(r.gold), r.sold || 0, r.expired || 0, r.cancelled || 0]; }));
    add("Progress by day", "progress-by-day", ["Day", "Gold in the 7 days before", "Hours in the 7 days before", "Quests so far", "Kills so far", "Hours so far"],
      hist.map(function (r) { return [isoDay(r.day), goldNum(r.week_earned), r.week_hours || 0, r.quests || 0, r.kills || 0, r.hours || 0]; }));
    sec.appendChild(row);
  }

  // ------------------------------------------------------------------ the map of where you've walked
  function walkedMap(d) {
    var ws = (d.walked || []).filter(function (w) { return names.maps && names.maps[w.map]; });
    if (!ws.length) return;
    var sec = section("Where you've walked", "Every stretch your characters have walked, brighter the more often: drawn on Goldfang's own walking map.");
    var pick = el("select", null, "viz-select"); pick.setAttribute("aria-label", "Zone");
    ws.forEach(function (w) { var o = el("option", names.maps[w.map] + " (" + num(w.times) + ")"); o.value = w.map; pick.appendChild(o); });
    var box = el("div", null, "viz-map-box");
    var cv = el("canvas", null, "viz-map"); cv.width = 600; cv.height = 600;
    cv.setAttribute("role", "img");
    var note = el("p", null, "muted");
    box.appendChild(cv);
    sec.appendChild(pick); sec.appendChild(box); sec.appendChild(note);
    legend(sec, [["Walked once", "s-walk-lo", "line"], ["Walked often", "s-you", "line"], ["Land", "s-land", "bar"], ["Water", "s-water", "bar"]]);
    function draw(map) {
      note.textContent = "Loading...";
      var img = new Image();
      var s = session();
      Promise.all([
        new Promise(function (ok) { img.onload = ok; img.onerror = ok; img.src = "maps/" + map + ".png"; }),
        fetch(API + "/v1/me/paths?map=" + encodeURIComponent(map), {headers: {"Authorization": "Bearer " + s}})
          .then(function (r) { return r.ok ? r.json() : {edges: []}; })
      ]).then(function (x) {
        var res = x[1] || {}, edges = res.edges || [], G = res.grid || 200, k = cv.width / G;
        var c = cv.getContext("2d");
        c.clearRect(0, 0, cv.width, cv.height);
        c.imageSmoothingEnabled = false;
        if (img.naturalWidth) c.drawImage(img, 0, 0, cv.width, cv.height);
        var top = edges.reduce(function (a, e) { return Math.max(a, e[2]); }, 1), lt = Math.log(top + 1);
        c.lineCap = "round";
        c.lineWidth = Math.max(1.5, k * 0.9);
        edges.slice().reverse().forEach(function (e) {   // (the least walked first, the most walked on top)
          var ax = Math.floor(e[0] / G), ay = e[0] % G, bx = Math.floor(e[1] / G), by = e[1] % G;
          var t = Math.log(e[2] + 1) / lt;
          c.strokeStyle = "rgba(" + Math.round(140 + 102 * t) + "," + Math.round(104 + 88 * t) + "," + Math.round(32 + 70 * t) + "," + (0.45 + 0.55 * t).toFixed(2) + ")";
          c.beginPath(); c.moveTo((ax + 0.5) * k, (ay + 0.5) * k); c.lineTo((bx + 0.5) * k, (by + 0.5) * k); c.stroke();
        });
        var w = ws.filter(function (z) { return String(z.map) === String(map); })[0] || {};
        var walked = names.maps[map] + ": " + num(edges.length) + " stretches walked, " + num(w.times) + " times in all.";
        note.textContent = walked;
        cv.setAttribute("aria-label", "Map of " + walked);
      }).catch(function () { note.textContent = "Couldn't load that map just now."; });
    }
    pick.addEventListener("change", function () { draw(pick.value); });
    draw(ws[0].map);
  }

  function board(d) {
    var b = d.board || [], r = d.reports || [];
    if (b.length) {
      var s1 = section("Your characters on the leaderboard", "This week, as the leaderboard shows them.");
      s1.appendChild(table(["Name", "Level", "Gold earned", "Hours", "Bounty streak"], b.map(function (x) {
        return [x.name + (x.state === "ok" ? "" : x.state === "rejected" ? " (hidden)" : " (waiting for review)"), String(x.level),
                money(x.earned), String(x.hours), num(x.streak)]; })));
    }
    if (r.length) {
      var s2 = section("Your reports", "What you've sent from Goldfang, the newest first. Thank you.");
      s2.appendChild(table(["Sent", "Kind", "Version", "What you wrote"], r.map(function (x) {
        return [new Date(x.t * 1000).toLocaleDateString(), x.kind === "bug" ? "Bug" : x.kind === "idea" ? "Idea" : cap(x.kind),
                String(x.version || ""), String(x.what || "").slice(0, 160)]; })));
    }
  }

  // ------------------------------------------------------------------ loading and drawing
  function getNames(d) {
    var want = {items: {}, npcs: {}};
    ((d.sales || {}).items || []).forEach(function (r) { want.items[Math.floor(r.item / 4000)] = 1; });
    ((d.sales || {}).all || []).forEach(function (r) { want.items[Math.floor(r[0] / 4000)] = 1; });
    (d.drops || []).forEach(function (r) { want.items[Math.floor(r.item / 4000)] = 1; });
    (d.nodes || []).forEach(function (r) { want.items[Math.floor(r.item / 4000)] = 1; });
    (d.kills || []).forEach(function (r) { want.npcs[Math.floor(r.npc / 4000)] = 1; });
    var get = function (u) { return fetch(u).then(function (r) { return r.ok ? r.json() : {}; }); };
    var jobs = [get("names/quests.json").then(function (j) { names.quests = j; }), get("maps/index.json").then(function (j) { names.maps = j; })];
    ["items", "npcs"].forEach(function (kind) {
      Object.keys(want[kind]).forEach(function (k) {
        if (!names[kind][k]) jobs.push(get("names/" + kind + "-" + k + ".json").then(function (j) { names[kind][k] = j; }));
      });
    });
    return Promise.all(jobs).catch(function () {});
  }
  function draw() {
    var d = data;
    if (!d) return;
    $("dash-body").replaceChildren();
    var since = d.since ? new Date(d.since * 1000).toLocaleDateString() : "?";
    var last = d.last ? new Date(d.last * 1000).toLocaleString() : "never";
    $("dash-who").textContent = "Sharing since " + since + " · last update " + last +
      (d.contributors ? " · beside " + num(d.contributors) + " players in " + String(d.region || "").toUpperCase() : "");
    glance(d); stand(d); overTime(d); zones(d); levelling(d); loot(d); auctions(d); walkedMap(d); board(d); downloads(d);
    // (a new PC keeps your stats, 2026-12-19: signed in with Battle.net, or a move code typed into its companion)
    // (at the top, with Log out: the owner, 2026-12-19, "nothing on the page says im signed in or offers to sign out")
    $("dash-state").textContent = d.bnet ? "You're logged in with Battle.net." : "You're logged in from your companion.";
    pcs(d.pcs || []);
    joined(d.joins || [], d.links || []);
    $("dash-acct-line").textContent = d.bnet
      ? "Signed in with Battle.net. On a new PC, sign in with it in the companion and this dashboard comes with you."
      : "Not signed in with Battle.net. On the companion's Account page, Sign in with Battle.net lets a new PC keep this dashboard. A move code works too.";
  }
  function fill(d) {
    data = d;
    return getNames(d).then(function () { show("dash-main"); lastW = $("dash-body").clientWidth; draw(); });   // (shown first: the charts measure their room)
  }
  var lastW = 0, timer = null;   // (the charts drawn again for a new width: a phone turned round)
  window.addEventListener("resize", function () {
    clearTimeout(timer);
    timer = setTimeout(function () { var w = $("dash-body").clientWidth; if (data && Math.abs(w - lastW) > 40) { lastW = w; draw(); } }, 250);
  });
  // a PC that joined lately (2026-12-20, the security review: joins were silent): at the top, with what to do if it
  // wasn't you
  function joined(list, links) {
    var box = $("dash-joins");
    var here = list.filter(function (j) { return j.here; });
    var linked = links.length ? "A Battle.net account was linked to your Goldfang account on " +
      new Date(links[0].t * 1000).toLocaleString() + ". If that wasn't you, get a new key on the companion's Account page." : "";
    box.hidden = !here.length && !linked;
    box.textContent = linked;
    if (!here.length) return;
    var j = here[0];
    var how = j.how === "bnet" ? " by signing in with Battle.net" : j.how === "move" ? " with a move code" : "";
    box.textContent = "A PC (" + j.id + ") joined your account on " + new Date(j.t * 1000).toLocaleString() + how +
      (here.length > 1 ? ", and " + (here.length - 1) + " more lately" : "") +
      ". If that wasn't you, remove it under Your PCs below." + (linked ? " " + linked : "");
  }
  // your PCs, one to remove (2026-12-19: a PC sold or lost could still read this dashboard)
  var removeAsked = "";
  function pcs(list) {
    var box = $("dash-pcs");
    box.textContent = "";
    list.forEach(function (p) {
      var row = el("div", null, "dash-pc");
      var t = el("span", null);
      t.appendChild(el("strong", p.id));
      t.appendChild(el("span", ", first seen " + new Date((p.first || 0) * 1000).toLocaleDateString() + ", last seen " +
                               new Date((p.last || 0) * 1000).toLocaleString() + ".", "muted"));
      row.appendChild(t);
      if (list.length > 1) {
        var b = el("button", "Remove", "btn");
        b.type = "button";
        b.addEventListener("click", function () { removePc(p.id, b); });
        row.appendChild(b);
      }
      box.appendChild(row);
    });
  }
  function removePc(id, btn) {
    var s = session();
    if (!s) return show("dash-login");
    if (removeAsked !== id) {   // (asked once: it logs out every other browser too)
      removeAsked = id;
      $("dash-pcs-line").textContent = "Remove " + id + " from your account? It keeps working, but it no longer sees this dashboard, and every other browser logged in here is logged out. A leaderboard name that PC used first stays with it if either PC joined your account in the last 30 days. Click Remove again to go ahead.";
      return;
    }
    removeAsked = "";
    btn.disabled = true;
    fetch(API + "/v1/me/pcs", {method: "POST", headers: {"Authorization": "Bearer " + s, "Content-Type": "application/json"},
                               body: JSON.stringify({pc: id})})
      .then(function (r) { return r.json().then(function (d) { return [r.status, d]; }); })
      .then(function (x) {
        $("dash-pcs-line").textContent = x[0] === 200 ? "Removed " + x[1].removed + ". Every other browser logged in here has been logged out."
                                                      : (x[1] && x[1].error ? "That didn't work: " + x[1].error + "." : "That didn't work. Try again in a minute.");
        if (x[0] === 200) return load();
        btn.disabled = false;
      })
      .catch(function () { btn.disabled = false; $("dash-pcs-line").textContent = "Couldn't reach Goldfang just now. Try again in a minute."; });
  }

  function login(body) {
    show("dash-wait");
    return fetch(API + "/v1/login", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)})
      .then(function (r) { return r.json().then(function (d) { return [r.status, d]; }); })
      .then(function (x) {
        if (x[0] === 200 && x[1].session) {
          // (a session this browser had: ended on the server, not left valid; 2026-12-02, the security review: a link
          // with someone else's code logged you in as them and your own session stayed live for 30 days)
          var old = session();
          if (old && old !== x[1].session) fetch(API + "/v1/logout", {method: "POST", headers: {"Authorization": "Bearer " + old}}).catch(function () {});
          store(x[1].session);
          return load();
        }
        $("dash-err").textContent = (x[1] && x[1].error) || "That didn't work. Try again.";
        show("dash-login");
      })
      .catch(function () { $("dash-err").textContent = "Couldn't reach Goldfang just now. Try again in a minute."; show("dash-login"); });
  }
  function load() {
    var s = session();
    if (!s) return show("dash-login");
    show("dash-wait");
    return fetch(API + "/v1/me", {headers: {"Authorization": "Bearer " + s}})
      .then(function (r) {
        if (r.status === 401) { store(null); show("dash-login"); return null; }
        if (!r.ok) throw new Error(r.status);
        return r.json();
      })
      .then(function (d) { if (d) return fill(d); })
      .catch(function () { $("dash-err").textContent = "Couldn't reach Goldfang just now. Try again in a minute."; show("dash-login"); });
  }
  // a link with a code (#c=, from the companion or back from Battle.net) while this browser is logged in already
  // (2026-12-20, the security review's L7: someone's link logged you in to their account, where a move code you made
  // would join your PC to it): the same account goes straight on; another account is asked first, showing its PCs
  function mine(s) {
    return fetch(API + "/v1/me", {headers: {"Authorization": "Bearer " + s}})
      .then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; });
  }
  function bye(s) { fetch(API + "/v1/logout", {method: "POST", headers: {"Authorization": "Bearer " + s}}).catch(function () {}); }
  function linkLogin(code) {
    var old = session();
    if (!old) return login({code: code});
    show("dash-wait");
    return fetch(API + "/v1/login", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({code: code})})
      .then(function (r) { return r.json().then(function (d) { return [r.status, d]; }); })
      .then(function (x) {
        if (x[0] !== 200 || !x[1].session) return load();   // (a used or wrong code: stay as you were)
        var fresh = x[1].session;
        return Promise.all([mine(old), mine(fresh)]).then(function (a) {
          var was = (a[0] && a[0].pcs || []).map(function (p) { return p.id; });
          var now = (a[1] && a[1].pcs || []).map(function (p) { return p.id; });
          if (!a[0] || !was.length || now.some(function (id) { return was.indexOf(id) >= 0; })) {   // (logged out, no PCs left, or the same account)
            if (old !== fresh) bye(old);
            store(fresh);
            return load();
          }
          $("dash-swap-text").textContent = "That link opens a different Goldfang account from the one this browser is logged in to" +
            (now.length ? " (its PCs: " + now.join(", ") + ")" : "") + ". Only open it if the link came from your own companion. " +
            "Never make a move code on an account that isn't yours: it would put your PC in someone else's account.";
          $("dash-swap-stay").onclick = function () { bye(fresh); load(); };
          $("dash-swap-go").onclick = function () { bye(old); store(fresh); load(); };
          show("dash-swap");
        });
      })
      .catch(function () { load(); });
  }
  var m = /[#&]c=([A-Za-z0-9_-]+)/.exec(location.hash || "");
  if (m) { history.replaceState(null, "", location.pathname + location.search); linkLogin(m[1]); }
  else load();
  $("dash-form").addEventListener("submit", function (e) { e.preventDefault(); login({short: $("dash-code").value}); });
  $("dash-bnet").href = API + "/v1/bnet/go?dash=1";   // (Battle.net's sign-in, through Goldfang's server, back here logged in)
  $("dash-move").addEventListener("click", function () {
    var s = session();
    if (!s) return show("dash-login");
    $("dash-move").disabled = true;
    fetch(API + "/v1/me/move", {method: "POST", headers: {"Authorization": "Bearer " + s}})
      .then(function (r) { return r.json().then(function (d) { return [r.status, d]; }); })
      .then(function (x) {
        $("dash-move-line").textContent = x[0] === 200 && x[1].code
          ? "Your move code is " + x[1].code + ". In the companion on your new PC, open Settings and type it under Your account within 30 minutes. It works once."
          : (x[1] && x[1].error) || "That didn't work. Try again in a minute.";
      })
      .catch(function () { $("dash-move-line").textContent = "Couldn't reach Goldfang just now. Try again in a minute."; })
      .then(function () { $("dash-move").disabled = false; });
  });
  $("dash-out").addEventListener("click", function () {
    var s = session();
    store(null);
    if (s) fetch(API + "/v1/logout", {method: "POST", headers: {"Authorization": "Bearer " + s}}).catch(function () {});
    show("dash-login");
  });
})();
