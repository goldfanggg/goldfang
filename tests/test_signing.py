"""Code signing in the build (2026-12-04: Windows 11's Smart App Control blocked a beta tester's installer, unsigned, with
no Run anyway). tools/build_companion.py signs every program file and the installer once SIGN_CONFIG is set up."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    p = ROOT / "tools" / f"{name}.py"
    if not p.is_file():
        pytest.skip(f"{name} is the owner's only")
    spec = importlib.util.spec_from_file_location(name, p)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


BC = load("build_companion")


def config(tmp_path, monkeypatch, **over):
    c = {"endpoint": "https://eus.codesigning.azure.net", "account": "acct", "profile": "prof",
         "signtool": r"C:\Program Files (x86)\Windows Kits\10\bin\x64\signtool.exe", "dlib": r"C:\tools\Azure.CodeSigning.Dlib.dll"}
    c.update(over)
    f = tmp_path / "signing.json"
    f.write_text(json.dumps(c), encoding="utf-8")
    monkeypatch.setattr(BC, "SIGN_CONFIG", f)
    return c


def test_not_set_up_builds_unsigned_and_says_so(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(BC, "SIGN_CONFIG", tmp_path / "none.json")
    assert BC.signing() is None
    assert BC.sign_app(tmp_path) == 0
    assert "not set up" in capsys.readouterr().out


def test_every_unsigned_program_file_is_signed_and_signed_ones_left(tmp_path, monkeypatch):
    c = config(tmp_path, monkeypatch)
    app = tmp_path / "app"
    (app / "_internal" / "numpy").mkdir(parents=True)
    for n in ("GoldfangCompanion.exe", "_internal/python313.dll", "_internal/numpy/_core.pyd", "_internal/data.json"):
        (app / n).write_bytes(b"x")
    done = {"python313.dll"}   # (Python's own: signed by its makers already)
    calls = []

    def run(cmd, check=False, capture_output=False, **k):
        class R:
            returncode = 0
        if cmd[1] == "verify":
            R.returncode = 0 if Path(cmd[-1]).name in done else 1
        else:
            calls.append(cmd)
            done.update(Path(x).name for x in cmd if x.endswith((".exe", ".dll", ".pyd")) and "Dlib" not in x and "signtool" not in x)
        return R()
    monkeypatch.setattr(BC.subprocess, "run", run)
    assert BC.sign_app(app) == 2
    signed_now = [Path(x).name for x in calls[0][1:] if x.endswith((".exe", ".pyd"))]
    assert sorted(signed_now) == ["GoldfangCompanion.exe", "_core.pyd"] and "python313.dll" not in " ".join(calls[0])
    # SHA-256, Microsoft's timestamp, the signing library and the account's metadata
    cmd = calls[0]
    assert cmd[:2] == [c["signtool"], "sign"] and "SHA256" in cmd and BC.TIMESTAMP in cmd and c["dlib"] in cmd
    assert "/dmdf" in cmd


def test_inno_gets_the_command_with_its_quotes_and_the_file():
    s = BC.inno_command([r"C:\Program Files (x86)\x\signtool.exe", "sign", "/fd", "SHA256", "/dlib", r"C:\a\dlib.dll"])
    assert s.startswith(r"$qC:\Program Files (x86)\x\signtool.exe$q sign /fd SHA256 /dlib $qC:\a\dlib.dll$q")
    assert s.endswith(" $f") and '"' not in s
    iss = (ROOT / "tools" / "companion.iss").read_text(encoding="utf-8")
    assert "#ifdef Sign" in iss and "SignTool=gfsign" in iss and "SignedUninstaller=yes" in iss


def test_a_config_missing_a_value_stops_the_build(tmp_path, monkeypatch):
    config(tmp_path, monkeypatch, dlib="")
    with pytest.raises(SystemExit, match="dlib"):
        BC.signing()


def test_publishing_refuses_an_unsigned_installer_once_signing_is_set_up(tmp_path, monkeypatch):
    P = load("publish_companion")
    config(tmp_path, monkeypatch)
    import build_companion
    monkeypatch.setattr(build_companion, "SIGN_CONFIG", BC.SIGN_CONFIG)
    monkeypatch.setattr(build_companion, "signed", lambda path, tool: False)
    assert P.signed_ok(tmp_path / "GoldfangCompanionSetup-9.9.9.exe") is False
    monkeypatch.setattr(build_companion, "signed", lambda path, tool: True)
    assert P.signed_ok(tmp_path / "GoldfangCompanionSetup-9.9.9.exe") is True
    monkeypatch.setattr(build_companion, "SIGN_CONFIG", tmp_path / "none.json")
    assert P.signed_ok(tmp_path / "GoldfangCompanionSetup-9.9.9.exe") is True   # (not set up: as before, warned)


def test_a_version_already_live_is_never_published_again(tmp_path, monkeypatch):
    """2026-12-22, the product review: a rebuild under a live number replaced the file Stable's manifest vouches for"""
    import hashlib
    P = load("publish_companion")
    setup = tmp_path / "GoldfangCompanionSetup-0.30.1.exe"
    setup.write_bytes(b"rebuilt")
    live = {P.STABLE: {"version": "0.30.0", "sha256": "x"}, P.EARLY: {"version": "0.30.1", "sha256": "y"}}
    monkeypatch.setattr(P, "live", live.get)
    assert "Early has 0.30.1 already" in P.already_out("0.30.1", setup)
    assert P.already_out("0.30.2", setup) == ""
    assert "Early has 0.30.1" in P.already_out("0.30.0", setup) or "Stable has 0.30.0" in P.already_out("0.30.0", setup)
    live[P.EARLY]["sha256"] = hashlib.sha256(b"rebuilt").hexdigest()
    assert P.already_out("0.30.1", setup) == ""                          # (a publish that stopped partway, again)
    # the site can't be reached: not known, so nothing goes out. No Early build there yet is fine
    import urllib.error
    live[P.EARLY] = None

    def down(url):
        raise urllib.error.URLError("no internet")
    monkeypatch.setattr(P.U, "_get", down)
    assert "couldn't read which version Early has" in P.already_out("0.30.2", setup)

    def none(url):
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
    monkeypatch.setattr(P.U, "_get", none)
    assert P.already_out("0.30.2", setup) == ""


def test_publishing_refuses_an_option_it_doesnt_know(monkeypatch):
    """2026-12-24: "--help" went on to publish, and only the key's passphrase stopped it"""
    P = load("publish_companion")

    def never(*a, **k):
        raise AssertionError("went on to publish")
    for f in ("load_key", "version", "resign", "promote", "protect", "keygen"):
        monkeypatch.setattr(P, f, never)
    for argv, code in ((["--help"], 0), (["--promot"], None), (["--stable", "--dryrun"], None)):
        with pytest.raises(SystemExit) as e:
            P.main(argv)
        assert e.value.code == code if code == 0 else "doesn't know" in str(e.value.code)
