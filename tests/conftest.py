"""Tests use auction house 114 (the fixtures' house): in production it comes from data/house.json or detection."""
import pytest

from wowgold import analytics as A


@pytest.fixture(autouse=True)
def _house(monkeypatch):
    monkeypatch.setattr(A, "HOUSE_ID", 114)


@pytest.fixture(autouse=True)
def _any_install_id(monkeypatch, request):
    """the tests' installs have readable ids ("tarnpc1"); a companion's are 24 of 0-9a-f, which the server asks of a new
    one (server.app.INSTALL_RE): the tests marked real_ids check that"""
    if not request.node.get_closest_marker("real_ids"):
        import re

        from server import app
        monkeypatch.setattr(app, "INSTALL_RE", re.compile("[0-9A-Za-z]{1,64}"))


@pytest.fixture(autouse=True)
def _no_bundled_recipes(monkeypatch, request):
    """a test's made-up AddOns folder without SkillUpForever means no recipe data, as before the companion carried its
    own copy (skillup.USE_BUNDLED), unless the test asks for it (@pytest.mark.bundled)"""
    from wowgold import skillup

    def clear():
        skillup.load.cache_clear()
        if hasattr(A._skillup, "cache_clear"):
            A._skillup.cache_clear()
    clear()
    if not request.node.get_closest_marker("bundled"):
        monkeypatch.setattr(skillup, "USE_BUNDLED", False)
    yield
    clear()


@pytest.fixture(autouse=True)
def _no_terrain(monkeypatch, request):
    """the tests' made-up zones (400, 17) are real ones in the walk ratios (Thousand Needles, the Barrens): the straight
    line, as before, unless a test asks for the terrain (@pytest.mark.terrain)"""
    if request.node.get_closest_marker("terrain"):
        return
    from wowgold import walkratio as WR
    monkeypatch.setattr(WR, "_D", None)


def pytest_terminal_summary(terminalreporter):
    """the dry runs' memory after login (test_dryrun's show_memory()), so the live data's growth shows on every run, not only
    when a loose limit fails (2026-12-05)"""
    rows = [(rep.nodeid.split("::", 1)[-1], v) for key in ("passed", "failed")
            for rep in terminalreporter.stats.get(key, []) if getattr(rep, "when", "call") == "call"
            for k, v in getattr(rep, "user_properties", []) if k == "memory"]
    if rows:
        terminalreporter.section("dry run memory")
        for name, v in rows:
            terminalreporter.write_line(f"{v}  {name}")


def pytest_configure(config):
    config.addinivalue_line("markers", "terrain: uses the real walk ratios (wowgold.walkratio)")
    config.addinivalue_line("markers", "real_ids: a new install's id must be as a companion makes it (server.app.INSTALL_RE)")
    config.addinivalue_line("markers", "bundled: reads the companion's own recipe data (skillup.USE_BUNDLED)")
