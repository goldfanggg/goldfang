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


def pytest_configure(config):
    config.addinivalue_line("markers", "terrain: uses the real walk ratios (wowgold.walkratio)")
