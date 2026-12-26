"""tools/curseforge.py (2026-12-09): the addon's zip to CurseForge with each publish, a Beta file for Early and a Release
file for Stable; the network faked here, nothing sent."""
import json
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import curseforge as CF  # noqa: E402


@pytest.fixture()
def fake(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    dist.mkdir()
    zp = dist / "Goldfang-9.9.9.zip"
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr("Goldfang/Goldfang.toc", "## Title: Goldfang\n## Version: 9.9.9\n")
    monkeypatch.setattr(CF, "ROOT", tmp_path)
    monkeypatch.setattr(CF, "RECORD", dist / "curseforge-uploads.json")
    monkeypatch.setattr(CF, "token", lambda: "test-token")
    monkeypatch.setattr(CF, "changelog", lambda v: "- a line\n\nFull details: x")
    monkeypatch.setattr(CF, "_get", lambda path, tok: [
        {"id": 17053, "gameVersionTypeID": CF.FLAVOR, "name": CF.GAME_VERSION},
        {"id": 1, "gameVersionTypeID": 517, "name": CF.GAME_VERSION}])
    sent = []

    class Resp:
        def __init__(self, body): self.body = body
        def read(self): return self.body
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def urlopen(req, timeout=0):
        sent.append(req)
        return Resp(json.dumps({"id": 4242}).encode())
    monkeypatch.setattr(CF.urllib.request, "urlopen", urlopen)
    return sent


def test_a_beta_upload_sends_the_zip_with_forevers_version_and_is_noted(fake):
    assert CF.upload("9.9.9", "beta") == 4242
    req = fake[0]
    assert req.full_url.endswith(f"/projects/{CF.PROJECT}/upload-file") and req.get_header("X-api-token") == "test-token"
    body = req.data.decode("latin-1")
    meta = json.loads(body.split('name="metadata"\r\n\r\n', 1)[1].split("\r\n--", 1)[0])
    assert meta["releaseType"] == "beta" and meta["gameVersions"] == [17053] and meta["displayName"] == "Goldfang 9.9.9"
    assert 'filename="Goldfang-9.9.9.zip"' in body
    # once a version's file of a kind: not again; a version straight to Stable goes up as a Release
    assert CF.upload("9.9.9", "beta") is None and len(fake) == 1
    import json as _j
    CF.RECORD.write_text(_j.dumps({}))
    assert CF.upload("9.9.9", "release") == 4242 and len(fake) == 2


def test_the_notes_count_the_fixes_and_a_version_of_fixes_only_has_notes(monkeypatch):
    import release_post as RP
    monkeypatch.setattr(RP, "player_notes", lambda v: ["A line"] if v == "9.9.9" else [])
    monkeypatch.setattr(RP, "fix_count", lambda v: 2 if v == "9.9.9" else 1)
    assert CF.changelog("9.9.9").startswith("- A line\n- ...and 2 fixes\n")
    assert CF.changelog("9.9.8").startswith("- 1 fix\n")


def test_no_token_or_no_zip_uploads_nothing(fake, monkeypatch):
    monkeypatch.setattr(CF, "token", lambda: None)
    assert CF.upload("9.9.9", "beta") is None
    monkeypatch.setattr(CF, "token", lambda: "t")
    assert CF.upload("1.0.0", "beta") is None and not fake


def test_a_zip_that_fails_the_privacy_check_isnt_uploaded(fake, monkeypatch):
    monkeypatch.setattr(CF, "private_ok", lambda zp: False)
    with pytest.raises(SystemExit):
        CF.upload("9.9.9", "release")
    assert not fake


def test_a_beta_file_promoted_isnt_uploaded_again(fake, capsys):
    # (2026-12-09: CurseForge refused 0.29.57's Release, "File is a duplicate of file #10170258": the Beta file is switched)
    assert CF.upload("9.9.9", "beta") == 4242
    assert CF.upload("9.9.9", "release") is None and len(fake) == 1
    assert "switch it to Release" in capsys.readouterr().out
