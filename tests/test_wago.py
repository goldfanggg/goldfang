"""tools/wago.py (2026-12-09): the addon's zip to Wago Addons with each publish, beta for Early, stable for Stable, game
type Forever; the network faked here, nothing sent."""
import json
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import curseforge as CF  # noqa: E402
import wago as W  # noqa: E402


@pytest.fixture()
def fake(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    dist.mkdir()
    with zipfile.ZipFile(dist / "Goldfang-9.9.9.zip", "w") as z:
        z.writestr("Goldfang/Goldfang.toc", "## Title: Goldfang\n## Version: 9.9.9\n")
    monkeypatch.setattr(W, "ROOT", tmp_path)
    monkeypatch.setattr(W, "RECORD", dist / "wago-uploads.json")
    monkeypatch.setattr(W, "token", lambda: "test-token")
    monkeypatch.setattr(W, "forever_patches", lambda: ["1.60.1"])
    monkeypatch.setattr(CF, "changelog", lambda v: "- a line")
    sent = []

    class Resp:
        def read(self): return b"created"
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def urlopen(req, timeout=0):
        sent.append(req)
        return Resp()
    monkeypatch.setattr(W.urllib.request, "urlopen", urlopen)
    return sent


def test_a_beta_then_its_promote_each_go_up_once_for_forever(fake):
    assert W.upload("9.9.9", "beta")
    req = fake[0]
    assert req.full_url == f"{W.API}/projects/{W.PROJECT}/version"
    assert req.get_header("Authorization") == "Bearer test-token"
    body = req.data.decode("latin-1")
    meta = json.loads(body.split('name="metadata"\r\n\r\n', 1)[1].split("\r\n--", 1)[0])
    assert meta == {"label": "9.9.9", "stability": "beta", "changelog": "- a line", "supported_forever_patches": ["1.60.1"]}
    assert not W.upload("9.9.9", "beta") and len(fake) == 1
    assert W.upload("9.9.9", "stable") and len(fake) == 2     # Wago takes the same label again


def test_no_token_no_zip_or_a_failed_privacy_check_sends_nothing(fake, monkeypatch):
    monkeypatch.setattr(W, "token", lambda: None)
    assert not W.upload("9.9.9", "beta")
    monkeypatch.setattr(W, "token", lambda: "t")
    assert not W.upload("1.0.0", "beta")
    monkeypatch.setattr(CF, "private_ok", lambda zp: False)
    with pytest.raises(SystemExit):
        W.upload("9.9.9", "stable")
    assert not fake
