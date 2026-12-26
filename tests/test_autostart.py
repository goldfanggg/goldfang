"""Start with Windows: the shortcut is made for every user folder (2026-12-22, the product review: with a name outside
the PC's code page, or a curly apostrophe, no shortcut was made and nothing said so)."""
import ctypes
import os
import sys
import threading

import pytest

from wowgold import companion as C

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows shortcuts")


@pytest.mark.parametrize("name", ["Plain", "O'Brien", "O\u2019Brien", "Zo\u00eb", "\u0141ukasz", "\u65e5\u672c", "Tarn \U0001f600"])
def test_the_startup_shortcut_points_at_the_companion(tmp_path, monkeypatch, name):
    home = tmp_path / name
    roaming, exe = home / "Roaming", home / "Goldfang.exe"
    (roaming / "Microsoft/Windows/Start Menu/Programs/Startup").mkdir(parents=True)
    exe.write_bytes(b"MZ")
    monkeypatch.setenv("APPDATA", str(roaming))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    lnk = C.autostart(True)
    assert C.startup_on()
    raw = lnk.read_bytes()
    assert str(exe).encode("utf-16-le") in raw or str(exe).encode("mbcs") in raw   # (its Unicode part only where needed)
    assert "--tray".encode("utf-16-le") in raw
    C.autostart(False)
    assert not C.startup_on()


def test_it_works_from_a_thread_with_com_set_up_another_way_and_says_when_it_cant(tmp_path):
    got = []

    def run():
        ctypes.windll.ole32.CoInitializeEx(None, 0)   # (free threaded, as a window's thread may be)
        for folder in (tmp_path, tmp_path / "gone"):
            try:
                C.make_shortcut(folder / "a.lnk", tmp_path / "a.exe")
                got.append("made")
            except OSError:
                got.append("said")
        ctypes.windll.ole32.CoUninitialize()
    t = threading.Thread(target=run)
    t.start()
    t.join(30)
    assert got == ["made", "said"] and (tmp_path / "a.lnk").exists()
