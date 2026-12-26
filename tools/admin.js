// The admin page (goldfang.gg/admin.html; tools/build_site.py writes it out as admin.js with the share server's address in
// place of __GOLDFANG_API__). 2026-12-11, the owner: "can we add an admin dashboard to the site where I can skim through
// and click accept?"; 2026-12-19: the regular check on one page (/v1/admin/overview), blocking installs, a log, and Log in
// with Battle.net. 2026-12-20 (the security review): its own login, kept apart from the dashboard's, made only by this
// page's Battle.net sign-in and good for 4 hours (dash.ADMIN_SECS); the server answers only such a session of an account
// the author marked (app.py --admin). Everything players sent goes in as text only (textContent), never as HTML.
(function () {
  "use strict";
  var API = __GOLDFANG_API__;
  var q = new URLSearchParams(location.search);
  if (/^(localhost|127\.0\.0\.1)$/.test(location.hostname) && /^http:\/\/(localhost|127\.0\.0\.1):\d+$/.test(q.get("api") || "")) {
    API = q.get("api");   // (the local preview, pointed at a local test server)
  }
  var KEY = "goldfang_admin_session";   // (not the dashboard's goldfang_session: a dashboard login never opens this page)
  var $ = function (id) { return document.getElementById(id); };
  function session() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
  function store(v) { try { if (v) localStorage.setItem(KEY, v); else localStorage.removeItem(KEY); } catch (e) {} }
  function auth() { return {"Authorization": "Bearer " + session()}; }
  function num(n) { return Number(n || 0).toLocaleString("en"); }
  function when(t) { return t ? new Date(t * 1000).toLocaleString("en-US", {month: "short", day: "numeric", hour: "numeric", minute: "2-digit"}) : "never"; }
  function table(id, head, rows, empty) {
    var t = $(id);
    t.textContent = "";
    if (!rows.length) { var r0 = t.insertRow(); var c0 = r0.insertCell(); c0.textContent = empty; c0.className = "muted"; return; }
    var h = t.createTHead().insertRow();
    head.forEach(function (x) { var th = document.createElement("th"); th.textContent = x; h.appendChild(th); });
    var b = t.createTBody();
    rows.forEach(function (cells) {
      var r = b.insertRow();
      cells.forEach(function (x) {
        var c = r.insertCell();
        if (x && x.nodeType) c.appendChild(x); else c.textContent = x == null ? "" : String(x);
      });
    });
  }
  function post(path, body) {
    return fetch(API + path, {method: "POST", headers: Object.assign({"Content-Type": "application/json"}, auth()), body: JSON.stringify(body)})
      .then(function (r) { return r.json().then(function (j) { return [r.status, j]; }); });
  }
  function el(tag, text, cls) { var e = document.createElement(tag); if (text != null) e.textContent = text; if (cls) e.className = cls; return e; }
  function money(c) {
    c = Math.max(0, Math.floor(c || 0));
    var g = Math.floor(c / 10000), s = Math.floor(c / 100) % 100;
    if (g) return g.toLocaleString("en") + "g" + (s && g < 100 ? " " + s + "s" : "");
    return s ? s + "s" : (c % 100) + "c";
  }
  function day(t) { return t ? new Date(t * 1000).toLocaleDateString("en-US", {month: "short", day: "numeric", year: "numeric"}) : "unknown"; }
  function ago(t) {
    var s = Math.max(0, Date.now() / 1000 - (t || 0));
    if (s < 3600) return Math.round(s / 60) + " min ago";
    if (s < 86400) return Math.round(s / 3600) + " h ago";
    return Math.round(s / 86400) + " days ago";
  }
  var WORDS = {ok: "Approved", rejected: "Turned down", pending: "Waiting"};

  function show(id) {
    ["admin-wait", "admin-login", "admin-no", "admin-main"].forEach(function (x) { $(x).hidden = x !== id; });
  }

  function charLine(r) {
    var parts = ["Level " + r.level, (r.region || "").toUpperCase(), money(r.earned) + " earned in " + r.hours + " h"];
    if (r.streak) parts.push("bounty streak " + r.streak);
    parts.push("posted " + ago(r.t));
    return parts.join(", ") + ".";
  }

  function decide(name, state, row) {
    var s = session();
    row.classList.add("busy");
    return fetch(API + "/v1/admin/names", {method: "POST", headers: {"Authorization": "Bearer " + s, "Content-Type": "application/json"},
                                           body: JSON.stringify({name: name, state: state})})
      .then(function (r) { return r.json().then(function (j) { return [r.status, j]; }); })
      .then(function (x) {
        if (x[0] !== 200) throw new Error(x[1].error || "failed");
        return load();
      })
      .catch(function (e) { row.classList.remove("busy"); $("admin-err").textContent = "That didn't save: " + e.message + "."; });
  }

  function card(item, buttons) {
    var row = el("div", null, "admin-name");
    var head = el("div", null, "admin-head");
    head.appendChild(el("strong", item.name));
    head.appendChild(el("span", " " + WORDS[item.state] + ", first seen " + day(item.first) + ".", "muted"));
    row.appendChild(head);
    if (!item.chars.length) row.appendChild(el("p", "No leaderboard character uses this name right now.", "muted"));
    item.chars.forEach(function (r) {
      var p = el("p", charLine(r));
      if (r.over) p.appendChild(el("span", " Over the limits: " + r.over + ".", "err"));
      if (r.flagged) p.appendChild(el("span", " Flagged.", "err"));
      row.appendChild(p);
    });
    var bar = el("div", null, "admin-buttons");
    buttons.forEach(function (b) {
      var btn = el("button", b[0], "btn" + (b[2] ? " primary" : ""));
      btn.type = "button";
      btn.addEventListener("click", function () { decide(item.name, b[1], row); });
      bar.appendChild(btn);
    });
    row.appendChild(bar);
    return row;
  }

  function render(d) {
    var p = $("admin-pending"), dn = $("admin-decided");
    p.textContent = "";
    dn.textContent = "";
    $("admin-err").textContent = "";
    $("admin-count").textContent = d.pending.length === 1 ? "1 name is waiting." :
      (d.pending.length ? d.pending.length + " names are waiting." : "No names are waiting.");
    d.pending.forEach(function (item) {
      p.appendChild(card(item, [["Approve", "ok", true], ["Turn down", "rejected"]]));
    });
    $("admin-decided-count").textContent = "Already decided (" + d.decided.length + ")";
    d.decided.forEach(function (item) {
      var b = item.state === "ok" ? [["Turn down", "rejected"], ["Put back to waiting", "pending"]]
                                  : [["Approve", "ok"], ["Put back to waiting", "pending"]];
      dn.appendChild(card(item, b));
    });
  }

  function tile(label, value, sub) {
    var t = el("div", null, "viz-tile");
    t.appendChild(el("div", label, "viz-tile-label"));
    t.appendChild(el("div", value, "viz-tile-value"));
    if (sub) t.appendChild(el("div", sub, "viz-tile-sub"));
    return t;
  }

  function overview(d) {
    var i = d.installs, tiles = $("admin-tiles");
    tiles.textContent = "";
    tiles.appendChild(tile("Installs", num(i.total), num(i.new_7d) + " new in the last 7 days"));
    tiles.appendChild(tile("Active", num(i.active_7d), "seen in the last 7 days"));
    tiles.appendChild(tile("Sharing", num(i.sharing_7d), "sent data in the last 7 days"));
    if (i.lost_1d) tiles.appendChild(tile("Not stored", num(i.lost_1d), "sent data today, none of it could be kept"));
    tiles.appendChild(tile("Companions today", num(d.feed.length ? d.feed[0].n : 0), "fetched the price feed"));
    tiles.appendChild(tile("Battle.net", num(i.bnet), "of " + num(i.accounts) + (i.accounts === 1 ? " account" : " accounts") + " signed in"));
    table("admin-feed", ["Day", "Companions", "Of them sharing"], d.feed.map(function (r) { return [r.day, num(r.n), num(r.sharing)]; }),
          "No companion has fetched the feed yet.");
    table("admin-dl", ["Day", "Downloads", "Files"], d.downloads.map(function (r) {
      return [r.day, num(r.n), Object.keys(r.files).map(function (f) { return f + " " + r.files[f]; }).join(", ")];
    }), "No downloads in the last 14 days.");

    var pr = $("admin-prices");
    pr.textContent = "";
    if (!d.prices.length) pr.appendChild(el("p", "No price feed on the server.", "admin-warn"));
    d.prices.forEach(function (f) {
      var p = el("p");
      if (f.bad) { p.appendChild(el("span", f.region.toUpperCase() + ": the file on the server can't be read.", "admin-warn")); pr.appendChild(p); return; }
      var age = (d.now - (f.at || 0)) / 3600, stale = age > 3;
      p.appendChild(el("strong", f.region.toUpperCase() + ": "));
      p.appendChild(el("span", "made " + ago(f.at) + (stale ? " (late: it runs every hour)" : ""), stale ? "admin-warn" : "admin-ok"));
      p.appendChild(el("span", ". " + num(f.houses) + " auction houses, " + num(f.houses_vars) + " with version prices (" +
                               num(f.vars) + " items). " + Math.round(f.bytes / 1024) + " KB."));
      pr.appendChild(p);
      if (f.held) {   // (a feed held back as far off the last one; the next that agrees with it is taken)
        pr.appendChild(el("p", f.region.toUpperCase() + ": a feed was held back " + ago(f.held.at) + ": " + f.held.why +
                               ". The next feed that agrees with it is taken.", "admin-warn"));
      }
    });

    var rp = $("admin-reports");
    rp.textContent = "";
    if (!d.reports.length) rp.appendChild(el("p", "No reports in the last 30 days.", "muted"));
    d.reports.forEach(function (r) {
      var c = el("div", null, "admin-report");
      var h = el("div");
      h.appendChild(el("strong", r.kind));
      h.appendChild(el("span", " " + (r.version || "") + ", " + when(r.t) + ", install " + r.install + ", report " + r.id + ".", "muted"));
      c.appendChild(h);
      c.appendChild(el("p", r.what));
      if (r.expected) c.appendChild(el("p", "Expected: " + r.expected));
      if (r.ctx.length) { var ul = el("ul"); r.ctx.forEach(function (x) { ul.appendChild(el("li", x)); }); c.appendChild(ul); }
      rp.appendChild(c);
    });

    table("admin-errors", ["Players", "Times", "Version", "Error"], d.errors.map(function (e) {
      return [num(e.players), num(e.times), e.version, e.message];
    }), "No errors in the last 14 days.");
    table("admin-newest", ["Install", "First seen", "Last seen"], d.newest.map(function (r) {
      return [r.id, when(r.first), when(r.last)];
    }), "No installs yet.");

    var bl = $("admin-blocked");
    bl.textContent = "";
    if (!d.blocked.length) bl.appendChild(el("p", "No installs are blocked.", "muted"));
    d.blocked.forEach(function (b) {
      var row = el("div", null, "admin-name");
      row.appendChild(el("strong", b.id));
      row.appendChild(el("span", " blocked " + day(b.t) + (b.why ? ": " + b.why : "") + ".", "muted"));
      var btn = el("button", "Let back in", "btn");
      btn.type = "button";
      btn.addEventListener("click", function () { block(b.id, false, ""); });
      var bar = el("div", null, "admin-buttons");
      bar.appendChild(btn);
      row.appendChild(bar);
      bl.appendChild(row);
    });
    table("admin-log", ["When", "What", "Detail"], d.log.map(function (r) { return [when(r.t), r.action, r.detail]; }),
          "Nothing changed from this page yet.");
  }

  var asked = "";
  function block(id, on, why) {
    $("admin-block-msg").textContent = "";
    return post("/v1/admin/block", {id: id, on: on, why: why}).then(function (x) {
      $("admin-block-msg").textContent = x[0] === 200
        ? (on ? "Blocked " : "Let back in: ") + x[1].done.join(", ") + "."
        : "That didn't work: " + (x[1].error || x[0]) + ".";
      if (x[0] === 200) { $("admin-block-id").value = ""; $("admin-block-why").value = ""; return load(); }
    }).catch(function () { $("admin-block-msg").textContent = "Couldn't reach the share server just now."; });
  }

  function load() {
    var s = session();
    if (!s) { show("admin-login"); return Promise.resolve(); }
    $("admin-err").textContent = "";
    var get = function (path) {
      return fetch(API + path, {headers: auth()}).then(function (r) { return r.json().then(function (j) { return [r.status, j]; }); });
    };
    return Promise.all([get("/v1/admin/overview"), get("/v1/admin/names")])
      .then(function (both) {
        var o = both[0], n = both[1];
        if (o[0] === 401 || n[0] === 401) { store(null); return show("admin-login"); }
        if (o[0] === 403 || n[0] === 403) return show("admin-no");
        if (o[0] !== 200) throw new Error(o[1].error || o[0]);
        if (n[0] !== 200) throw new Error(n[1].error || n[0]);
        overview(o[1]);
        render(n[1]);
        show("admin-main");
      })
      .catch(function (e) { show("admin-main"); $("admin-err").textContent = "The share server didn't answer: " + e.message + "."; });
  }

  function swap(code) {   // (back from Battle.net: the one-time code in the address, swapped for a session, as me.html does)
    show("admin-wait");
    return fetch(API + "/v1/login", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({code: code})})
      .then(function (r) { return r.json().then(function (d) { return [r.status, d]; }); })
      .then(function (x) {
        // (only an admin login takes the place of the one here: a link holding another's code logged the author out)
        if (x[0] === 200 && x[1].session && !x[1].admin && session()) return load();
        if (x[0] === 200 && x[1].session) {
          var old = session();
          if (old && old !== x[1].session) fetch(API + "/v1/logout", {method: "POST", headers: {"Authorization": "Bearer " + old}}).catch(function () {});
          store(x[1].session);
          return load();
        }
        $("admin-login-err").textContent = (x[1] && x[1].error) || "That didn't work. Try again.";
        show("admin-login");
      })
      .catch(function () { $("admin-login-err").textContent = "Couldn't reach Goldfang just now. Try again in a minute."; show("admin-login"); });
  }

  $("admin-refresh").addEventListener("click", function () { load(); });
  $("admin-bnet").href = $("admin-again").href = API + "/v1/bnet/go?dash=admin";
  $("admin-out").addEventListener("click", function () {
    var s = session();
    store(null);
    if (s) fetch(API + "/v1/logout", {method: "POST", headers: {"Authorization": "Bearer " + s}}).catch(function () {});
    show("admin-login");
  });
  $("admin-block-form").addEventListener("submit", function (e) {
    e.preventDefault();
    var id = $("admin-block-id").value.trim(), why = $("admin-block-why").value.trim();
    if (!/^[A-Za-z0-9]{6,64}$/.test(id)) { $("admin-block-msg").textContent = "An install's id is its first 6 or more letters and numbers."; return; }
    if (asked !== id) {   // (asked once: blocking ends its sessions and drops its data from everything shared)
      asked = id;
      $("admin-block-msg").textContent = "Blocking " + id + " leaves it and its family out of everything shared and logs it out. Click Block again to go ahead.";
      return;
    }
    asked = "";
    block(id, true, why);
  });
  var m = /^#c=([A-Za-z0-9_-]{20,100})$/.exec(location.hash);
  if (m) {
    history.replaceState(null, "", location.pathname + location.search);   // (the code out of the address and history)
    swap(m[1]);
  } else {
    load();
  }
})();
