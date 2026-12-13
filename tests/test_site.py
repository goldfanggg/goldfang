"""The home page (tools/build_site.py): built from the docs, no other addon named (the owner's rule), links right."""
import re

from tools import build_site as S


def test_the_site_builds_says_nothing_of_other_addons_and_links_this_version(tmp_path):
    out = S.build(tmp_path / "site")
    pages = {p.name: p.read_text(encoding="utf-8") for p in out.glob("*.html")}
    assert set(pages) == {"index.html", "download.html", "guide.html", "privacy.html", "changelog.html", "credits.html"} | (
        {"leaderboard.html"} if S.LEADERBOARD else set()) | ({"me.html", "admin.html"} if S.DASHBOARD else set())
    if S.DASHBOARD:   # (2026-12-11: the admin page, never linked or listed)
        assert 'name="robots" content="noindex"' in pages["admin.html"] and "admin.html" not in (out / "sitemap.xml").read_text()
        assert not any('href="admin.html"' in t for n, t in pages.items())
    if S.DASHBOARD and not S.DASHBOARD_LINKED:   # (2026-12-02: built, reached from the companion, not listed anywhere)
        assert 'name="robots" content="noindex"' in pages["me.html"] and "me.html" not in (out / "sitemap.xml").read_text()
        assert not any('href="me.html"' in t for n, t in pages.items() if n != "me.html")
    if S.DASHBOARD:   # (2026-12-03, charts: me.js from tools/dashboard.js with the server's address, the zone maps beside it)
        js = (out / "me.js").read_text(encoding="utf-8")
        assert "__GOLDFANG_API__" not in js and f"var API = {S.json.dumps(S.BOARD_API)};" in js
        assert ".innerHTML" not in js and "setAttribute(\"style\"" not in js    # (text only; no inline styles: the CSP)
        assert (out / "maps" / "index.json").is_file() and (out / "maps" / "1413.png").is_file()
    names = re.compile(r"\b(TSM|TradeSkillMaster|Questie|Auctionator|Zygor|RestedXP|Syndicator|DataStore|SkillUp\w*)\b", re.I)
    for name, text in pages.items():
        if name != "credits.html":   # (the credits name their sources: the one page that may, as CREDITS.md)
            assert not names.search(re.sub(r"<[^>]+>", " ", text)), name
    assert 'href="credits.html"' in pages["guide.html"] and 'href="credits.html"' in pages["index.html"]
    v = S.version()
    if S.DOWNLOADS:
        assert f'href="downloads/Goldfang-{v}.zip"' in pages["download.html"]
        assert f'href="downloads/GoldfangCompanionSetup-{v}.exe"' in pages["download.html"]
    else:   # (2026-11-28, the beta with testers: no downloads, the Discord instead)
        assert ".zip" not in pages["download.html"] and "discord.gg/" in pages["download.html"]
    if not S.GITHUB_PUBLIC:   # (the repository is private: no link to it on any page)
        for name, text in pages.items():
            assert 'href="https://github.com/goldfanggg' not in text, name
    assert "<table>" in pages["privacy.html"] and 'id="the-leveling-guide"' in pages["guide.html"]
    assert (out / "logo-hero.webp").is_file() and (out / "logo-mark.webp").is_file() and (out / "style.css").is_file()


def test_markdown_subset():
    h = S.markdown("# T\n\nA **b** `c<d>` [p](PRIVACY.md)\n\n- one\n  two\n- three\n\n| a | b |\n|---|---|\n| 1 | 2 |\n")
    assert '<h1 id="t">T</h1>' in h and "<strong>b</strong>" in h and "<code>c&lt;d&gt;</code>" in h
    assert '<a href="privacy.html">p</a>' in h and "<li>one two</li>" in h and "<td>1</td>" in h


def test_no_page_has_an_inline_script(tmp_path):
    # (the site's CSP allows no inline script: the leaderboard's was blocked and the page said "No one yet" for good;
    # 2026-11-30)
    import re
    from tools import build_site
    out = build_site.build(tmp_path / "site")
    for page in out.glob("*.html"):
        text = page.read_text(encoding="utf-8")
        assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", text), page.name
        assert " on" + "click=" not in text and "javascript:" not in text, page.name
    if (out / "leaderboard.html").exists():
        assert (out / "leaderboard.js").exists()


def test_a_link_in_the_docs_cant_break_out_of_its_address():
    # 2026-12-02, the security review: a bare URL with a quote in it closed its href (an onmouseover, a style overlay);
    # and & in a [text](url) link came out as &amp;amp;
    out = S.markdown('see https://a.com/"onmouseover="alert(1) ok')
    assert 'href="https://a.com/&quot;onmouseover=&quot;alert(1"' in out and '"onmouseover="' not in out
    assert 'href="https://a.com/?a=1&amp;b=2"' in S.markdown("[x](https://a.com/?a=1&b=2)")
    assert '<a href="https://goldfang.gg/me.html">' in S.markdown("at https://goldfang.gg/me.html, then")


def test_first_finds_names_every_hoard_item():
    # (2026-12-12: HoardData.lua's packed rows came in after the parser, which then found none: "Item 11165" on the page)
    names = S.hoard_names()
    assert len(names) > 500 and names["11165"] == ["Formula: Enchant Weapon - Lesser Elemental Slayer",
                                                   "Enchanting recipes in the wild"]


def test_the_site_offers_the_version_it_is_told_and_hides_later_changelog_entries(monkeypatch):
    # (2026-12-12: a deploy after a beta-only publish offered everyone the beta; deploy_site now sets the Stable one)
    monkeypatch.setenv("GF_SITE_VERSION", "0.29.69")
    assert S.version() == "0.29.69"
    vers = re.findall(r'class="ver">([^<]+)', S.changelog())
    assert vers[0] == "0.29.69" and all(S._vkey(v) <= S._vkey("0.29.69") for v in vers)
