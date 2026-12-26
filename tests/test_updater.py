"""The companion's own updates (wowgold.updater, 2026-11-28): only a manifest signed with the owner's key, naming a
file on goldfang.gg whose SHA-256 matches, is ever installed."""
import base64
import hashlib
import io
import json

import pytest

pytest.importorskip("cryptography")
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

from wowgold import updater as U  # noqa: E402

KEY = Ed25519PrivateKey.generate()
PUB = base64.b64encode(KEY.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
FILE = b"MZ the installer"


def signed(**kw):
    import time
    m = dict({"version": "0.25.0", "url": "https://goldfang.gg/beta/x/GoldfangCompanionSetup-0.25.0.exe",
              "sha256": hashlib.sha256(FILE).hexdigest(), "size": len(FILE), "notes": "",
              "issued": int(time.time()), "expires": int(time.time()) + U.MANIFEST_DAYS * 86400}, **kw)
    m = {k: v for k, v in m.items() if v is not None}
    m["sig"] = base64.b64encode(KEY.sign(U.canonical(m))).decode()
    return m


def fetcher(m, file=FILE):
    return lambda url, timeout=60: json.dumps(m).encode() if url.endswith(".json") else file


URL = "https://goldfang.gg/beta/x/latest.json"


def test_a_newer_signed_version_is_offered():
    m = U.check("0.24.0", URL, fetcher(signed()), PUB)
    assert m and m["version"] == "0.25.0"
    assert U.check("0.25.0", URL, fetcher(signed()), PUB) is None        # (that one's installed)
    assert U.check("0.26.0", URL, fetcher(signed()), PUB) is None        # (never backwards)


def test_tampering_or_another_key_is_refused():
    m = signed()
    m["url"] = "https://goldfang.gg/beta/x/evil.exe"                     # (changed after signing)
    with pytest.raises(ValueError, match="signed"):
        U.check("0.24.0", URL, fetcher(m), PUB)
    other = base64.b64encode(Ed25519PrivateKey.generate().public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    with pytest.raises(ValueError, match="signed"):
        U.check("0.24.0", URL, fetcher(signed()), other)
    unsigned = signed()
    del unsigned["sig"]
    with pytest.raises(ValueError):
        U.check("0.24.0", URL, fetcher(unsigned), PUB)


def test_only_goldfangs_own_host_over_https():
    with pytest.raises(ValueError, match="malformed"):
        U.check("0.24.0", URL, fetcher(signed(url="https://evil.example/GoldfangCompanionSetup.exe")), PUB)
    with pytest.raises(ValueError, match="malformed"):
        U.check("0.24.0", URL, fetcher(signed(url="http://goldfang.gg/x.exe")), PUB)
    assert U.check("0.24.0", "https://evil.example/latest.json", fetcher(signed()), PUB) is None


def test_the_download_must_be_the_signed_file(tmp_path):
    m = signed()
    p = U.download(m, tmp_path, fetcher(m))
    assert p.read_bytes() == FILE and p.name == "GoldfangCompanionSetup-0.25.0.exe"
    with pytest.raises(ValueError, match="fingerprint"):
        U.download(signed(size=len(b"MZ something else!")), tmp_path, fetcher(m, b"MZ something else!"))
    with pytest.raises(ValueError, match="size"):
        U.download(m, tmp_path, fetcher(m, FILE + b"x"))


def test_the_installer_runs_silently():
    got = []
    U.install(__import__("pathlib").Path("C:/x/GoldfangCompanionSetup-0.25.0.exe"), popen=lambda cmd, **kw: got.append(cmd))
    assert got[0][1:] == ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", "/NOCANCEL"]


def test_versions_compare_as_numbers():
    assert U.newer("0.24.10", "0.24.9") and U.newer("0.25.0", "0.24.99") and not U.newer("0.24.0", "0.24.0")
    assert U.newer("1.0", "0.99.9")


def test_the_trusted_key_is_the_owners():
    # (the key in the program; tools/publish_companion.py refuses to sign with any other)
    assert len(base64.b64decode(U.PUBLIC_KEY)) == 32


def test_the_addon_only_moves_forward(tmp_path, monkeypatch):
    from wowgold import companion as C
    monkeypatch.setenv("WOWGOLD_HOME", str(tmp_path))
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "companion.json").write_text("{}")
    addons = tmp_path / "AddOns" / "Goldfang"
    addons.mkdir(parents=True)
    installed = []
    import wowgold.addon as A
    monkeypatch.setattr(A, "addon_dir", lambda cfg: addons)
    monkeypatch.setattr(A, "install", lambda root, cfg: installed.append(1) or addons)
    t = C.Tray(tmp_path)
    t.notify = lambda *a: None
    monkeypatch.setattr(C, "_version", lambda: "0.25.0")
    (addons / "Goldfang.toc").write_text("## Version: 0.26.0\n")       # (the owner's own newer copy)
    t.sync_addon()
    assert installed == []
    (addons / "Goldfang.toc").write_text("## Version: 0.24.0\n")
    t.sync_addon()
    assert installed == [1]


def test_the_shipped_quest_data_is_put_in_again_when_it_isnt_this_releases(tmp_path, monkeypatch):
    # 2026-12-03: the old companion's last hourly run wrote its data seconds before the update replaced it; the new one,
    # the addon already at its version, left it (the old dungeon guides for up to an hour). Since 2026-12-07 the game falls
    # back on the addon's shipped quest data (QuestsShipped.lua) when the companion's is older, so that's what's checked:
    # the release's this companion carries, else installed again (never over a newer addon)
    from wowgold import companion as C
    from wowgold import paths as P
    monkeypatch.setenv("WOWGOLD_HOME", str(tmp_path))
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "companion.json").write_text("{}")
    res = tmp_path / "res"
    (res / "release").mkdir(parents=True)
    (res / "release" / "Quests.lua").write_text("-- Generated\n-- written by Goldfang 0.29.21\nlocal _, ns = ...\n")
    monkeypatch.setattr(P, "resource_root", lambda: res)
    addons = tmp_path / "AddOns" / "Goldfang"
    addons.mkdir(parents=True)
    installed = []
    import wowgold.addon as A
    monkeypatch.setattr(A, "addon_dir", lambda cfg: addons)
    monkeypatch.setattr(A, "install", lambda root, cfg: installed.append(1) or addons)
    t = C.Tray(tmp_path)
    t.notify = lambda *a: None
    monkeypatch.setattr(C, "_version", lambda: "0.29.21")
    (addons / "Goldfang.toc").write_text("## Version: 0.29.21\n")
    shipped = addons / "QuestsShipped.lua"
    shipped.write_text("-- Goldfang's own\n-- it\n-- written by Goldfang 0.29.21\nlocal _, ns = ...\n")
    t.sync_addon()
    assert installed == []                                              # this release's: left
    shipped.write_text("-- Goldfang's own\n-- it\n-- written by Goldfang 0.29.20\nlocal _, ns = ...\n")
    t.sync_addon()
    assert installed == [1]                                             # another's: put in again
    shipped.unlink()
    t.sync_addon()
    assert installed == [1, 1]                                          # none (an install from before): put in
    (addons / "Goldfang.toc").write_text("## Version: 0.30.0\n")         # a newer addon (CurseForge's): never replaced
    t.sync_addon()
    assert installed == [1, 1]
    monkeypatch.setattr(P, "resource_root", lambda: tmp_path / "none")    # (run from source: no release carried)
    (addons / "Goldfang.toc").write_text("## Version: 0.29.21\n")
    t.sync_addon()
    assert installed == [1, 1]


def test_a_manifest_signed_with_a_backup_key_is_trusted_once_its_listed(monkeypatch):
    # 2026-11-29: a spare key kept off the PC, so losing the main one doesn't strand installed companions
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    k = Ed25519PrivateKey.generate()
    pub = base64.b64encode(k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    m = {"version": "9.9.9", "url": "https://goldfang.gg/x.exe", "sha256": "0", "size": 1, "notes": ""}
    m["sig"] = base64.b64encode(k.sign(U.canonical(m))).decode()
    assert not U.verify(m)
    monkeypatch.setattr(U, "BACKUP_KEYS", (pub,))
    assert U.verify(m)
    assert not U.verify(dict(m, version="9.9.10"))                     # (changed after signing: no)


def test_a_manifest_past_its_expiry_or_without_one_is_refused():
    # (2026-12-01, the second security pass: an old signed manifest served for ever would stop updates)
    import time
    now = int(time.time())
    assert U.check("0.24.0", URL, fetcher(signed()), PUB)["version"] == "0.25.0"
    with pytest.raises(ValueError, match="expired"):
        U.check("0.24.0", URL, fetcher(signed(expires=now - 3 * 86400)), PUB)
    assert U.check("0.24.0", URL, fetcher(signed(expires=now - 86400)), PUB)    # (a clock a day out: still fine)
    with pytest.raises(ValueError, match="no expiry"):
        U.check("0.24.0", URL, fetcher(signed(issued=None, expires=None)), PUB)
    with pytest.raises(ValueError, match="no expiry"):
        U.check("0.24.0", URL, fetcher(signed(expires="2099-01-01")), PUB)
    # an older version's manifest still says nothing new, expired or not checked first: refused only if expired
    with pytest.raises(ValueError, match="expired"):
        U.check("0.25.0", URL, fetcher(signed(expires=now - 10 * 86400)), PUB)


def test_the_publish_tool_stamps_and_signs_the_expiry(tmp_path):
    import importlib.util
    import sys
    from pathlib import Path
    tool = Path(U.__file__).parents[1] / "tools" / "publish_companion.py"
    if not tool.is_file():
        pytest.skip("the publish tool is the owner's only (not in the public repo)")
    spec = importlib.util.spec_from_file_location("publish_companion", tool)
    P = importlib.util.module_from_spec(spec)
    sys.modules["publish_companion"] = P
    spec.loader.exec_module(P)
    setup = tmp_path / "GoldfangCompanionSetup-0.25.0.exe"
    setup.write_bytes(FILE)
    m = P.manifest(setup, "0.25.0", KEY, "notes", now=1_800_000_000)
    assert m["issued"] == 1_800_000_000 and m["expires"] == 1_800_000_000 + U.MANIFEST_DAYS * 86400
    assert U.verify(m, PUB)
    again = P.stamp(m, KEY, now=1_801_000_000)
    assert again["expires"] > m["expires"] and U.verify(again, PUB) and again["sha256"] == m["sha256"]


def test_an_older_or_oversized_manifest_and_a_swapped_installer_are_refused(tmp_path):
    # 2026-12-02, the security review
    import hashlib
    import pytest
    from wowgold import updater as UP
    with pytest.raises(ValueError, match="too big"):
        UP.check("0.1.0", fetch=lambda url, t: b" " * (UP.MAX_MANIFEST + 1))
    setup = tmp_path / "GoldfangCompanionSetup-9.9.9.exe"
    setup.write_bytes(b"the real one")
    good = hashlib.sha256(b"the real one").hexdigest()
    ran = []
    UP.install(setup, popen=lambda *a, **k: ran.append(a), sha256=good)
    setup.write_bytes(b"swapped")
    with pytest.raises(ValueError, match="changed"):
        UP.install(setup, popen=lambda *a, **k: ran.append(a), sha256=good)
    assert len(ran) == 1


def test_a_manifest_older_than_one_seen_is_refused():
    import time as _t
    import pytest
    now = int(_t.time())
    seen = {"issued": now}
    with pytest.raises(ValueError, match="older"):
        U.check("0.24.0", URL, fetcher(signed(issued=now - 3600)), PUB, seen=seen)
    m = U.check("0.24.0", URL, fetcher(signed(issued=now + 60)), PUB, seen=seen)
    assert m and seen["issued"] == now + 60


def _two_tracks(stable, early):
    """a fetch serving latest.json (Stable) and early.json (test builds); None: that file isn't there"""
    def fetch(url, timeout=60):
        m = early if url.endswith("/early.json") else stable if url.endswith("/latest.json") else None
        if m is None:
            raise OSError("404")
        return json.dumps(m).encode()
    return fetch


def test_test_builds_are_only_for_those_who_ask_and_the_newer_track_wins():
    # 2026-12-04, the owner: "they can self opt in but give a reasonable notification on what that means"
    stable, early = signed(version="0.30.0"), signed(version="0.30.1")
    f = _two_tracks(stable, early)
    assert U.check_track("0.29.0", early=False, fetch=f, public_key=PUB)["version"] == "0.30.0"   # everyone: Stable
    assert U.check_track("0.29.0", early=True, fetch=f, public_key=PUB)["version"] == "0.30.1"    # testers: Early
    # a fix put straight on Stable reaches testers too (Early's older)
    f = _two_tracks(signed(version="0.30.2"), early)
    assert U.check_track("0.30.1", early=True, fetch=f, public_key=PUB)["version"] == "0.30.2"
    # no Early file yet: testers read Stable; neither readable: an error, as before
    f = _two_tracks(stable, None)
    assert U.check_track("0.29.0", early=True, fetch=f, public_key=PUB)["version"] == "0.30.0"
    with pytest.raises(OSError):
        U.check_track("0.29.0", early=True, fetch=_two_tracks(None, None), public_key=PUB)
    # turned off: back on Stable, the build you have kept till Stable passes it (never backwards)
    f = _two_tracks(stable, early)
    assert U.check_track("0.30.1", early=False, fetch=f, public_key=PUB) is None


def test_each_track_remembers_its_own_newest_manifest():
    # (Early's are issued later than Stable's: switching back mustn't read Stable's as "older than one seen")
    import time as _t
    now = int(_t.time())
    f = _two_tracks(signed(version="0.30.0", issued=now - 86400), signed(version="0.30.1", issued=now))
    seen = {}
    U.check_track("0.29.0", early=True, fetch=f, public_key=PUB, seen=seen)
    assert seen == {"issued": now - 86400, "issued_early": now}
    assert U.check_track("0.29.0", early=False, fetch=f, public_key=PUB, seen=seen)["version"] == "0.30.0"


def test_test_builds_turn_on_only_from_the_window_after_its_notice(tmp_path, monkeypatch):
    from pathlib import Path
    from wowgold import companion as C
    html = (Path(C.__file__).parent / "ui" / "app.html").read_text(encoding="utf-8")
    # the notice says what it means before anything changes: ticking the box only shows it
    assert 'id="earlybox"' in html and "less testing" in html and "turn this off" in html
    assert '$("early").checked = false; $("earlybox").classList.remove("hide");' in html
    monkeypatch.setenv("WOWGOLD_HOME", str(tmp_path))
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "companion.json").write_text("{}")
    started = []

    class Tray:
        def maybe_update(self, force=False):
            started.append(force)
    api = C.Api.__new__(C.Api)
    api._root, api._window, api._tray = tmp_path, None, Tray()
    api.set_early(True)
    assert C.read_settings(tmp_path)["update_track"] == "early"
    import time as _t
    _t.sleep(0.2)
    assert started == [False]                  # (looked for a test build at once; not forced past auto-update off)
    api.set_early(False)
    assert C.read_settings(tmp_path)["update_track"] == "stable"


def test_promoting_moves_earlys_build_to_stable_and_never_backwards(tmp_path, monkeypatch):
    import importlib.util
    import sys
    from pathlib import Path
    tool = Path(U.__file__).parents[1] / "tools" / "publish_companion.py"
    if not tool.is_file():
        pytest.skip("the publish tool is the owner's only (not in the public repo)")
    spec = importlib.util.spec_from_file_location("publish_companion", tool)
    P = importlib.util.module_from_spec(spec)
    sys.modules["publish_companion"] = P
    spec.loader.exec_module(P)
    monkeypatch.setattr(U, "PUBLIC_KEY", PUB)
    served = {"latest.json": signed(version="0.30.0"), "early.json": signed(version="0.30.1")}
    monkeypatch.setattr(P, "live", lambda name: served.get(name))
    put, links = [], []
    monkeypatch.setattr(P, "put_manifest", lambda m, name: put.append((name, m)) or served.__setitem__(name, m))
    monkeypatch.setattr(P, "stable_links", lambda v: links.append(("stable", v)))
    monkeypatch.setattr(P, "tester_links", lambda v: links.append(("tester", v)))
    assert P.promote(KEY) == 0
    (name, m), = put
    # (Stable's own links move; the testers' had this build already, from its Early publish)
    assert name == "latest.json" and m["version"] == "0.30.1" and U.verify(m, PUB) and links == [("stable", "0.30.1")]
    assert P.TESTER_LINKS == ("GoldfangCompanionSetup.exe", "Goldfang.zip")    # (the Discord post's: never renamed)
    assert m["sha256"] == served["early.json"]["sha256"]          # (the same file: nothing rebuilt)
    with pytest.raises(SystemExit, match="nothing to promote"):
        P.promote(KEY)


def test_a_release_carries_its_players_notes_and_the_companion_keeps_and_shows_them(tmp_path, monkeypatch):
    """2026-12-04, the owner: "I see you're not providing notes with the releases, can you add something to make sure
    that's done?": publishing takes the version's What's new lines and refuses without them"""
    import importlib.util
    import sys
    import threading
    from pathlib import Path
    tool = Path(U.__file__).parents[1] / "tools" / "publish_companion.py"
    if not tool.is_file():
        pytest.skip("the publish tool is the owner's only (not in the public repo)")
    spec = importlib.util.spec_from_file_location("publish_companion", tool)
    P = importlib.util.module_from_spec(spec)
    sys.modules["publish_companion"] = P
    spec.loader.exec_module(P)
    # (the version being built: Welcome.lua keeps the newest versions' lines only, since 2026-12-10)
    import re
    toc = (Path(__file__).resolve().parents[1] / "addon" / "Goldfang" / "Goldfang.toc").read_text(encoding="utf-8")
    notes = P.release_notes(re.search(r"^## Version:\s*(\S+)", toc, re.M).group(1)).split("\n")
    # (one line at least: a fix-only version's is its count, "2 fixes: goldfang.gg/changelog.html", since 0.29.104)
    assert len(notes) >= 1 and all(0 < len(n) <= 90 for n in notes)
    with pytest.raises(SystemExit, match="no release notes"):
        P.release_notes("0.0.1")
    # the companion keeps the update's notes, and its window lists them under Check for updates
    from wowgold import companion as C
    monkeypatch.setattr(U, "check_track", lambda *a, **k: {"version": "9.9.9", "notes": "One\nTwo", "sha256": "x"})
    monkeypatch.setattr(U, "download", lambda m, where: tmp_path / "setup.exe")
    tray = C.Tray.__new__(C.Tray)
    tray.root, tray.updating = tmp_path, threading.Lock()
    tray.maybe_update(force=True)
    st = U.load_state(tmp_path)
    assert st["status"] == "downloaded" and st["notes"] == "One\nTwo"
    html = (Path(C.__file__).parent / "ui" / "app.html").read_text(encoding="utf-8")
    assert 'id="updnotes"' in html and "What's new in" in html


def test_protect_changes_a_passphrase_the_key_already_has(tmp_path, monkeypatch):
    # (2026-12-07: --protect said "the key has a passphrase already" and stopped, so the owner couldn't change it)
    import importlib.util
    import sys
    from pathlib import Path
    tool = Path(U.__file__).parents[1] / "tools" / "publish_companion.py"
    if not tool.is_file():
        pytest.skip("the publish tool is the owner's only (not in the public repo)")
    spec = importlib.util.spec_from_file_location("publish_companion", tool)
    P = importlib.util.module_from_spec(spec)
    sys.modules["publish_companion"] = P
    spec.loader.exec_module(P)
    key_file = tmp_path / "update.pem"
    key_file.write_bytes(P.encrypted_pem(KEY, b"old passphrase here"))
    monkeypatch.setattr(P, "KEY_FILE", key_file)
    monkeypatch.delenv(P.PASS_ENV, raising=False)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    answers = iter(["old passphrase here", "a brand new passphrase", "a brand new passphrase"])
    monkeypatch.setattr(P.getpass, "getpass", lambda prompt="": next(answers))
    P.protect()
    new = serialization.load_pem_private_key(key_file.read_bytes(), password=b"a brand new passphrase")
    assert P.public_of(new) == P.public_of(KEY)
    with pytest.raises(ValueError):
        serialization.load_pem_private_key(key_file.read_bytes(), password=b"old passphrase here")


def test_publishing_never_waits_forever_on_the_server(monkeypatch):
    """2026-12-19: 0.29.105's publish hung for an hour on the ssh that moved early.json into place (the server had done
    it, the connection never closed): every call to the server has a time limit; one that runs out carries on when the
    server did it, is tried once more when that's harmless, and otherwise stops saying what to check"""
    import importlib.util
    import subprocess
    import sys
    from pathlib import Path
    tool = Path(U.__file__).parents[1] / "tools" / "publish_companion.py"
    if not tool.is_file():
        pytest.skip("the publish tool is the owner's only (not in the public repo)")
    spec = importlib.util.spec_from_file_location("publish_companion", tool)
    P = importlib.util.module_from_spec(spec)
    sys.modules["publish_companion"] = P
    spec.loader.exec_module(P)
    calls = []

    def hangs(cmd, **kw):
        calls.append((cmd, kw))
        raise subprocess.TimeoutExpired(cmd, kw.get("timeout"))
    monkeypatch.setattr(P.subprocess, "run", hangs)
    # every call: BatchMode, a connect limit, keep-alives and a time limit
    with pytest.raises(SystemExit, match="no answer from the server"):
        P.on_server(["ssh", P.VPS, "true"], "a test")
    assert len(calls) == 2    # (tried once more: harmless to repeat)
    cmd, kw = calls[0]
    assert cmd[0] == "ssh" and "BatchMode=yes" in cmd and "ConnectTimeout=20" in cmd and "ServerAliveInterval=15" in cmd
    assert kw["timeout"] == P.SSH_TIMEOUT and cmd[-2:] == [P.VPS, "true"]
    # the manifest's move: never repeated; the live manifest checked instead, and the publish goes on when it's there
    calls.clear()
    m = {"version": "9.9.9", "sha256": "ab", "url": "u"}
    served = {}
    monkeypatch.setattr(P, "live", lambda name: served.get(name))
    with pytest.raises(SystemExit, match="early.json's upload"):
        P.put_manifest(m, "early.json")
    calls.clear()
    seq = iter([None])

    def upload_ok_then_hang(cmd, **kw):
        calls.append((cmd, kw))
        if cmd[0] == "scp" and next(seq, 1) is None:
            return subprocess.CompletedProcess(cmd, 0)
        served["early.json"] = dict(m)    # (the server did the move; the connection hung)
        raise subprocess.TimeoutExpired(cmd, kw.get("timeout"))
    monkeypatch.setattr(P.subprocess, "run", upload_ok_then_hang)
    P.put_manifest(m, "early.json")
    assert [c[0][0] for c in calls] == ["scp", "ssh"]
    # a move that didn't happen stops the publish (nothing after it runs)
    calls.clear()
    seq = iter([None])
    served.clear()

    def upload_ok_then_hang_undone(cmd, **kw):
        calls.append((cmd, kw))
        if cmd[0] == "scp" and next(seq, 1) is None:
            return subprocess.CompletedProcess(cmd, 0)
        raise subprocess.TimeoutExpired(cmd, kw.get("timeout"))
    monkeypatch.setattr(P.subprocess, "run", upload_ok_then_hang_undone)
    with pytest.raises(SystemExit, match="move into place"):
        P.put_manifest(m, "early.json")
    assert [c[0][0] for c in calls] == ["scp", "ssh"]
    # the installer's upload gets its own, longer limit
    src = tool.read_text(encoding="utf-8")
    assert "subprocess.run([\"ssh\"" not in src and "subprocess.run([\"scp\"" not in src
    assert 'timeout=UPLOAD_TIMEOUT' in src


def test_a_manifest_signed_for_one_track_isnt_taken_from_the_other():
    """2026-12-20, the security review: early.json served as latest.json gave every Stable player a test build. Each
    manifest names its track (tools/publish_companion.py stamp); one from before names none and is still taken"""
    stable, early = signed(version="0.30.0", track="stable"), signed(version="0.30.1", track="early")
    assert U.check_track("0.29.0", early=True, fetch=_two_tracks(stable, early), public_key=PUB)["version"] == "0.30.1"
    # Early's file served in Stable's place: refused, so a Stable player stays put
    with pytest.raises(ValueError, match="other release track"):
        U.check_track("0.29.0", early=False, fetch=_two_tracks(early, None), public_key=PUB)
    # ...and a tester takes Early's own, not the copy
    assert U.check_track("0.29.0", early=True, fetch=_two_tracks(early, early), public_key=PUB)["version"] == "0.30.1"
    # older manifests, with no track: as before
    assert U.check_track("0.29.0", early=False, fetch=_two_tracks(signed(version="0.30.0"), None),
                         public_key=PUB)["version"] == "0.30.0"
    # the track is signed: changing it breaks the signature
    forged = dict(early, track="stable")
    with pytest.raises(ValueError, match="isn't signed"):
        U.check_track("0.29.0", early=False, fetch=_two_tracks(forged, None), public_key=PUB)


def test_publishing_signs_each_track_for_itself():
    import importlib.util
    import sys
    from pathlib import Path
    p = Path(__file__).resolve().parents[1] / "tools" / "publish_companion.py"
    src = p.read_text(encoding="utf-8")
    assert 'def manifest(setup: Path, v: str, key, notes: str = "", now: int | None = None, track: str = "early")' in src
    assert 'stamp(early, key, track="stable")' in src and 'put_manifest(stamp(m, key, track="stable"), STABLE)' in src
    assert 'track="stable" if name == STABLE else "early"' in src
    sys.path.insert(0, str(p.parent))
    try:
        spec = importlib.util.spec_from_file_location("publish_companion_t", p)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(p.parent))
    m = mod.stamp({"version": "0.30.0"}, KEY, now=1_000, track="early")
    assert m["track"] == "early" and U.verify(m, PUB)
    assert "track" not in mod.stamp({"version": "0.30.0"}, KEY, now=1_000)


def test_a_download_cut_short_is_a_dropped_connection_not_a_bad_file(monkeypatch):
    """2026-12-22, the product review: three dropped connections counted as three failed installs, and the companion gave up
    on the update"""
    class Resp(io.BytesIO):
        length = 700                                      # (http.client: what it still expected)
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(U.net, "urlopen", lambda *a, **k: Resp(b"x" * 300))
    with pytest.raises(ConnectionError):
        U._get("https://share.goldfang.gg/x.exe")
