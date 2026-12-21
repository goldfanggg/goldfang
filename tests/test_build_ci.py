"""The build server's build (2026-12-04): the companion built from the repository alone, for free open-source code
signing. tools/build_companion.py --ci takes the release's data from release/ (committed) instead of remaking it."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_companion", ROOT / "tools" / "build_companion.py")
BC = importlib.util.module_from_spec(spec)
sys.modules["build_companion"] = BC
spec.loader.exec_module(BC)


def test_the_build_server_uses_the_committed_release_data(tmp_path, monkeypatch):
    monkeypatch.setattr(BC, "RELEASE", tmp_path)
    ran = []
    monkeypatch.setattr(BC.subprocess, "run", lambda *a, **k: ran.append(a))
    with pytest.raises(SystemExit, match="release-data/ has no"):
        BC.release_data(ci=True)
    for _, name in BC.RELEASE_FILES:
        (tmp_path / name).write_text("x")
    assert [f.name for f in BC.release_data(ci=True)] == ["Quests.lua", "GuideData.lua", "route.json", "PricesShipped.lua"] and ran == []


def test_the_committed_release_data_and_the_workflow_are_there():
    for _, name in BC.RELEASE_FILES:
        assert (ROOT / "release-data" / name).is_file(), name
    wf = (ROOT / ".github" / "workflows" / "build-companion.yml").read_text(encoding="utf-8")
    assert "build_companion.py --ci" in wf and "4f92db520868ab4e" in wf and "upload-artifact" in wf
    req = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert all(p in req for p in ("pyinstaller", "pywebview", "pythonnet", "cryptography", "lupa", "pystray"))


def test_no_release_folder_in_the_project():
    # run from source, resource_root()/release is what wowgold.addon installs as the companion's packaged data (Quests.lua,
    # GuideData.lua, the route): a committed release/ there put the snapshot over the owner's own each run (2026-12-05)
    assert not (ROOT / "release").exists() and (ROOT / "release-data" / "Quests.lua").is_file()


def test_the_signing_workflow_pins_its_actions_and_gives_the_token_to_its_job_only():
    # (the 2026-12-08 review: a moved tag could change what runs with the signing token; and at the workflow's level the
    # token would reach any job added later)
    import re
    import yaml
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "build-companion.yml").read_text(encoding="utf-8"))
    assert wf["permissions"] == {}
    for name, job in wf["jobs"].items():
        for step in job["steps"]:
            if "uses" in step:
                assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", step["uses"]), (name, step["uses"])
    assert wf["jobs"]["build"]["permissions"] == {"contents": "read", "id-token": "write"}


def test_the_build_server_installs_only_hash_checked_packages_and_a_signed_inno_setup():
    """2026-12-19, the security review's M4: every package the build server installs is checked by hash
    (requirements-build.lock, tools/lock_build.py), and Inno Setup comes from its maker with its signature checked, not
    an unpinned Chocolatey package. The lock matches requirements.txt and the versions installed here"""
    import importlib.util
    import subprocess
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    wf = (root / ".github" / "workflows" / "build-companion.yml").read_text(encoding="utf-8")
    assert "--require-hashes" in wf and "requirements-build.lock" in wf
    assert "pip install -r requirements.txt" not in wf and "choco install" not in wf
    assert "Get-AuthenticodeSignature $iscc" in wf or "Test-Maker $iscc" in wf
    lock = (root / "requirements-build.lock").read_text(encoding="utf-8")
    for line in lock.splitlines():
        if line and not line.startswith(("#", " ")):
            assert "==" in line and line.endswith("\\"), line          # (a version and at least one hash each)
    assert "pytest" not in lock and "streamlit" not in lock
    spec = importlib.util.spec_from_file_location("lock_build", root / "tools" / "lock_build.py")
    L = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(L)
    try:
        pins = L.closure(L.top_level())
    except SystemExit as e:   # (a PC without the build's packages at their pinned versions)
        import pytest
        pytest.skip(str(e))
    assert L.pinned(lock) == pins, "requirements-build.lock is out of date: python tools/lock_build.py"
