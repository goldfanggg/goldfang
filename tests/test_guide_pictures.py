"""The player guide's screenshots (the 2026-12-08 review: its links resolved nowhere): from docs/ they find
site/shots, on the site they're the site's own, and the addon package's README carries none."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PIC = re.compile(r"(?m)^!\[[^\]]*\]\(([^)\s]+)\)")


def test_every_picture_in_the_guide_is_there_from_docs():
    guide = (ROOT / "docs" / "player-guide.md").read_text(encoding="utf-8")
    pics = PIC.findall(guide)
    assert pics
    for p in pics:
        assert (ROOT / "docs" / p).resolve().is_file(), p


def test_the_package_readme_has_the_guide_without_its_pictures():
    from wowgold.release import package_readme
    text = package_readme(ROOT)
    assert not PIC.search(text) and "](../site/" not in text
    assert text.startswith((ROOT / "docs" / "player-guide.md").read_text(encoding="utf-8")[:40])
