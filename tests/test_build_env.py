"""Releases built from the locked packages (2026-12-20, the security review's M3: published installers were built from
this PC's own Python), a login link to another account asked first (L7), and a new key for a PC whose files may have
been copied (L3). Fictional data only; nothing here reaches the live server."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_env", ROOT / "tools" / "build_env.py")
BE = importlib.util.module_from_spec(spec)
spec.loader.exec_module(BE)


def test_anything_not_locked_is_a_problem():
    want = {"pandas": "2.3.3", "numpy": "2.3.4"}
    assert BE.problems({"pandas": "2.3.3", "numpy": "2.3.4", "pip": "25.1"}, want) == []
    bad = BE.problems({"pandas": "2.3.2", "requests": "2.0", "pip": "25.1"}, want)
    assert bad == ["numpy 2.3.4 isn't installed", "pandas 2.3.2 installed, 2.3.3 locked", "requests 2.0 isn't in the lock"]
    assert BE.problems({"pandas": "2.3.3", "numpy": "2.3.4", "requests": "2.0"}, want, extras_ok=True) == []   # (the build server)


def test_the_lock_names_every_build_package():
    pins = BE.pins()
    assert {"pyinstaller", "pywebview", "cryptography", "lupa", "pandas"} <= set(pins) and "pytest" not in pins


def test_publishing_needs_a_build_from_the_lock(tmp_path, monkeypatch):
    note = tmp_path / "build-env-1.0.json"
    assert "missing" in BE.built_locked(note)
    monkeypatch.setattr(BE, "inside", lambda: True)
    BE.note(note)
    assert BE.built_locked(note) == ""
    note.write_text(json.dumps({**json.loads(note.read_text()), "lock": "0" * 64}))
    assert "changed" in BE.built_locked(note)
    monkeypatch.setattr(BE, "inside", lambda: False)
    BE.note(note)
    assert "outside" in BE.built_locked(note)
    src = (ROOT / "tools" / "publish_companion.py").read_text(encoding="utf-8")
    assert "build_env.built_locked(" in src
    assert "locked(ci, argv)" in (ROOT / "tools" / "build_companion.py").read_text(encoding="utf-8")


def test_a_link_to_another_account_is_asked_first():
    js = (ROOT / "tools" / "dashboard.js").read_text(encoding="utf-8")
    assert "function linkLogin(code)" in js and "linkLogin(m[1])" in js and "login({code: m[1]})" not in js
    assert "different Goldfang account" in js
    site = (ROOT / "tools" / "build_site.py").read_text(encoding="utf-8")
    assert 'id="dash-swap"' in site and 'id="dash-swap-stay"' in site and 'id="dash-swap-go"' in site


def test_a_new_key_for_this_pc(tmp_path, monkeypatch):
    from wowgold import companion as C
    from wowgold import share as S
    api = C.Api(tmp_path, C.Tray(tmp_path))
    calls = []
    monkeypatch.setattr(S, "rotate_token", lambda root=None, server=None: calls.append(root))
    r = api.new_key()
    assert r["ok"] and calls == [tmp_path] and "new key" in r["msg"]

    def fail(root=None, server=None):
        raise OSError("offline")
    monkeypatch.setattr(S, "rotate_token", fail)
    r = api.new_key()
    assert not r["ok"] and "nothing changed" in r["msg"] and "OSError" not in r["msg"]
    page = (ROOT / "wowgold" / "ui" / "app.html").read_text(encoding="utf-8")
    assert 'id="newkey"' in page and "api().new_key()" in page
