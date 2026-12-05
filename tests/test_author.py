"""The published author is "Vzi" (2026-11-15, the owner's choice); a renaming pass once turned it into a character name."""
from pathlib import Path

from wowgold.release import AUTHORS

ROOT = Path(__file__).resolve().parent.parent


def test_toc_author_is_the_published_name():
    toc = (ROOT / "addon" / "Goldfang" / "Goldfang.toc").read_text(encoding="utf-8")
    assert f"## Author: {AUTHORS[0]}" in toc.splitlines()


def test_install_removes_files_a_new_version_dropped(tmp_path, monkeypatch):
    from wowgold import addon as AD
    dst = tmp_path / "Goldfang"
    dst.mkdir()
    (dst / "TSM.lua").write_text("-- from 0.21", encoding="utf-8")       # dropped in 0.22.0
    (dst / "Data.lua").write_text("-- generated", encoding="utf-8")      # the companion's: kept
    monkeypatch.setattr(AD, "addon_dir", lambda cfg: dst)
    AD.install(ROOT, {})
    assert not (dst / "TSM.lua").exists()
    assert (dst / "Data.lua").read_text(encoding="utf-8") == "-- generated" and (dst / "Core.lua").exists()


def test_install_moves_the_guide_into_its_own_folder(tmp_path, monkeypatch):
    # 2026-11-29, the split: a 0.26 install had the guide's files and Bindings.xml in Goldfang's folder
    from wowgold import addon as AD
    dst = tmp_path / "Goldfang"
    dst.mkdir()
    for f in ("Guide.lua", "Arrow.lua", "Bindings.xml"):
        (dst / f).write_text("-- 0.26", encoding="utf-8")
    (dst / "Quests.lua").write_text("-- generated", encoding="utf-8")
    monkeypatch.setattr(AD, "addon_dir", lambda cfg: dst)
    AD.install(ROOT, {})
    assert not (dst / "Guide.lua").exists() and not (dst / "Bindings.xml").exists() and (dst / "Common.lua").exists()
    assert (dst / "Quests.lua").read_text(encoding="utf-8") == "-- generated"
    g = tmp_path / "Goldfang_Guide"
    assert (g / "Goldfang_Guide.toc").exists() and (g / "Guide.lua").exists() and (g / "Bindings.xml").exists()
    assert "-- 0.26" not in (g / "Guide.lua").read_text(encoding="utf-8")



def test_install_copies_only_what_each_toc_lists_so_leftovers_in_the_companion_never_reach_the_game(tmp_path, monkeypatch):
    # (2026-12-01, the play session: the companion's own folder kept a 0.26 Arrow.lua and Bindings.xml in its copy of
    # Goldfang's folder, and install carried them into the game: the guide's key bindings were set twice)
    import shutil
    from wowgold import addon as AD
    src = tmp_path / "bundle"
    shutil.copytree(ROOT / "addon" / "Goldfang", src / "addon" / "Goldfang")
    shutil.copytree(ROOT / "addon" / "Goldfang_Guide", src / "addon" / "Goldfang_Guide")
    for f in ("Arrow.lua", "Bindings.xml"):
        (src / "addon" / "Goldfang" / f).write_text("-- 0.26 leftover", encoding="utf-8")
    (src / "addon" / "Goldfang_Guide" / "Old.lua").write_text("-- leftover", encoding="utf-8")
    dst = tmp_path / "AddOns" / "Goldfang"
    dst.mkdir(parents=True)
    (dst / "Bindings.xml").write_text("-- 0.26", encoding="utf-8")
    monkeypatch.setattr(AD, "addon_dir", lambda cfg: dst)
    AD.install(src, {})
    assert not (dst / "Arrow.lua").exists() and not (dst / "Bindings.xml").exists() and (dst / "Core.lua").exists()
    g = dst.parent / "Goldfang_Guide"
    assert (g / "Bindings.xml").exists() and (g / "Arrow.lua").exists() and not (g / "Old.lua").exists()
    assert {"Goldfang.toc", "Core.lua"} <= AD.toc_files(ROOT / "addon" / "Goldfang", "Goldfang.toc")


def test_next_box_minimises_and_closes():
    # 2026-11-16 in game: "this mini thing has no way to be minimized or turned off?"
    from tests.test_settings import boot
    L, ns = boot()
    ns.FoldNext()                                                     # (boot opened Settings: back to the Next box)
    f = L.globals().GoldfangTracker
    full = f.GetHeight(f)
    L.execute("GoldfangDB.settings.trackerCollapsed = true")
    ns.RefreshTracker()
    assert f.GetHeight(f) < full and f.IsShown(f)                     # just the title bar
    L.execute("SlashCmdList.GOLDFANG('next')")
    assert L.globals().GoldfangDB.settings.questTracker is False and not f.IsShown(f)
    L.execute("SlashCmdList.GOLDFANG('next')")
    assert f.IsShown(f) and L.globals().GoldfangDB.settings.trackerCollapsed is None
