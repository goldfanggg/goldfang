"""The Goldfang home page (goldfang.gg; the owner's choice on 2026-11-16: a few pages on the VPS, built now, live only
at launch). Home and Download are written here; Guide, Privacy and Credits are made from docs/player-guide.md,
PRIVACY.md and CREDITS.md, so the site says what the docs say. The changelog (What's new) is made from the addon's own
What's new lines (addon/Goldfang/Welcome.lua) and site/whatsnew-older.json, linking the technical CHANGELOG.md.

    python tools/build_site.py          # -> dist/site (the downloads go in dist/site/downloads at deploy)

Store links (CurseForge, Wago) stay hidden until they're set in LINKS. Screenshots: full-size PNGs named as in SHOTS go
in site/shots/, and the pages show the light site/store/ JPG of the same name when there is one.
"""
from __future__ import annotations

import html
import os
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC, OUT = ROOT / "site", ROOT / "dist" / "site"

LINKS = {
    "discord": "https://discord.gg/FWYU4E5hZf",
    "github": "https://github.com/goldfanggg/goldfang",
    "issues": "https://github.com/goldfanggg/goldfang/issues/new/choose",
    "curseforge": "https://www.curseforge.com/wow/addons/goldfang",   # approved 2026-12-10
    "wago": "https://addons.wago.io/addons/goldfang",   # live 2026-12-09
}
# what's public yet (2026-11-28, the owner chose "Site, no downloads": the site goes up while the beta is tested; the
# zips go to testers on the Discord). DOWNLOADS: the Download page offers the zips; GITHUB_PUBLIC: links to the
# repository (it's private until it's made public, so a link would only say "not found")
# where the download buttons point (2026-12-19, daily download counts): the share server's counter
# (https://share.goldfang.gg/v1/dl/, server.app's DL_NAME), which sends the browser on to downloads/; deploy_site sets
# GF_DL_BASE to it once the server answers there. Otherwise the files themselves
DL_BASE = os.environ.get("GF_DL_BASE") or "downloads/"
DOWNLOADS = True     # (2026-12-09, the owner: "yes switch the site to public downloads", the CurseForge launch)
GITHUB_PUBLIC = True  # (2026-12-09: goldfanggg/goldfang made public)
# the Discord's beta channels open to everyone (docs/discord-posts.md 7, on the owner's yes): the Beta page's step 2
# says "open #beta-download" instead of "ask for the beta role"
BETA_OPEN = False
SHOTS = [   # name, title, caption (2026-11-29, the owner: the site's wording "sounds very AI", plainer). Shown from
    # site/store/<name>.jpg (about 100 KB each), linked to the full-size site/shots/<name>.png (2026-12-15, the website
    # review: the home page loaded 2.5 MB of PNGs)
    ("next-box", "The guide box", "Your next steps stay on screen while you play, with how far away each one is."),
    ("details", "The Gold page", "It plans the time you have, counts down to your mount, and shows what pays at your level."),
    ("guide", "The leveling guide", "Every step is listed in order, with where to go for it."),
    ("ah-panel", "The auction house panel", "You post, buy, flip and snipe from one panel."),
    ("review", "The weekly review", "It shows where your gold came from, and which advice paid."),
    ("hoard", "The Hoard", "It holds rare world drops and recipes to collect in sets, and ticks each one off as you loot it."),
    ("trophies", "Trophies", "There are trophies to earn, personal bests to beat and a merchant career to climb."),
]
# the hero's picture (2026-12-15, the website review: "the screenshot is what sells"): the Gold page, made small at build
HERO_SHOT = "details.png"
# the share card for link previews (Discord, 2026-12-15: 1200x630 under summary_large_image, was a 630 square)
SHARE_CARD = "share-card.jpg"
SHARE_SIZE = (1200, 630)
# the leaderboard's invitation shows while a region's board has fewer players than this (2026-12-15, the website review)
BOARD_INVITE_UNDER = 5
# the opt-in leaderboards (2026-11-30): a page that reads the share server's /v1/board in the browser
LEADERBOARD = True
# ...in the nav and the companion's list of what it does (2026-12-18, the owner: "hide social features" until there's a
# crowd, the improvement plan's decision 1: a board of two says nobody uses Goldfang). The page is still built, by its link
LEADERBOARD_LINKED = False
BOARD_API = "https://share.goldfang.gg"
# ranked seasons (2026-12-09, server/ranked.py): the leaderboard page's Ranked part, once the share server has /v1/ranked
RANKED = False
# the Hoard's first finds (2026-12-10): the leaderboard page's First finds part, once the Hoard has shipped and has players
# (the owner held Ranked "until we have users"; this waits the same)
HOARD_FINDS = True
HOARD_DATA = ROOT / "addon" / "Goldfang" / "HoardData.lua"
# your dashboard (2026-12-02, the owner: "a login process on the site and add dashboards for users based on their data"):
# me.html and me.js, logged in from the companion (server/dash.py). Built (the owner: "yes do steps 1, 2 and 3"), not in
# the nav or the sitemap, and not indexed, until the owner says it's for everyone (DASHBOARD_LINKED)
DASHBOARD = os.environ.get("GF_DASHBOARD", "1") != "0"
DASHBOARD_LINKED = True   # (2026-12-10, the owner: "do the others", after launch: in the nav; still not indexed, a login page)
# the public price page (2026-12-21): prices.html and prices.js, the region's figures from /v1/region-prices (served only
# with GOLDFANG_PUBLIC_PRICES=1 on the share server). Live since 2026-12-22, the owner's decision: Blizzard's API terms allow
# the data "to end users for their personal use via Your Application" and don't say whether anyone opening a free page
# counts. So one page, region figures only (the addon ships those), credited to Blizzard, nothing over 29 days. To take it
# down: GF_PRICE_PAGE=0 at the site's build (and prices.html deleted there), the server's setting removed and restarted
PRICE_PAGE = os.environ.get("GF_PRICE_PAGE", "1") != "0"
SITE = "https://goldfang.gg"   # (link previews need absolute URLs; 2026-11-30)
NAV = ([("index.html", "Home"), ("guide.html", "Guide")]
       + ([("leaderboard.html", "Leaderboard")] if LEADERBOARD and LEADERBOARD_LINKED else [])
       + ([("prices.html", "Prices")] if PRICE_PAGE else [])
       + ([("me.html", "Dashboard")] if DASHBOARD and DASHBOARD_LINKED else [])
       + [("download.html", "Download"), ("privacy.html", "Privacy")])


def home_href(href: str) -> str:
    """a page's link: the home page by its one address, "/" (not index.html, which Google then lists as a duplicate)"""
    return "/" if href == "index.html" else href


def css_hash() -> str:
    """the stylesheet's fingerprint in its link (2026-12-03: a restyle under the same version stayed cached)"""
    import hashlib
    return hashlib.sha1((SRC / "style.css").read_bytes()).hexdigest()[:8]


def js_hash(path: Path) -> str:
    """a script's fingerprint in its src, as the stylesheet's (2026-12-19: me.html got 0.29.106's account buttons while
    browsers kept the week-cached me.js of the same version, whose code didn't know them)"""
    import hashlib
    return hashlib.sha1(path.read_bytes()).hexdigest()[:8]


def version() -> str:
    """the version the site offers: GF_SITE_VERSION when set (tools/deploy_site.py sets the Stable one, 2026-12-12: a
    deploy after a beta-only publish offered everyone the beta), else the addon's own"""
    if os.environ.get("GF_SITE_VERSION"):
        return os.environ["GF_SITE_VERSION"]
    toc = (ROOT / "addon" / "Goldfang" / "Goldfang.toc").read_text(encoding="utf-8")
    return re.search(r"^## Version:\s*(\S+)", toc, re.M).group(1)


def _vkey(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v))


# ----------------------------------------------------------------------------- a little Markdown (our docs' subset)

DOC_LINKS = {"PRIVACY.md": "privacy.html", "docs/player-guide.md": "guide.html", "player-guide.md": "guide.html",
             "CHANGELOG.md": "changelog.html", "README.md": "/", "CREDITS.md": "credits.html"}


def _link(url: str) -> str:
    if url.startswith(("http://", "https://", "#", "mailto:")):
        return url
    if url in DOC_LINKS:
        return DOC_LINKS[url]
    return f"{LINKS['github']}/blob/main/{url.lstrip('./')}"


def inline(s: str) -> str:
    out, i = [], 0
    for m in re.finditer(r"`([^`]+)`", s):   # code spans first: nothing inside them is formatted
        out.append(_fmt(s[i:m.start()]))
        out.append(f"<code>{html.escape(m.group(1))}</code>")
        i = m.end()
    out.append(_fmt(s[i:]))
    return "".join(out)


def _fmt(s: str) -> str:
    # (quotes escaped too, and a link's address unescaped before it's escaped once for its href: 2026-12-02, the security
    # review: a bare URL with a " in it broke out of its href, and & in a [text](url) link came out as &amp;amp;)
    s = html.escape(s, quote=True)
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)",
               lambda m: f'<a href="{html.escape(_link(html.unescape(m.group(2))))}">{m.group(1)}</a>', s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", s)
    s = re.sub(r"(?<![\"=/])(https?://[^\s<)]+?)([.,;:]?)(?=[\s<)]|$)", r'<a href="\1">\1</a>\2', s)   # (not a trailing comma)
    return s


def markdown(text: str) -> str:
    lines, out, i = text.splitlines(), [], 0
    para: list[str] = []

    def flush():
        if para:
            out.append("<p>" + inline(" ".join(x.strip() for x in para)) + "</p>")
            para.clear()
    while i < len(lines):
        ln = lines[i]
        if not ln.strip():
            flush(); i += 1; continue
        if ln.startswith("```"):
            flush()
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            out.append("<pre><code>" + html.escape("\n".join(lines[i + 1:j])) + "</code></pre>")
            i = j + 1; continue
        m = re.match(r"(#{1,4})\s+(.*)", ln)
        if m:
            flush()
            n = len(m.group(1))
            slug = re.sub(r"[^a-z0-9]+", "-", m.group(2).lower()).strip("-")
            out.append(f'<h{n} id="{slug}">{inline(m.group(2))}</h{n}>')
            i += 1; continue
        im = re.fullmatch(r"!\[([^\]]*)\]\(([^)\s]+)\)", ln.strip())
        if im:   # a screenshot with its caption (2026-12-03, the owner: the guide "needs something to break it up")
            flush()
            src = im.group(2).removeprefix("../").removeprefix("site/")   # (the doc's path from docs/: the site's own)
            # (the light store/ JPG shown, the full-size PNG behind the click: 2026-12-15, the website review)
            out.append(f'<figure class="pic"><a href="{html.escape(src)}">{img_tag(web_src(src), im.group(1))}</a>'
                       f'<figcaption>{inline(im.group(1))}</figcaption></figure>')
            i += 1; continue
        if ln.startswith(">"):   # a callout (2026-12-03, the owner: "so its not just blocks of text")
            flush()
            quote = []
            while i < len(lines) and lines[i].startswith(">"):
                quote.append(lines[i][1:].strip())
                i += 1
            out.append('<aside class="note">' + markdown("\n".join(quote)) + "</aside>")
            continue
        if ln.lstrip().startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            head, body = rows[0], [r for r in rows[1:] if not all(re.fullmatch(r":?-+:?", c) for c in r)]
            if [h.lower() for h in head] == ["where", "what it's for"]:   # (the guide's map of the screen: cards)
                def where(a):   # ("**Next box** (on screen)": the name, then where it is, small)
                    m = re.fullmatch(r"\*\*(.+?)\*\*\s*(?:\((.+)\))?", a)
                    return (f"<h3>{inline(m.group(1))}</h3>" + (f'<span class="at">{inline(m.group(2))}</span>' if m.group(2) else "")
                            if m else f"<h3>{inline(a)}</h3>")
                out.append('<div class="places">' + "".join(f'<div class="place">{where(a)}<p>{inline(b)}</p></div>'
                                                            for a, b in body) + "</div>")
                continue
            out.append("<table><thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in head) + "</tr></thead><tbody>"
                       + "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in body) + "</tbody></table>")
            continue
        m = re.match(r"(\s*)([-*]|\d+\.)\s+(.*)", ln)
        if m:
            flush()
            tag = "ol" if m.group(2)[0].isdigit() else "ul"
            items = []
            while i < len(lines):
                m2 = re.match(r"(\s*)([-*]|\d+\.)\s+(.*)", lines[i])
                if m2 and len(m2.group(1)) == len(m.group(1)):
                    items.append([m2.group(3)])
                elif lines[i].startswith("  ") and items and lines[i].strip():
                    items[-1].append(lines[i].strip())   # a continuation line (or a nested item, kept as text)
                else:
                    break
                i += 1
            out.append(f"<{tag}>" + "".join(f"<li>{inline(' '.join(it))}</li>" for it in items) + f"</{tag}>")
            continue
        para.append(ln)
        i += 1
    flush()
    return "\n".join(out)


# ----------------------------------------------------------------------------- pages

def page(name: str, title: str, body: str, desc: str) -> str:
    # the home page's links go to "/", its one address (2026-12-07: Google Search Console listed /index.html as an
    # "alternative page with proper canonical tag", found by following the menu's Home link)
    nav = "".join(f'<a href="{home_href(href)}"{" class=on aria-current=page" if href == name else ""}>{label if (href, DOWNLOADS) != ("download.html", False) else "Beta"}</a>' for href, label in NAV)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(desc)}">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(desc)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{SITE}/{'' if name == 'index.html' else name}">
<meta property="og:image" content="{SITE}/{SHARE_CARD}">
<meta property="og:image:width" content="{SHARE_SIZE[0]}">
<meta property="og:image:height" content="{SHARE_SIZE[1]}">
<meta property="og:image:alt" content="Goldfang, the gold and leveling addon for WoW Forever, beside its Gold page">
<meta property="og:site_name" content="Goldfang">
<meta name="twitter:card" content="summary_large_image">
<link rel="canonical" href="{SITE}/{'' if name == 'index.html' else name}">
<link rel="icon" href="icon.png">
<link rel="stylesheet" href="style.css?v={version()}-{css_hash()}">
</head>
<body>
<a class="skip" href="#main">Skip to the page</a>
<header class="top"><div class="in">
  <a class="brand" href="/">{img_tag("logo-mark.webp", "Goldfang", lazy=False)}</a>
  <nav aria-label="Site">{nav}<a href="{LINKS['discord']}">Discord</a></nav>
</div></header>
<main id="main" tabindex="-1">
{body}
</main>
<footer><div class="in">
  <span>Goldfang {version()} · GPLv3 · <a href="{LINKS['github']}">source</a> ·
    <a href="changelog.html">changelog</a> · <a href="credits.html">credits</a></span>
  <span>World of Warcraft is a trademark of Blizzard Entertainment, Inc. Goldfang is not affiliated with Blizzard Entertainment.</span>
</div></footer>
</body>
</html>
"""


_SIZES: dict = {}
OUT_FILES: dict = {}   # (pictures the build makes, by site path, so img_tag can size them: logos())


def img_size(path: Path) -> tuple[int, int] | None:
    """an image's width and height, for its <img> (the page keeps its place while it loads)"""
    if path not in _SIZES:
        try:
            from PIL import Image
            with Image.open(path) as im:
                _SIZES[path] = im.size
        except (OSError, ImportError):
            _SIZES[path] = None
    return _SIZES[path]


def web_src(src: str) -> str:
    """the light picture to show for a site path: shots/<name>.png has a ~100 KB store/<name>.jpg beside it (2026-12-15,
    the website review: the full-size PNGs are 0.2 to 1 MB each); the PNG stays the full-size link"""
    m = re.fullmatch(r"shots/([\w-]+)\.png", src)
    if m and (SRC / "store" / f"{m.group(1)}.jpg").is_file():
        return f"store/{m.group(1)}.jpg"
    return src


def img_tag(src: str, alt: str, lazy: bool = True, cls: str = "") -> str:
    """<img> with its width and height from the file (built or in site/), lazy below the fold"""
    f = OUT_FILES.get(src) or SRC / src
    wh = img_size(f) if f.is_file() else None
    attrs = [f'class="{cls}"'] if cls else []
    attrs += [f'src="{html.escape(src)}"', f'alt="{html.escape(alt)}"']
    if wh:
        attrs.append(f'width="{wh[0]}" height="{wh[1]}"')
    if lazy:
        attrs.append('loading="lazy"')
    return f"<img {' '.join(attrs)}>"


def shots_html() -> str:
    cards = []
    for name, title, cap in SHOTS:
        full, small = f"shots/{name}.png", web_src(f"shots/{name}.png")
        img = (f'<a href="{full}" title="Full size">{img_tag(small, title)}</a>'
               if (SRC / full).is_file()
               else f"<span>Screenshot to come:<br>{html.escape(title)}</span>")
        cards.append(f'<figure class="shot"><div class="img">{img}</div>'
                     f'<figcaption class="cap"><b>{html.escape(title)}</b> {html.escape(cap)}</figcaption></figure>')
    return '<div class="shots">' + "".join(cards) + "</div>"


def addon_buttons(v: str) -> str:
    """the addon's downloads: the stores first (2026-12-22: their apps install and update it, and a store lists an addon
    by its own downloads), the .zip after them"""
    stores = [f'<a class="btn" href="{LINKS[key]}">{label}</a>'
              for key, label in (("curseforge", "Get it on CurseForge"), ("wago", "Wago")) if LINKS[key]]
    b = stores + [f'<a class="btn" href="{DL_BASE}Goldfang-{v}.zip">Download the .zip</a>']
    return b[0].replace('class="btn"', 'class="btn primary"', 1) + "".join(b[1:])


ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]


def sec(i: int, title: str) -> str:
    """A section title: its roman numeral, the title in spaced capitals, a hairline to the edge."""
    return f'<div class="sec"><span class="no">{ROMAN[i - 1]}</span><h2>{title}</h2></div>'


def home() -> str:
    # (2026-11-29, the owner: "it all sounds very AI, can we clean it up?": shorter, plainer, no slogans. 2026-12-03,
    # the owner: gold first, the features listed, "not just blocks of text"; and no "with an arrow" anywhere: "it's not
    # a feature, it's expected")
    feats = [
        ("Your next gold steps",
         "Questing, farming, gathering, crafting and the auction house are compared for your character. The best "
         "options right now are in the guide box, with what each is worth."),
        ("Got an hour?",
         "Say how long you've got and it plans the session: post what's in your bags, work your flips, make your "
         "crafts, then the best farm or gathering for your level."),
        ("The auction house",
         "Post, buy, flip and snipe from one panel. It never posts under your floor price, posts only what sells in an "
         "auction's time, and holds your stock through a dip instead of selling cheap."),
        ("Mount money",
         "What you need for your mount at 40 and at 60, how short you are, and the quickest way to close the gap."),
        ("Tooltips and alerts",
         "What an item sells for, how fast, its week's low and high, and who drops it. A line when loot is worth "
         "keeping, when you're undercut, and when something you watch is cheap or reaches the price you set."),
        ("Did it pay?",
         "Your week's sales, what your flips made, and a weekly review of where your gold came from."),
    ]
    cards = "".join(f'<div class="card"><span class="num">{ROMAN[i - 1]}</span><h3>{t}</h3><p>{d}</p></div>'
                    for i, (t, d) in enumerate(feats, 1))
    guide = [
        ("One route to 60", "Built from Forever's own quests, from your starting zone on. It picks up from your quest log "
                            "wherever you are."),
        ("Fewer trips", "Everything at the same NPC is one stop, a camp's quests are done together, and a town visit "
                        "covers your hand-ins, trainer and vendor in one walk."),
        ("Your plans first", "Class quests or a dungeon's quests can go ahead of the route when you want them to, and "
                             "there are event and reputation guides."),
        ("Better as people play", "Players who opt in share anonymous quest times and kill pace, so the route is "
                                  "measured on real play and improves as more people use it."),
    ]
    guide_html = "".join(f"<li><b>{t}</b><span>{d}</span></li>" for t, d in guide)
    # the companion's own section (2026-12-05, the owner: "the companion is important as it's what feeds us info too, so
    # I want it to be somewhat pushed as something they will find benefit in too")
    comp = [
        ("Fresh prices every login", "Your auction house's prices come in after each play session with no accounts or keys, so the "
                                       "Gold page, flips and tooltips are never out of date, even before you scan."),
        ("A plan from your own play", "Your route with rates measured at your own pace, crafting plans, flips and snipes, "
                                      "each character's errands and the weekly review, all refreshed after you play."),
        ("Price alerts while you're away", "A Windows notification, or a message in your own Discord channel, when an item you "
                                           "watch is cheap or your auction is undercut. They're off until you turn them on."),
        ("Your dashboard", "Your gold, leveling and auctions over time on goldfang.gg, with a map of where you've been, "
                           "beside everyone else's. One click on My dashboard opens it, with nothing to sign up for."),
    ] + ([
        ("The leaderboards", "Put a character on this week's goldfang.gg leaderboards under a name you pick: gold earned, "
                             "gold per hour and bounty streaks."),
    ] if LEADERBOARD_LINKED else []) + [
        ("Always up to date", "It installs the addon for you and keeps both up to date. Tick Get beta builds to get each "
                              "new version first."),
        ("Makes Goldfang better", "With sharing on, your quest times, kill pace and prices go into everyone's routes and "
                                  "prices, and you get the better numbers back. You choose what's shared."),
    ]
    comp_html = "".join(f"<li><b>{t}</b><span>{d}</span></li>" for t, d in comp)
    body = f"""
<section class="hero">
  <div class="embers"><i></i><i></i><i></i><i></i><i></i><i></i></div>
  <div class="hero-text">
    {img_tag("logo-hero.webp", "Goldfang", lazy=False, cls="logo")}
    <h1>The <em>gold</em> and <em>leveling</em> addon for WoW Forever</h1>
    <p class="sub">Goldfang weighs questing, farming, crafting and the auction house for your character, and tells you
      the best way to spend the time you have. It comes with a leveling guide that takes you from your starting zone
      to 60.</p>
    <div class="buttons">
      <a class="btn primary" href="download.html">{'Download Goldfang' if DOWNLOADS else 'Join the beta'}</a>
      <a class="btn" href="guide.html">How it works</a>
    </div>
  </div>
  <figure class="hero-shot">
    <a href="shots/{HERO_SHOT}" title="Full size">{img_tag("hero-shot.webp", "Goldfang's Gold page in game", lazy=False)}</a>
    <figcaption>The Gold page plans the time you have, counts down to your mount, and shows which gathering pays at
      your level.</figcaption>
  </figure>
</section>

<section class="pillars" aria-label="In short">
  <div><b>Knows what pays</b><span>Questing, farming, gathering, crafting and the auction house, compared for your
    character at today's prices.</span></div>
  <div><b>Fits your time</b><span>Say how long you've got, and it plans the session around what pays most.</span></div>
  <div><b>Gets smarter</b><span>Routes and prices come from real players' play, and improve as more people
    share.</span></div>
</section>

<section>
  {sec(1, "Making gold")}
  <div class="grid">{cards}</div>
</section>

<section>
  {sec(2, "The leveling guide")}
  <div class="feature">
    <div class="feature-text">
      <p class="lead">Questing is a good source of gold too, so Goldfang comes with a leveling guide. It's a separate
        addon in the same download: untick it and keep the guide you're used to.</p>
      <ul class="ticks">{guide_html}</ul>
    </div>
  </div>
</section>

<section>
  {sec(3, "The companion")}
  <div class="feature">
    <div class="feature-text">
      <p class="lead">Goldfang works on its own, but without the companion its auction prices are the ones that shipped
        with your version. The companion is a Windows app that runs by the clock: after you log out or reload, it brings in
        your own auction house's prices and rebuilds your plans from them, ready for your next login.</p>
      <ul class="ticks">{comp_html}</ul>
      <div class="buttons left"><a class="btn primary" href="download.html#companion">Get the companion</a></div>
    </div>
  </div>
</section>

<section>
  {sec(4, "Three parts")}
  <div class="parts">
    <div class="card"><h3>Goldfang <span>the addon</span></h3>
      <p>The Gold page, the auction house, mail and vendor panels, price tooltips and the quest tracker. It works on
      its own.</p></div>
    <div class="card"><h3>Goldfang Guide <span>optional</span></h3>
      <p>The leveling guide. It comes in the same download. Untick it in the AddOns list to use a different
      guide.</p></div>
    <div class="card"><h3>The companion <span>optional, Windows</span></h3>
      <p>Brings in your auction house's prices after each play session, plans from your own play, opens your dashboard, puts you on
      the leaderboards, and keeps itself and the addon up to date.</p></div>
  </div>
</section>

<section>
  {sec(5, "In game")}
  {shots_html()}
</section>

<section class="cta">
  <h2>{'Get Goldfang' if DOWNLOADS else 'Try the beta'}</h2>
  <p>{'Free, from the Download page or your addon manager.' if DOWNLOADS else
      "Goldfang is being tested now. Join the Discord to try it, tell us what you think, and hear when it's out."}</p>
  <div class="buttons">
    <a class="btn primary" href="download.html">{'Download' if DOWNLOADS else 'How to join'}</a>
    <a class="btn" href="{LINKS['discord']}">Join the Discord</a>
  </div>
</section>
"""
    return page("index.html", "Goldfang: WoW Forever gold addon and leveling guide", body,
                "Goldfang is an addon for WoW Forever that plans your gold: questing, farming, crafting and the "
                "auction house compared for your character, with a leveling guide from your starting zone to 60.")


def coming_soon() -> str:
    """the Download page while the beta is with testers (DOWNLOADS off). 2026-12-03: how to join in steps, what each
    part is, and what testers are asked; BETA_OPEN once the Discord's beta channels are open to everyone"""
    v = version()
    join = ("Open <b>#beta-download</b>: the downloads and how to install them are pinned there." if BETA_OPEN else
            "Say hello in <b>#general</b> and ask for the beta role. Then <b>#beta-download</b> has the downloads and how "
            "to install them.")
    body = f"""
<section class="doc">
  <h1>The beta</h1>
  <p class="lead">Goldfang {v} is being tested now, and you can try it. Downloads open here when testing is done.</p>
</section>
<section class="beta-steps">
  <ol class="big-steps">
    <li><b>Join the Discord</b><span>The Goldfang Discord is where the beta lives.</span>
      <a class="btn primary" href="{LINKS['discord']}">Join the Discord</a></li>
    <li><b>Get the downloads</b><span>{join}</span></li>
    <li><b>Install and play</b><span>Run the companion's installer: it finds World of Warcraft and installs the addon for
      you. Then log in and play as you normally would.</span></li>
  </ol>
</section>
<section>
  <div class="dl">
    <div class="card">
      <div class="k">The addon</div>
      <h3>Goldfang and Goldfang Guide</h3>
      <p>The gold planner, the auction house, mail and vendor panels, tooltips, and the leveling guide (untick it to
        keep your usual guide). Works on any system.</p>
    </div>
    <div class="card">
      <div class="k">Optional · Windows</div>
      <h3>The companion</h3>
      <p>Recommended. Brings in your auction house's prices after each play session, plans from your own play, opens your dashboard
        on goldfang.gg, puts you on the leaderboards, and keeps itself and the addon up to date. If you share, your play
        makes the routes and prices better for everyone. It's code-signed, but while the signature is new Windows may still warn the first time:
        <strong>More info</strong>, then <strong>Run anyway</strong>. Tick <strong>Get beta builds</strong> in its settings
        to get each new version first.</p>
    </div>
  </div>
</section>
<section class="doc">
  <h2 id="what-wed-like-from-testers">What we'd like from testers</h2>
  <ul class="ticks">
    <li><b>Play normally</b><span>A few evenings of what you'd do anyway: leveling, the auction house, farming.</span></li>
    <li><b>Tell us what felt wrong</b><span>A step that sent you somewhere odd, something confusing, anything slow. Post in
      #beta-feedback, even if you're not sure it's a bug.</span></li>
    <li><b>Report bugs from the game</b><span>Details &gt; Settings &gt; Help &gt; Report a bug or an idea. It adds what we need
      and never your name.</span></li>
    <li><b>Share if you're happy to</b><span>Sharing is off unless you turn it on. If you do, real quest times and prices
      make Goldfang better for everyone. <a href="privacy.html">What's sent</a>.</span></li>
  </ul>
  <p class="muted">What it does: <a href="guide.html">the guide</a>. What's new: <a href="changelog.html">the changelog</a>.</p>
</section>
"""
    return page("download.html", "Goldfang beta", body, f"Goldfang {v} is in beta: join the Discord to try it.")


def unlink_github(text: str) -> str:
    """the repository's links as plain text while it's private (GITHUB_PUBLIC off); the footer's "source ·" goes"""
    text = re.sub(r'<a href="https://github\.com/goldfanggg/goldfang">source</a> ·\s*', "", text)
    text = re.sub(r'<a href="https://github\.com/goldfanggg/[^"]*">([^<]*)</a>', r"\1", text)
    # (a sentence pointing at the repository goes: the player guide's "Bugs can also go to GitHub issues: <url>")
    text = re.sub(r"\s*Bugs can also go to GitHub issues:\s*https://github\.com/goldfanggg/\S*", "", text)
    return re.sub(r"https://github\.com/goldfanggg/goldfang[^\s<,]*", "GitHub (once the source is public)", text)


def installer_mb(v: str) -> int:
    """the companion installer's size in MB as Windows counts them (2**20 bytes), from the built file in dist/ when this
    PC has it; else 49, 0.29.92's 51,419,304 bytes (2026-12-15, the website review: the site called it "small")"""
    f = ROOT / "dist" / f"GoldfangCompanionSetup-{v}.exe"
    return round(f.stat().st_size / 2 ** 20) if f.is_file() else 49


def download() -> str:
    v = version()
    mb = installer_mb(v)
    body = f"""
<section class="doc">
  <h1>Download</h1>
  <p class="lead">Goldfang {v}. Nothing to sign up for. If something's wrong, tell us on the Discord.</p>
</section>
<section>
  <h2 class="sr">The addon and the companion</h2>
  <div class="dl">
    <div class="card">
      <div class="k">The addon</div>
      <h3>Goldfang {v}</h3>
      <p>The addon, with Goldfang Guide (the leveling guide) in the same zip. It works on its own.</p>
      <div class="buttons">{addon_buttons(v)}</div>
      <ol class="steps">
        <li>With the CurseForge or Wago app, click Install there: it goes in the right folder, and the app keeps it up to
          date. With the .zip, unzip it into <code>World of Warcraft\\_forever_\\Interface\\AddOns\\</code> (you get <code>Goldfang</code> and <code>Goldfang_Guide</code> folders).</li>
        <li>Start the game, tick Goldfang in the AddOns list, and log in. Goldfang Guide, under it, is the leveling
          guide: untick it if you'd rather follow another guide and keep only the gold side.</li>
        <li>Type <code>/gf check</code>: one line per feature, so you can see that everything works.</li>
      </ol>
    </div>
    <div class="card companion" id="companion">
      <div class="k">Recommended · Windows</div>
      <h3>Goldfang companion {v}</h3>
      <p class="why">Without the companion, Goldfang uses the auction prices that shipped with your version, and they get
        older every day. With it, your own auction house's prices come in after each play session, and your plans, flips and
        weekly review are rebuilt from them.</p>
      <p>It also opens your dashboard on goldfang.gg, can put you on the leaderboards, and keeps itself and the addon up
        to date. If you choose to share, your play makes the routes and prices better for everyone.</p>
      <p class="facts">It's for Windows and is about {mb} MB. It's signed by the developer, so Windows shows the
        developer's name as its verified publisher. Sharing is off unless you turn it on.</p>
      <div class="buttons"><a class="btn primary" href="{DL_BASE}GoldfangCompanionSetup-{v}.exe">Download the companion ({mb} MB)</a></div>
      <ol class="steps">
        <li>Log in to the game once with Goldfang on, so there's something for it to read.</li>
        <li>Run <code>GoldfangCompanionSetup.exe</code>. If your browser or Windows asks about it first, the notes below
          say why.</li>
        <li>Pick your World of Warcraft folder. It then runs from the tray by the clock.</li>
      </ol>
      <h4>If your browser or Windows asks first</h4>
      <p>Your browser may say the file isn't commonly downloaded. That only means few people have downloaded it so far,
        not that anything was found in it. Open the download's menu and choose to keep it.</p>
      <p>When you run it, Windows may say it protected your PC. Windows shows this for new programs it hasn't seen
        many times yet, even signed ones. Click <strong>More info</strong>, check the publisher's name, and then click
        <strong>Run anyway</strong>.</p>
      <p class="muted">Prices come with it, so there are no accounts or keys to set up. More in
        <a href="guide.html#the-companion-optional-windows">the guide</a>.</p>
    </div>
  </div>
</section>
<section class="doc">
  {sec(1, "Source and help")}
  <p>The source code is on <a href="{LINKS['github']}">GitHub</a>. Questions: the <a href="{LINKS['discord']}">Goldfang Discord</a>.
    Bugs: <a href="{LINKS['issues']}">open an issue</a> and paste what <code>/gf check</code> says. What's new:
    <a href="changelog.html">the changelog</a>.</p>
</section>
"""
    return page("download.html", "Download Goldfang for WoW Forever", body,
                f"Download Goldfang {v}, the gold and leveling addon for WoW Forever, and its Windows companion, which "
                "brings in your auction house's prices after each play session.")


LEADERBOARD_JS = r"""
(function () {
  var API = %(api)s;
  var q = new URLSearchParams(location.search);
  if (/^(localhost|127\.0\.0\.1)$/.test(location.hostname) && /^http:\/\/(localhost|127\.0\.0\.1):\d+$/.test(q.get("api") || "")) {
    API = q.get("api");   // (the local preview, pointed at a local test server)
  }
  var state = {region: "us", board: "earned", band: "all"};
  var h = (location.hash || "").slice(1).split("/");
  if (["us", "eu"].indexOf(h[0]) >= 0) state.region = h[0];
  if (["earned", "gph", "streak"].indexOf(h[1]) >= 0) state.board = h[1];
  if (["all", "1-29", "30-49", "50-60"].indexOf(h[2]) >= 0) state.band = h[2];
  var cache = {};
  var rows = document.getElementById("lb-rows"), note = document.getElementById("lb-note"),
      col = document.getElementById("lb-col"), when = document.getElementById("lb-when"),
      invite = document.getElementById("lb-invite"), table = rows.parentNode;
  var INVITE_UNDER = %(invite)d;   // (an invitation while the region's board has fewer players: 2026-12-15)
  var COLS = {earned: "Gold earned", gph: "Gold per hour", streak: "Days"};

  function money(c) {
    c = Math.max(0, Math.floor(c));
    var g = Math.floor(c / 10000), s = Math.floor(c / 100) %% 100;
    if (g) return g.toLocaleString("en") + "g" + (s ? " " + s + "s" : "");
    return s ? s + "s" + (c %% 100 ? " " + (c %% 100) + "c" : "") : (c %% 100) + "c";
  }
  function value(v) {
    if (state.board === "streak") return v + (v === 1 ? " day" : " days");
    return money(v) + (state.board === "gph" ? " /h" : "");
  }
  function cell(tr, text, cls) {
    var td = document.createElement("td");
    td.textContent = text;
    if (cls) td.className = cls;
    tr.appendChild(td);
  }
  function say(text) { rows.replaceChildren(); note.textContent = text; }
  function show() {
    var d = cache[state.region];
    col.textContent = COLS[state.board];
    if (!d) return;
    if (d === "error") {
      if (invite) invite.hidden = true;
      table.hidden = false;
      return say("Couldn't reach the leaderboard just now. Try again in a few minutes.");
    }
    when.textContent = d.week_of ? "The 7 days since " + d.week_of + "." : "";
    if (invite) invite.hidden = ((((d.boards || {}).earned || {}).all) || []).length >= INVITE_UNDER;
    var list = ((d.boards || {})[state.board] || {})[state.band] || [];
    table.hidden = !list.length;
    if (!list.length) return say("No one is on this board yet this week.");
    note.textContent = "";
    var frag = document.createDocumentFragment();
    list.forEach(function (r, i) {
      var tr = document.createElement("tr");
      cell(tr, String(i + 1), "n");
      cell(tr, String(r.name || "A player"), r.name === "A player" ? "anon" : "");
      cell(tr, String(r.level || ""), "n");
      cell(tr, value(Number(r.value) || 0), "n");
      frag.appendChild(tr);
    });
    rows.replaceChildren(frag);
  }

  // ranked seasons (2026-12-09): /v1/ranked, the region's season, tier spread and ladder
  var rk = {}, rkRows = document.getElementById("rk-rows");
  function rkShow() {
    if (!rkRows) return;
    var d = rk[state.region], note = document.getElementById("rk-note");
    if (!d) return;
    if (d === "error") { rkRows.replaceChildren(); note.textContent = "Couldn't reach the ranked ladder just now."; return; }
    var s = d.season, head = document.getElementById("rk-season");
    if (!s) { head.textContent = "Ranked starts soon."; rkRows.replaceChildren(); note.textContent = ""; return; }
    head.textContent = s.name + (s.end ? ", until " + new Date(s.end * 1000).toISOString().slice(0, 10) : "") +
      ": each day you play half an hour or more is a match.";
    var spread = document.getElementById("rk-spread"), frag = document.createDocumentFragment();
    (d.tiers || []).forEach(function (t) {
      var b = document.createElement("span");
      b.className = "rk-tier rk-" + t.toLowerCase();
      b.textContent = t + " " + ((d.spread || {})[t] || 0);
      frag.appendChild(b);
    });
    spread.replaceChildren(frag);
    var list = d.ladder || [], top = (d.top || []).length;
    if (!list.length) { rkRows.replaceChildren(); note.textContent = "No one placed yet this season."; return; }
    note.textContent = "";
    var rows = document.createDocumentFragment();
    list.forEach(function (r, i) {
      var tr = document.createElement("tr");
      cell(tr, String(i + 1), "n");
      cell(tr, String(r.name || "A player"), r.name === "A player" ? "anon" : "");
      cell(tr, String(r.level || ""), "n");
      var rank = i < top ? "Goldfang (" + r.fp + ")" :
        r.tier + " " + ["", "I", "II", "III", "IV"][r.div] + ", " + r.lp + " pts";
      cell(tr, rank, "rk-" + String(r.tier || "").toLowerCase());
      cell(tr, (r.wins || 0) + " of " + (r.matches || 0), "n");
      rows.appendChild(tr);
    });
    rkRows.replaceChildren(rows);
  }
  function rkLoad() {
    if (!rkRows) return;
    var region = state.region;
    if (rk[region]) return rkShow();
    fetch(API + "/v1/ranked?region=" + region, {headers: {"Accept": "application/json"}})
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (d) { rk[region] = d; })
      .catch(function () { rk[region] = "error"; setTimeout(function () { delete rk[region]; }, 60000); })
      .then(function () { if (state.region === region) rkShow(); });
  }

  // the Hoard's first finds (2026-12-10): /v1/hoard, names from hoard-items.json (HoardData.lua)
  var hf = {}, hfRows = document.getElementById("hf-rows"), hfNames = null;
  function hfShow() {
    if (!hfRows || !hfNames) return;
    var d = hf[state.region], note = document.getElementById("hf-note");
    if (!d) return;
    if (d === "error") { hfRows.replaceChildren(); note.textContent = "Couldn't reach the first finds just now."; return; }
    var list = d.first || [];
    if (!list.length) { hfRows.replaceChildren(); note.textContent = "No finds yet."; return; }
    note.textContent = "";
    var rows = document.createDocumentFragment();
    list.forEach(function (f) {
      var tr = document.createElement("tr"), n = hfNames[String(f.item)];
      cell(tr, n ? n[0] : "Item " + f.item, "");
      cell(tr, String(f.name || "A player"), f.name === "A player" ? "anon" : "");
      cell(tr, new Date(f.t * 1000).toISOString().slice(0, 10), "n");
      var c = (d.found || {})[String(f.item)] || 1;
      cell(tr, c + (c === 1 ? " player" : " players"), "n");
      rows.appendChild(tr);
    });
    hfRows.replaceChildren(rows);
  }
  function hfLoad() {
    if (!hfRows) return;
    var region = state.region;
    if (!hfNames) {
      hfNames = {};
      fetch("hoard-items.json").then(function (r) { return r.json(); }).then(function (j) { hfNames = j; hfShow(); })
        .catch(function () {});
    }
    if (hf[region]) return hfShow();
    fetch(API + "/v1/hoard?region=" + region, {headers: {"Accept": "application/json"}})
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (d) { hf[region] = d; })
      .catch(function () { hf[region] = "error"; setTimeout(function () { delete hf[region]; }, 60000); })
      .then(function () { if (state.region === region) hfShow(); });
  }
  function load() {
    var region = state.region;
    rkLoad();
    hfLoad();
    if (cache[region]) return show();
    say("Loading...");
    fetch(API + "/v1/board?region=" + region, {headers: {"Accept": "application/json"}})
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (d) { cache[region] = d; })
      .catch(function () { cache[region] = "error"; setTimeout(function () { delete cache[region]; }, 60000); })
      .then(function () { if (state.region === region) show(); });
  }
  function tabs(id, key) {
    var el = document.getElementById(id);
    Array.prototype.forEach.call(el.querySelectorAll("button"), function (b) {
      b.setAttribute("aria-pressed", b.dataset.v === state[key] ? "true" : "false");
      b.addEventListener("click", function () {
        state[key] = b.dataset.v;
        Array.prototype.forEach.call(el.querySelectorAll("button"), function (o) {
          o.setAttribute("aria-pressed", o === b ? "true" : "false");
        });
        history.replaceState(null, "", "#" + [state.region, state.board, state.band].join("/"));
        load();
      });
    });
  }
  tabs("lb-region", "region"); tabs("lb-board", "board"); tabs("lb-band", "band");
  load();
})();
"""


# the dashboard's script: its own file (tools/dashboard.js, 2026-12-03, charts), the share server's address put in
DASH_JS = Path(__file__).with_name("dashboard.js")


def dashboard() -> str:
    """your dashboard (2026-12-02): logged in from the companion; filled in the browser from the share server"""
    body = f"""
<section class="doc board dashboard">
  <h1>Your Goldfang</h1>
  <div id="dash-wait"><p class="muted">Loading...</p></div>
  <div id="dash-swap" hidden>
    <p class="lead" id="dash-swap-text"></p>
    <div class="buttons left"><button type="button" class="btn primary" id="dash-swap-stay">Stay on my account</button>
      <button type="button" class="btn" id="dash-swap-go">Open the other account</button></div>
  </div>
  <div id="dash-login" hidden>
    <p class="lead">Your dashboard shows your gold, your leveling and your auctions over time, beside everyone else's,
      from what your Goldfang companion sends. It needs no account: the companion opens it for you.</p>
    <ul class="ticks">
      <li><b>Your gold</b><span>It shows your gold an hour day by day, and where you stand this week among everyone at your
        level.</span></li>
      <li><b>Your time</b><span>It shows where your time goes, by zone and by what you were doing, beside other players in the
        same zone at the same levels.</span></li>
      <li><b>Your leveling</b><span>It counts the quests you've done at each level, and shows how your quest times
        compare with most players'.</span></li>
      <li><b>Your auctions and your map</b><span>It lists what sold in the last 30 days and your best sellers, and draws a
        map of every stretch your characters have walked.</span></li>
    </ul>
    <div class="buttons left"><a class="btn primary" href="download.html#companion">Get the companion</a></div>
    <h2 class="dash-have">Already have the companion?</h2>
    <p>In the companion, click <strong>My dashboard</strong> on the Account page, and it opens this page logged in. On your phone, type
      the code it shows here:</p>
    <form id="dash-form" class="dash-form" autocomplete="off">
      <input id="dash-code" inputmode="text" maxlength="12" placeholder="ABCD-EFGH" aria-label="Code from the companion">
      <button type="submit" class="btn primary">Log in</button>
    </form>
    <p class="err" id="dash-err"></p>
    <p>Signed in with Battle.net in the companion? You can log in with it here too, on any device.</p>
    <div class="buttons left"><a class="btn" id="dash-bnet" href="#">Log in with Battle.net</a></div>
    <p class="muted">No password, no e-mail: the code comes from your companion and works once, for 10 minutes. You stay
      logged in on this device for 30 days. What it shows is what you share:
      <a href="privacy.html">privacy</a>.</p>
  </div>
  <div id="dash-main" hidden>
    <div class="dash-bar"><span id="dash-state">You're logged in.</span><button type="button" class="btn" id="dash-out">Log out</button></div>
    <p class="dash-joins" id="dash-joins" hidden></p>
    <p class="muted" id="dash-who"></p>
    <div id="dash-body"></div>
    <div class="dash-acct">
      <p id="dash-acct-line"></p>
      <h3>Your PCs</h3>
      <p class="muted">Each PC by its id, which the companion shows on its Account page. Remove a PC you've sold
        or lost: it can no longer see this dashboard, and every other browser logged in here is logged out.</p>
      <div id="dash-pcs"></div>
      <p class="muted" id="dash-pcs-line"></p>
      <p><button type="button" class="btn" id="dash-move">Get a move code for a new PC</button></p>
      <p class="muted" id="dash-move-line"></p>
    </div>
  </div>
</section>
<noscript><p class="muted">The dashboard needs JavaScript.</p></noscript>
<script src="me.js?v={version()}-{js_hash(DASH_JS)}"></script>
"""
    return page("me.html", "Your Goldfang dashboard", body,
                "Your Goldfang dashboard: your gold, leveling and auctions in WoW Forever, beside everyone else's.").replace(
        '<meta name="description"', '<meta name="robots" content="noindex">\n<meta name="description"', 1)


PRICES_JS = Path(__file__).with_name("prices.js")


def prices() -> str:
    """the public price page (2026-12-21, PRICE_PAGE): every item's region price, filled in the browser"""
    head = "".join(f'<th{" class=" + chr(34) + c + chr(34) if c else ""}>'
                   + (f'<button type="button" data-v="{k}">{t}</button>' if k else t) + "</th>"
                   for k, t, c in (("name", "Item", ""), ("price", "Price", "n"), ("", "Most auction houses", "n pr-wide"),
                                   ("week", "This week", "n"), ("sold", "Sold a day", "n")))
    body = f"""
<section class="doc board prices">
  <h1>Auction house prices</h1>
  <p class="lead">What items go for in WoW Forever, across every Alliance and Horde auction house in the region.</p>
  <div class="tabs" id="pr-region" role="group" aria-label="Region"><button type="button" data-v="us">US</button>
    <button type="button" data-v="eu">EU</button></div>
  <form id="pr-form" class="dash-form" autocomplete="off">
    <input id="pr-find" type="search" maxlength="60" placeholder="Find an item" aria-label="Find an item by name">
  </form>
  <p class="muted"><span id="pr-when"></span> <span id="pr-count"></span></p>
  <p class="lb-note" id="pr-note" role="status">Loading prices...</p>
  <div class="dash-scroll"><table class="lb" id="pr-table" hidden>
    <thead><tr>{head}</tr></thead>
    <tbody id="pr-rows"></tbody>
  </table></div>
  <div class="buttons left"><button type="button" class="btn" id="pr-more" hidden>Show more</button>
    <button type="button" class="btn" id="pr-all" hidden>Show every item</button></div>
  <p class="muted">The price is the middle auction house's, each house's own price being the cheapest 15% of what's
    listed there. "Most auction houses" leaves out the cheapest and the dearest fifth. Sold a day is an average auction house's,
    worked out from listings that disappear before they expire. Your own auction house can differ.</p>
  <p class="muted">Auction house data from Blizzard Entertainment's World of Warcraft API, worked out by Goldfang. Blizzard
    doesn't endorse this page. The prices are free and provided as they are: <a href="privacy.html">privacy</a>.</p>
</section>
<noscript><p class="muted">The prices need JavaScript.</p></noscript>
<script src="prices.js?v={version()}-{js_hash(PRICES_JS)}"></script>
"""
    return page("prices.html", "WoW Forever auction house prices, US and EU", body,
                "What every item goes for at auction in WoW Forever: the region's price, this week's change and how many "
                "sell a day, for US and EU.")


ADMIN_JS = Path(__file__).with_name("admin.js")


def admin() -> str:
    """the admin page (2026-12-11, the owner: "can we add an admin dashboard to the site where I can skim through and click
    accept?"; 2026-12-19, "With the new logon process, would it make sense to have an admin dashboard for some of these
    tasks?"): the regular check on one page (installs, companions in use, downloads, the price feed, reports, errors),
    blocking an install, the leaderboard names, and a log of what was changed. Logged in with Battle.net or as the
    dashboard is; the share server answers only the author's account. Never linked, never in the sitemap"""
    body = f"""
<section class="doc board dashboard admin">
  <h1>Admin</h1>
  <div id="admin-wait"><p class="muted">Loading...</p></div>
  <div id="admin-login" hidden>
    <p>Log in with the Battle.net account your companion signed in with. This page has its own login, separate from
      <a href="me.html">your dashboard</a>'s, and it lasts 4 hours.</p>
    <div class="buttons left"><a class="btn primary" id="admin-bnet" href="#">Log in with Battle.net</a></div>
    <p class="err" id="admin-login-err"></p>
  </div>
  <div id="admin-no" hidden>
    <p>This Battle.net account can't open the admin page. It opens for the one linked in the companion on the author's own
      PC. If that's you, sign in with Battle.net in that companion first, then log in here again.</p>
    <div class="buttons left"><a class="btn primary" id="admin-again" href="#">Log in with Battle.net</a></div>
  </div>
  <div id="admin-main" hidden>
    <div class="dash-bar"><span id="admin-state">You're logged in as Goldfang's author.</span>
      <span><button type="button" class="btn" id="admin-refresh">Refresh</button>
      <button type="button" class="btn" id="admin-out">Log out</button></span></div>
    <p class="err" id="admin-err"></p>
    <nav class="admin-nav"><a href="#a-overview">Overview</a> <a href="#a-prices">Price feed</a>
      <a href="#a-reports">Reports</a> <a href="#a-errors">Errors</a> <a href="#a-installs">Installs</a>
      <a href="#a-names">Names</a> <a href="#a-log">Log</a></nav>

    <h2 id="a-overview">Overview</h2>
    <div class="viz-tiles" id="admin-tiles"></div>
    <h3>Companions in use</h3>
    <p class="muted">Installs that fetched the price feed each day, and how many of them shared in the two days before.</p>
    <div class="dash-scroll"><table class="lb dash" id="admin-feed"></table></div>
    <h3>Downloads from goldfang.gg</h3>
    <div class="dash-scroll"><table class="lb dash" id="admin-dl"></table></div>

    <h2 id="a-prices">Price feed</h2>
    <div id="admin-prices"></div>

    <h2 id="a-reports">Reports</h2>
    <p class="muted">What players sent with Report a problem in the last 30 days, newest first.</p>
    <div id="admin-reports"></div>

    <h2 id="a-errors">Errors</h2>
    <p class="muted">Goldfang's errors players sent in the last 14 days, the most players first.</p>
    <div class="dash-scroll"><table class="lb dash" id="admin-errors"></table></div>

    <h2 id="a-installs">Installs</h2>
    <h3>Newest</h3>
    <div class="dash-scroll"><table class="lb dash" id="admin-newest"></table></div>
    <h3>Blocked</h3>
    <p class="muted">A blocked install and its family are left out of everything shared, and its dashboard sessions end.</p>
    <div id="admin-blocked"></div>
    <form id="admin-block-form" class="dash-form admin-block" autocomplete="off">
      <input id="admin-block-id" maxlength="64" placeholder="Install id (6+ characters)" aria-label="Install id">
      <input id="admin-block-why" maxlength="200" placeholder="Why (a note for yourself)" aria-label="Why">
      <button type="submit" class="btn" id="admin-block-go">Block</button>
    </form>
    <p class="muted" id="admin-block-msg"></p>

    <h2 id="a-names">Leaderboard names</h2>
    <p class="muted">A name shows on the boards only once you approve it. Until then it shows as "A player".</p>
    <p><strong id="admin-count"></strong></p>
    <div id="admin-pending"></div>
    <details class="admin-decided">
      <summary id="admin-decided-count">Already decided</summary>
      <div id="admin-decided"></div>
    </details>

    <h2 id="a-log">Log</h2>
    <p class="muted">What this page changed, newest first.</p>
    <div class="dash-scroll"><table class="lb dash" id="admin-log"></table></div>
  </div>
</section>
<noscript><p class="muted">The admin page needs JavaScript.</p></noscript>
<script src="admin.js?v={version()}-{js_hash(ADMIN_JS)}"></script>
"""
    return page("admin.html", "Goldfang admin", body, "Goldfang admin.").replace(
        '<meta name="description"', '<meta name="robots" content="noindex">\n<meta name="description"', 1)


def names_files(out: Path) -> int:
    """names/quests.json and names/items-<n>.json (4,000 ids a file) for the dashboard: from QuestieDB on this PC (GPLv3,
    credited), the names the share server doesn't keep. How many names"""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from wowgold import questie as Q
    from wowgold.paths import discover
    from wowgold.pipeline import load_config
    cfg = load_config(ROOT)
    addons = str(discover(cfg.get("install_dir"), cfg.get("account")).addons)
    meta = Q._meta(addons)
    quests, items, npcs = {}, {}, {}
    for k in meta:
        if not k.endswith("-S"):
            continue
        parts = k.split("-")
        if len(parts) != 4 or parts[1] not in ("Quest", "Item", "Npc"):
            continue
        r = Q._row(meta, k)
        name = r.get(1) if isinstance(r, dict) else (r[0] if isinstance(r, list) and r else None)
        if isinstance(name, str) and name:
            {"Quest": quests, "Item": items, "Npc": npcs}[parts[1]][int(parts[2])] = name
    d = out / "names"
    d.mkdir(parents=True, exist_ok=True)
    (d / "quests.json").write_text(json.dumps(quests, separators=(",", ":")), encoding="utf-8")
    chunks = {}
    for i, n in items.items():
        chunks.setdefault(i // 4000, {})[i] = n
    for c, part in chunks.items():
        (d / f"items-{c}.json").write_text(json.dumps(part, separators=(",", ":")), encoding="utf-8")
    # (the mobs you've killed, on the dashboard: 4,000 ids a file too)
    chunks = {}
    for i, n in npcs.items():
        chunks.setdefault(i // 4000, {})[i] = n
    for c, part in chunks.items():
        (d / f"npcs-{c}.json").write_text(json.dumps(part, separators=(",", ":")), encoding="utf-8")
    return len(quests) + len(items) + len(npcs)


RANKED_HTML = """
  <h2 id="ranked">Ranked</h2>
  <p class="lead" id="rk-season">Ranked seasons: each day you play half an hour or more is a match.</p>
  <p class="muted">Your day's gold an hour out in the world is set against everyone in your level band that day: the
    top half wins Fang Points, the bottom half loses some, and 100 points is a division. Your first 5 matches of a season
    place you. Tiers, lowest first: Copper, Bronze, Iron, Silver, Gold, Mithril, Thorium and Arcanite, each IV to I; the
    best 25 of each region from Arcanite up are the <strong>Goldfang</strong> list. Same opt-in as the leaderboard.</p>
  <div class="rk-spread" id="rk-spread" aria-label="How many are in each tier"></div>
  <table class="lb">
    <thead><tr><th class="n">#</th><th>Name</th><th class="n">Level</th><th>Rank</th><th class="n">Won</th></tr></thead>
    <tbody id="rk-rows"></tbody>
  </table>
  <p class="lb-note" id="rk-note">No one placed yet.</p>
"""


FINDS_HTML = """
  <h2 id="hoard">First finds</h2>
  <p class="muted">The Hoard is Goldfang's book of treasures worth finding: world drops and recipes mobs drop. These are
    the newest ones a leaderboard player found first in this region, with the same opt-in as the leaderboard.</p>
  <table class="lb">
    <thead><tr><th>Treasure</th><th>Found first by</th><th class="n">When</th><th class="n">Found by</th></tr></thead>
    <tbody id="hf-rows"></tbody>
  </table>
  <p class="lb-note" id="hf-note">No finds yet.</p>
"""


def hoard_names() -> dict:
    """{item: [name, set title]} from HoardData.lua (tools/make_hoard.py), for the First finds part: each set's items
    packed as "id^odds^level^name" joined by ~ (2026-12-12: the packed rows came in after this was written, and the
    page showed "Item 11165")"""
    import re
    out = {}
    for m in re.finditer(r'title = "(.*?)", packed = "(.*?)" [}]', HOARD_DATA.read_text(encoding="utf-8")):
        for row in m.group(2).split("~"):
            f = row.split("^")
            if len(f) >= 4 and f[0].isdigit():
                out[f[0]] = ["^".join(f[3:]), m.group(1)]
    return out


def leaderboard() -> str:
    """the opt-in leaderboards (2026-11-30): filled in the browser from the share server; names put in as text only"""
    def tabs(id_, label, items):
        return (f'<div class="tabs" id="{id_}" role="group" aria-label="{label}">' +
                "".join(f'<button type="button" data-v="{v}">{html.escape(t)}</button>' for v, t in items) + "</div>")
    body = f"""
<section class="doc board">
  <h1>Leaderboard</h1>
  <p class="lead">The leaderboard is opt-in and starts again each week. Only gold earned out in the world counts: quests
    and loot, never trades, mail or the auction house. Names are reviewed before they show.</p>
  <div class="invite" id="lb-invite" hidden>
    <p><strong>This week's board is open, and there's plenty of room at the top.</strong> Turn on the leaderboard in
      Goldfang's settings, and the companion puts your character here with its next update. Your name shows
      once it has been reviewed, and until then you appear as "A player".</p>
    <div class="buttons left"><a class="btn primary" href="download.html#companion">Get the companion</a>
      <a class="btn" href="#how-to-join">How to join</a></div>
  </div>
  {tabs("lb-region", "Region", [("us", "US"), ("eu", "EU")])}
  {tabs("lb-board", "Board", [("earned", "Gold earned"), ("gph", "Gold per hour"), ("streak", "Bounty streak")])}
  {tabs("lb-band", "Level", [("all", "All"), ("1-29", "1-29"), ("30-49", "30-49"), ("50-60", "50-60")])}
  <table class="lb">
    <thead><tr><th class="n">#</th><th>Name</th><th class="n">Level</th><th class="n" id="lb-col">Gold earned</th></tr></thead>
    <tbody id="lb-rows"></tbody>
  </table>
  <p class="lb-note" id="lb-note">No one yet this week.</p>
  <p class="muted"><span id="lb-when"></span> Gold per hour needs 3 hours out in the world. The bounty streak is how
    many days in a row a character has done Goldfang's daily bounty.</p>
  <p class="muted" id="how-to-join">To join, in game on that character: <strong>Details &gt; Settings &gt; Fun and friends &gt; Leaderboard on
    goldfang.gg</strong>, then pick a name (or type <code>/gf board on</code>). The companion
    sends it with each update, and turning it off takes you off at the next one. What's sent:
    <a href="privacy.html#leaderboards-off-unless-you-turn-them-on">privacy</a>.</p>
{RANKED_HTML if RANKED else ""}{FINDS_HTML if HOARD_FINDS and HOARD_DATA.is_file() else ""}</section>
<noscript><p class="muted">The leaderboard needs JavaScript.</p></noscript>
<script src="leaderboard.js?v={version()}"></script>
"""
    return page("leaderboard.html", "Goldfang leaderboard: WoW Forever gold this week", body,
                "This week's opt-in leaderboards for the Goldfang addon in WoW Forever: gold earned out in the world, "
                "gold per hour and bounty streaks.")


def toc(body: str) -> str:
    """an "On this page" box from a page's h2s (2026-12-03: the guide and privacy pages were one long scroll)"""
    heads = re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', body)
    if len(heads) < 4:
        return ""
    items = "".join(f'<li><a href="#{i}">{re.sub(r"<[^>]+>", "", t)}</a></li>' for i, t in heads)
    return f'<nav class="toc" aria-label="On this page"><div class="toc-t caps">On this page</div><ol>{items}</ol></nav>'


def doc(name: str, src: Path, title: str, desc: str) -> str:
    body = markdown(src.read_text(encoding="utf-8"))
    # (the first paragraph under the title reads as the page's lead; the contents box goes under it)
    body = re.sub(r"(</h1>\s*)<p>", r'\1<p class="lead">', body, count=1)
    # (commands are shortcuts: folded under their heading, 2026-12-03)
    m = re.search(r'(<h2 id="commands">.*?</h2>)(.*?)(?=<h2 id=|$)', body, re.S)
    if m:
        rest = m.group(2)
        lead = re.match(r"\s*<aside.*?</aside>", rest, re.S)   # (its note stays in view, above the fold)
        keep, rest = (lead.group(0), rest[lead.end():]) if lead else ("", rest)
        body = (body[:m.start()] + m.group(1) + keep + '<details class="older cmds"><summary>All commands</summary>' + rest
                + "</details>" + body[m.end():])
    box = toc(body)
    if box:
        m = re.search(r'<p class="lead">.*?</p>', body, re.S)
        at = m.end() if m else body.find("</h1>") + 5
        body = body[:at] + box + body[at:]
    return page(name, title, f'<section class="doc">{body}</section>', desc)


# the player-facing changelog (2026-12-15, the website review: changelog.html showed CHANGELOG.md's internal names): the
# addon's own What's new lines, newest first, over the archive of the versions Welcome.lua has dropped since (its window
# shows the newest few, and a fresh install's memory paid for the rest). The technical CHANGELOG.md is linked on GitHub
WELCOME = ROOT / "addon" / "Goldfang" / "Welcome.lua"
NEWS_ARCHIVE = SRC / "whatsnew-older.json"


def whats_new() -> dict:
    """{version: [lines]} from Welcome.lua's ns.WHATS_NEW (read only), with site/whatsnew-older.json under it"""
    out = {}
    if NEWS_ARCHIVE.is_file():
        out.update(json.loads(NEWS_ARCHIVE.read_text(encoding="utf-8"))["versions"])
    text = WELCOME.read_text(encoding="utf-8")
    m = re.search(r"ns\.WHATS_NEW = \{(.*?)\r?\n\}", text, re.S)
    body = re.sub(r"(?m)^\s*--.*$", "", m.group(1)) if m else ""   # (its comments: whole lines only)
    for v, block in re.findall(r'\["([\d.]+)"\]\s*=\s*\{(.*?)\}', body, re.S):
        out[v] = [re.sub(r"\\(.)", r"\1", s) for s in re.findall(r'"((?:[^"\\]|\\.)*)"', block)]
        f = re.search(r"\bfixes\s*=\s*(\d+)", block)   # (a version's fixes, a count: 2026-12-18)
        if f:
            n = int(f.group(1))
            out[v].append(f"{'And ' if out[v] else ''}{n} fix{'es' if n != 1 else ''}")
    return out


def release_dates() -> dict:
    """{version: "YYYY-MM-DD"} from CHANGELOG.md's headings"""
    return dict(re.findall(r"^## ([\d.]+) \((\d{4}-\d{2}-\d{2})\)", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M))


def sentence(line: str) -> str:
    """an in-game line as a sentence on the page: its full stop"""
    line = line.strip()
    return line if line.endswith((".", "!", "?")) else line + "."


def changelog(open_n: int = 8) -> str:
    """What's new, as release cards (2026-12-03's look): the newest open, the rest folded under "Older versions". Only
    versions up to the site's own (a beta's lines wait for Stable)"""
    import calendar
    news, dates, site_v = whats_new(), release_dates(), _vkey(version())
    vers = sorted((v for v in news if _vkey(v) <= site_v), key=_vkey, reverse=True)
    oldest = vers[-1] if vers else None
    # (versions between with no lines of their own: said so, not skipped, so the count of updates adds up)
    quiet = [v for v in dates if oldest and _vkey(oldest) < _vkey(v) <= site_v and v not in news]
    tech = f"{LINKS['github']}/blob/main/CHANGELOG.md"
    cards = []
    for v in sorted(vers + quiet, key=_vkey, reverse=True):
        lines = news.get(v)
        inner = ("<ul>" + "".join(f"<li>{html.escape(sentence(x))}</li>" for x in lines) + "</ul>" if lines else
                 f'<p class="muted">This version has no in-game notes. The <a href="{tech}">technical changelog</a> lists '
                 "what changed.</p>")
        cards.append(f'<article class="rel" id="v{v.replace(".", "-")}"><header><span class="ver">{v}</span>'
                     f'<span class="date">{dates.get(v, "")}</span></header>{inner}</article>')
    older = "".join(cards[open_n:])
    more = (f'<details class="older"><summary>Older versions ({len(cards) - open_n})</summary>{older}</details>'
            if older else "")
    shown = sorted(vers + quiet, key=_vkey, reverse=True)
    month = dates.get(shown[0], "")[:7] if shown else ""
    n_month = sum(1 for v, d in dates.items() if d.startswith(month) and _vkey(v) <= site_v) if month else 0
    pace = (f" Goldfang was updated {n_month} times in {calendar.month_name[int(month[5:])]} {month[:4]}."
            if n_month > 1 else "")
    head = (f"<h1>What's new</h1><p class=\"lead\">What changed in each version of Goldfang, newest first, in the same "
            f"short lines the addon shows in game.{pace}</p>"
            f'<p class="muted">For every detail, including the companion and the website, see the '
            f'<a href="{tech}">technical changelog on GitHub</a>.</p>')
    tail = (f'<p class="muted">Versions before {oldest} are listed in the <a href="{tech}">technical changelog</a>.</p>'
            if oldest else "")
    return page("changelog.html", "What's new in Goldfang, the WoW Forever addon",
                f'<section class="doc changelog">{head}{"".join(cards[:open_n])}{more}{tail}</section>',
                "What's new in each version of Goldfang, the gold and leveling addon for WoW Forever, newest first.")


def bone_logo():
    """The logo recoloured (2026-11-16, the owner's pick "F"): bone-white letters, deep red claw marks with an ember edge,
    and only the two fangs (the tusks under the first and last g) left gold. Made from the original every build, as
    (rgb float array, transparency 0-1): the original's black becomes transparent, so the letters stay solid."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter
    im = Image.open(ROOT / "docs" / "goldfang-logo.png").convert("RGB")
    a = np.asarray(im).astype(np.float32)
    w, h = im.size
    lum = 0.3 * a[..., 0] + 0.55 * a[..., 1] + 0.15 * a[..., 2]
    mx = a.max(axis=2)
    fang = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(fang)
    d.polygon([(60, 702), (110, 690), (165, 694), (172, 716), (148, 750), (132, 800), (127, 912), (112, 912), (86, 840),
               (66, 780)], fill=255)
    d.polygon([(962, 702), (1040, 690), (1100, 708), (1116, 760), (1094, 840), (1040, 905), (1018, 910), (1046, 840),
               (1052, 780), (1030, 735), (985, 716)], fill=255)
    fang = np.asarray(fang.filter(ImageFilter.GaussianBlur(2))).astype(np.float32) / 255
    # letters are thick bright shapes, the claw marks thin: an opening (shrink, then grow back) keeps only the letters
    bright = Image.fromarray(((mx > 60) * 255).astype(np.uint8))
    letters = np.asarray(bright.filter(ImageFilter.MinFilter(13)).filter(ImageFilter.MaxFilter(17))
                         .filter(ImageFilter.GaussianBlur(3))).astype(np.float32) / 255
    lit = np.clip((mx - 9) * 4.5, 0, 255) / 255
    claws = np.clip(lit - letters, 0, 1)

    def ramp(L, stops):
        L = np.clip(L, 0, 255)
        return np.dstack([np.interp(L, [s[0] for s in stops], [s[1][c] for s in stops]) for c in range(3)])
    bone = ramp(lum * 1.08, [(0, (0, 0, 0)), (60, (70, 64, 58)), (140, (176, 168, 156)), (200, (226, 220, 208)),
                             (255, (255, 252, 244))])
    blood = ramp(lum * 1.15, [(0, (0, 0, 0)), (55, (86, 12, 8)), (130, (182, 36, 17)), (200, (236, 98, 38)),
                              (255, (255, 180, 118))])
    cover = letters + claws * (1 - letters)
    rgb = (bone * letters[..., None] + blood * (claws * (1 - letters))[..., None]) / np.maximum(cover, 1e-3)[..., None]
    rgb = rgb * np.clip(letters + claws, 0, 1)[..., None]
    rgb = rgb * (1 - fang[..., None]) + np.clip(a * 1.08, 0, 255) * fang[..., None]
    return rgb, lit


def logos(out: Path) -> None:
    """The site's logos: the bone-and-gold version (bone_logo), transparent, so there's no box and no fade
    (2026-11-16: "the fade fades the letters too much"). The hero has the claw marks; the top bar just the word."""
    import numpy as np
    from PIL import Image
    rgb, lit = bone_logo()
    img = Image.fromarray(np.dstack([np.clip(rgb, 0, 255), lit * 255]).astype(np.uint8), "RGBA")
    img.save(ROOT / "docs" / "goldfang-logo-bone.png")   # full size, transparent: for anywhere else it's wanted
    hero = img.crop((30, 170, 1224, 1020))
    # (640 wide, shown at up to 380: 2026-12-15, the website review, a smaller logo beside a screenshot; it was 1100
    # wide and 298 KB)
    hero.resize((640, round(640 * hero.height / hero.width)), Image.LANCZOS).save(out / "logo-hero.webp", quality=82, method=6)
    mark = img.crop((40, 300, 1220, 930))
    mark.resize((360, round(360 * mark.height / mark.width)), Image.LANCZOS).save(out / "logo-mark.webp", quality=90, method=6)
    Image.open(ROOT / "docs" / "goldfang-icon-bone.png").resize((128, 128), Image.LANCZOS).save(out / "icon.png")
    for name in ("logo-hero.webp", "logo-mark.webp"):
        OUT_FILES[name] = out / name
    shot = SRC / "shots" / HERO_SHOT
    if shot.is_file():   # the hero's screenshot, made light (the PNG is the full-size link)
        im = Image.open(shot).convert("RGB")
        im.resize((900, round(900 * im.height / im.width)), Image.LANCZOS).save(out / "hero-shot.webp", quality=80, method=6)
        OUT_FILES["hero-shot.webp"] = out / "hero-shot.webp"
    share_card(img, out / SHARE_CARD)


def _font(size: int, bold: bool = False):
    """a system font for the share card's words (Segoe UI on Windows, DejaVu elsewhere); None if there's none"""
    from PIL import ImageFont
    names = (["seguisb.ttf", "segoeuib.ttf"] if bold else ["segoeuisl.ttf", "segoeui.ttf"]) + ["DejaVuSans.ttf"]
    for name in names:
        for d in (Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts", Path("/usr/share/fonts/truetype/dejavu")):
            if (d / name).is_file():
                return ImageFont.truetype(str(d / name), size)
    return None


def share_card(logo, path: Path) -> None:
    """The link preview (2026-12-15, the website review: a 630 square under summary_large_image, which Discord shows
    wide): 1200x630, the logo and what Goldfang is on the left, the Gold page on the right, in the site's colors"""
    import numpy as np
    from PIL import Image, ImageDraw
    w, h = SHARE_SIZE
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    glow = np.clip(1 - np.hypot((xx - 0.3 * w) / (0.75 * w), (yy - 1.05 * h) / (0.8 * h)), 0, 1) ** 1.6
    bg = np.dstack([4 + 120 * glow, 3 + 34 * glow, 3 + 14 * glow])
    card = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8), "RGB")
    d = ImageDraw.Draw(card)
    gold, bone, line = (217, 170, 69), (233, 225, 211), (60, 55, 48)
    d.rectangle((18, 18, w - 19, h - 19), outline=line)
    for x0, y0, sx, sy in ((18, 18, 1, 1), (w - 19, h - 19, -1, -1)):   # the gold corner ticks
        d.line((x0, y0, x0 + 26 * sx, y0), fill=gold, width=2)
        d.line((x0, y0, x0 + 0, y0 + 26 * sy), fill=gold, width=2)
    mark = logo.crop((30, 170, 1224, 1020))
    mark = mark.resize((420, round(420 * mark.height / mark.width)), Image.LANCZOS)
    card.paste(mark, (64, 62), mark)
    small, big = _font(19, bold=True), _font(44)
    if small and big:
        y = 62 + mark.height + 28
        x = 66
        for ch in "GOLDFANG.GG":   # (spaced capitals, as the site's)
            d.text((x, y), ch, font=small, fill=gold)
            x += small.getlength(ch) + 7
        for i, words in enumerate(("The gold and leveling", "addon for WoW Forever")):
            d.text((62, y + 40 + i * 56), words, font=big, fill=bone)
    shot = SRC / "shots" / HERO_SHOT
    if shot.is_file():
        im = Image.open(shot).convert("RGB")
        bw = w - 60 - 600
        im = im.resize((bw, round(bw * im.height / im.width)), Image.LANCZOS)
        im = im.crop((0, 0, bw, min(im.height, h - 120)))
        box = (600, (h - im.height) // 2, 600 + bw, (h - im.height) // 2 + im.height)
        card.paste(im, box[:2])
        d.rectangle((box[0] - 1, box[1] - 1, box[2], box[3]), outline=line)
        d.line((box[0] - 1, box[1] - 1, box[0] + 18, box[1] - 1), fill=gold, width=2)
        d.line((box[0] - 1, box[1] - 1, box[0] - 1, box[1] + 18), fill=gold, width=2)
    card.save(path, quality=86, optimize=True, progressive=True)


def build(out: Path = OUT) -> Path:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    shutil.copy2(SRC / "style.css", out / "style.css")
    logos(out)
    if (SRC / "shots").is_dir():
        shutil.copytree(SRC / "shots", out / "shots")
    if (SRC / "store").is_dir():   # the store pages' banner and pictures (dist/store-images/make_slides.py, 2026-12-10)
        shutil.copytree(SRC / "store", out / "store")
    pages = {
        "index.html": home(),
        "download.html": download() if DOWNLOADS else coming_soon(),
        # (titles and descriptions with the words players search for: 2026-12-15, the website review)
        "guide.html": doc("guide.html", ROOT / "docs" / "player-guide.md",
                          "Goldfang guide: making gold and leveling in WoW Forever",
                          "How to install and use Goldfang, the WoW Forever addon: making gold, the leveling guide, "
                          "the auction house panel, what's where on screen, and the companion."),
        "privacy.html": doc("privacy.html", ROOT / "PRIVACY.md", "Goldfang privacy: what the WoW Forever addon records",
                            "What the Goldfang addon for WoW Forever and its companion record, and what sharing sends "
                            "(only if you turn it on)."),
        "changelog.html": changelog(),
        # (2026-12-04, the owner: "credits.md doesn't link": the guide's last line, and the footer; the one page that
        # names other addons, as CREDITS.md is the one file that may)
        "credits.html": doc("credits.html", ROOT / "CREDITS.md", "Goldfang credits",
                            "Where the data in Goldfang, the WoW Forever addon, comes from, and the licenses it's under."),
    }
    if LEADERBOARD:
        pages["leaderboard.html"] = leaderboard()
        # (its own file, not inline: the site's CSP allows no inline script; 2026-11-30, the page stayed "No one yet"
        # because the browser blocked it)
        (out / "leaderboard.js").write_text(LEADERBOARD_JS % {"api": json.dumps(BOARD_API), "invite": BOARD_INVITE_UNDER},
                                            encoding="utf-8")
        if HOARD_FINDS and HOARD_DATA.is_file():
            (out / "hoard-items.json").write_text(json.dumps(hoard_names(), separators=(",", ":")), encoding="utf-8")
    if PRICE_PAGE:   # (its names are the dashboard's: names_files)
        pages["prices.html"] = prices()
        (out / "prices.js").write_text(PRICES_JS.read_text(encoding="utf-8").replace("__GOLDFANG_API__", json.dumps(BOARD_API)),
                                       encoding="utf-8")
        if not DASHBOARD:
            names_files(out)
    if DASHBOARD:   # (in the nav once DASHBOARD_LINKED; never in the sitemap or search: a login page)
        (out / "me.html").write_text(dashboard() if GITHUB_PUBLIC else unlink_github(dashboard()), encoding="utf-8")
        (out / "me.js").write_text(DASH_JS.read_text(encoding="utf-8").replace("__GOLDFANG_API__", json.dumps(BOARD_API)),
                                   encoding="utf-8")
        names_files(out)
        (out / "admin.html").write_text(admin() if GITHUB_PUBLIC else unlink_github(admin()), encoding="utf-8")
        (out / "admin.js").write_text(ADMIN_JS.read_text(encoding="utf-8").replace("__GOLDFANG_API__", json.dumps(BOARD_API)),
                                      encoding="utf-8")
        if (SRC / "maps").is_dir():   # (the zone maps its map of where you've walked is drawn on: tools/zone_maps.py)
            shutil.copytree(SRC / "maps", out / "maps")
    for name, text in pages.items():
        (out / name).write_text(text if GITHUB_PUBLIC else unlink_github(text), encoding="utf-8")
    # (for search engines; 2026-11-30, before the launch's advertising)
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n",
                                    encoding="utf-8")
    urls = "".join(f"  <url><loc>{SITE}/{'' if n == 'index.html' else n}</loc></url>\n" for n in pages)
    (out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                                     f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n',
                                     encoding="utf-8")
    return out


if __name__ == "__main__":
    print(build(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT))
