// The admin page (goldfang.gg/admin.html; tools/build_site.py writes it out as admin.js with the share server's address in
// place of __GOLDFANG_API__). 2026-12-11, the owner: "can we add an admin dashboard to the site where I can skim through
// and click accept?". It uses the dashboard's login (the same session, kept by me.html); the server answers only an
// account the author marked (app.py --admin). Names go in as text only (textContent), never as HTML.
(function () {
  "use strict";
  var API = __GOLDFANG_API__;
  var q = new URLSearchParams(location.search);
  if (/^(localhost|127\.0\.0\.1)$/.test(location.hostname) && /^http:\/\/(localhost|127\.0\.0\.1):\d+$/.test(q.get("api") || "")) {
    API = q.get("api");   // (the local preview, pointed at a local test server)
  }
  var KEY = "goldfang_session";
  var $ = function (id) { return document.getElementById(id); };
  function session() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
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

  function load() {
    var s = session();
    if (!s) { show("admin-login"); return Promise.resolve(); }
    return fetch(API + "/v1/admin/names", {headers: {"Authorization": "Bearer " + s}})
      .then(function (r) { return r.json().then(function (j) { return [r.status, j]; }); })
      .then(function (x) {
        if (x[0] === 401) return show("admin-login");
        if (x[0] === 403) return show("admin-no");
        if (x[0] !== 200) throw new Error(x[1].error || "failed");
        render(x[1]);
        show("admin-main");
      })
      .catch(function (e) { show("admin-main"); $("admin-err").textContent = "The share server didn't answer: " + e.message + "."; });
  }

  $("admin-refresh").addEventListener("click", function () { load(); });
  load();
})();
