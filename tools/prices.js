// The public price page (2026-12-21, tools/build_site.py's prices()): the region's figures from the share server's
// /v1/region-prices, names from names/items-<n>.json. Text goes in as text only; no inline styles (the site's CSP).
(function () {
  var API = __GOLDFANG_API__;
  var q = new URLSearchParams(location.search);
  if (/^(localhost|127\.0\.0\.1)$/.test(location.hostname) && /^http:\/\/(localhost|127\.0\.0\.1):\d+$/.test(q.get("api") || "")) {
    API = q.get("api");   // (the local preview, pointed at a local test server)
  }
  var $ = function (id) { return document.getElementById(id); };
  var PAGE = 50, MAX_AGE = 29 * 86400;   // (Blizzard's API terms: nothing older than 30 days)
  // (first: the items most gold changes hands for, price x sold; by number sold it opened on arrows at 2c each)
  var state = {region: "us", sort: "gold", down: true, shown: PAGE, find: ""};
  var cache = {}, names = {}, loading = {};
  var h = (location.hash || "").slice(1).split("/");
  if (["us", "eu"].indexOf(h[0]) >= 0) state.region = h[0];
  var only = /^\d+$/.test(h[1] || "") ? Number(h[1]) : null;   // (a link to one item: #us/2589)

  function money(c) {
    c = Math.max(0, Math.round(c));
    var g = Math.floor(c / 10000), s = Math.floor(c / 100) % 100, k = c % 100;
    if (g >= 100) return g.toLocaleString("en") + "g";
    if (g) return g + "g" + (s ? " " + s + "s" : "");
    return s ? s + "s" + (k ? " " + k + "c" : "") : k + "c";
  }
  function sold(n) { return n >= 10 ? Math.round(n).toLocaleString("en") : n >= 1 ? n.toFixed(1) : n > 0 ? "under 1" : "none seen"; }
  function change(p) { return p == null ? "" : p === 0 ? "steady" : (p > 0 ? "up " : "down ") + Math.abs(p) + "%"; }
  function ago(t) {
    var m = Math.max(0, Math.round((Date.now() / 1000 - t) / 60));
    if (m < 90) return m + (m === 1 ? " minute ago" : " minutes ago");
    var hr = Math.round(m / 60);
    return hr < 48 ? hr + " hours ago" : Math.round(hr / 24) + " days ago";
  }
  function cell(tr, text, cls) {
    var td = document.createElement("td");
    td.textContent = text;
    if (cls) td.className = cls;
    tr.appendChild(td);
    return td;
  }
  function say(text) { $("pr-rows").replaceChildren(); $("pr-table").hidden = true; $("pr-more").hidden = true; $("pr-note").textContent = text; }

  function press() {
    document.querySelectorAll("#pr-region button").forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.v === state.region)); });
    document.querySelectorAll("#pr-table th button").forEach(function (b) {
      var on = b.dataset.v === state.sort;
      b.parentNode.setAttribute("aria-sort", on ? (state.down ? "descending" : "ascending") : "none");
    });
  }
  function show() {
    press();
    var d = cache[state.region];
    if (!d) return say("Loading prices...");
    if (d === "error") return say("Couldn't load the prices just now. Try again in a few minutes.");
    if (Date.now() / 1000 - d.at > MAX_AGE) return say("There are no recent prices for this region.");
    $("pr-when").textContent = "Prices from " + ago(d.at) + ", from " + d.houses + " auction houses.";
    var find = state.find.trim().toLowerCase();
    var list = d.rows.filter(function (r) { return only ? r.id === only : !find || r.name.toLowerCase().indexOf(find) >= 0; });
    var key = state.sort, sign = state.down ? -1 : 1;
    list.sort(function (a, b) {
      if (key === "name") return sign * a.name.localeCompare(b.name);
      var x = a[key], y = b[key];
      if (x == null || y == null) return (x == null) - (y == null);   // (no figure: last either way)
      return sign * (x - y) || b.sold - a.sold;
    });
    if (!list.length) return say(only ? "This item has no price in this region yet." : "No item with a price matches that name.");
    $("pr-note").textContent = "";
    $("pr-table").hidden = false;
    var frag = document.createDocumentFragment();
    list.slice(0, state.shown).forEach(function (r) {
      var tr = document.createElement("tr"), td = cell(tr, "", "pr-name"), a = document.createElement("a");
      a.textContent = r.name; a.href = "#" + state.region + "/" + r.id;
      td.appendChild(a);
      cell(tr, money(r.price), "n");
      cell(tr, r.low === r.high ? money(r.low) : money(r.low) + " to " + money(r.high), "n pr-wide");
      cell(tr, change(r.week), "n " + (r.week > 0 ? "pr-up" : r.week < 0 ? "pr-down" : ""));
      cell(tr, sold(r.sold), "n");
      frag.appendChild(tr);
    });
    $("pr-rows").replaceChildren(frag);
    $("pr-more").hidden = list.length <= state.shown;
    $("pr-all").hidden = !only;
    $("pr-count").textContent = only ? "" : list.length.toLocaleString("en") + (list.length === 1 ? " item" : " items");
  }
  function getNames(ids) {
    var need = {};
    ids.forEach(function (i) { need[Math.floor(i / 4000)] = 1; });
    return Promise.all(Object.keys(need).map(function (c) {
      if (names[c]) return null;
      return fetch("names/items-" + c + ".json").then(function (r) { return r.ok ? r.json() : {}; })
        .catch(function () { return {}; }).then(function (x) { names[c] = x; });
    }));
  }
  function load() {
    var reg = state.region;
    show();
    if (loading[reg] || (cache[reg] && cache[reg] !== "error")) return;
    loading[reg] = true;
    fetch(API + "/v1/region-prices?region=" + reg).then(function (r) { if (r.status === 404) return {at: 0, houses: 0, items: {}}; if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (d) {
        var ids = Object.keys(d.items || {}).map(Number);
        return getNames(ids).then(function () {
          var rows = [];
          ids.forEach(function (i) {
            var v = d.items[i], n = (names[Math.floor(i / 4000)] || {})[i];
            if (n) rows.push({id: i, name: n, price: v[0], low: v[1], high: v[2], sold: v[3] || 0, week: v[4], gold: v[0] * (v[3] || 0)});
          });
          cache[reg] = {at: d.at, houses: d.houses, rows: rows};
        });
      }).catch(function () { cache[reg] = "error"; })
      .then(function () { loading[reg] = false; if (state.region === reg) show(); });
  }
  document.querySelectorAll("#pr-region button").forEach(function (b) {
    b.addEventListener("click", function () {
      state.region = b.dataset.v; state.shown = PAGE;
      history.replaceState(null, "", "#" + state.region + (only ? "/" + only : ""));
      load();
    });
  });
  document.querySelectorAll("#pr-table th button").forEach(function (b) {
    b.addEventListener("click", function () {
      if (state.sort === b.dataset.v) state.down = !state.down;
      else { state.sort = b.dataset.v; state.down = b.dataset.v !== "name"; }
      state.shown = PAGE; show();
    });
  });
  var timer = null;
  $("pr-find").addEventListener("input", function () {
    clearTimeout(timer);
    timer = setTimeout(function () { state.find = $("pr-find").value; only = null; state.shown = PAGE; show(); }, 120);
  });
  $("pr-form").addEventListener("submit", function (e) { e.preventDefault(); });
  $("pr-more").addEventListener("click", function () { state.shown += PAGE; show(); });
  $("pr-all").addEventListener("click", function () { only = null; history.replaceState(null, "", "#" + state.region); show(); });
  window.addEventListener("hashchange", function () {
    var p = location.hash.slice(1).split("/");
    if (["us", "eu"].indexOf(p[0]) >= 0) state.region = p[0];
    only = /^\d+$/.test(p[1] || "") ? Number(p[1]) : null;
    load();
  });
  load();
})();
