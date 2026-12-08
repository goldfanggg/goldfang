"""Tests use auction house 114 (the fixtures' house): in production it comes from data/house.json or detection."""
import pytest

from wowgold import analytics as A


@pytest.fixture(autouse=True)
def _house(monkeypatch):
    monkeypatch.setattr(A, "HOUSE_ID", 114)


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
