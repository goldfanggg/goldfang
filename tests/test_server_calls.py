"""2026-12-19: 0.29.105's publish hung for an hour on an ssh the server had finished with. Every ssh and scp the tools run
has a time limit and never waits on a prompt (BatchMode)"""
import re
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "tools"


def test_every_ssh_and_scp_in_the_tools_has_a_time_limit():
    seen = 0
    for f in sorted(TOOLS.glob("*.py")):
        src = f.read_text(encoding="utf-8")
        for m in re.finditer(r'subprocess\.run\(\s*(\[\s*"(?:ssh|scp)"|cmd\b)', src):
            call = src[m.start():src.find("\n\n", m.start())]
            if m.group(1) == "cmd" and "SSH_OPTS" not in src:
                continue
            seen += 1
            assert "timeout" in call, f"{f.name}: {call[:90]}"
            assert "SSH_OPTS" in call or "BatchMode=yes" in call or "cmd" in m.group(1), f"{f.name}: {call[:90]}"
    assert seen >= 5


def test_the_release_post_is_never_sent_twice_on_its_own():
    src = (TOOLS / "release_post.py").read_text(encoding="utf-8")
    body = src[src.index("def post("):src.index("\ndef ", src.index("def post(") + 1)]
    assert "for attempt" not in body and "TimeoutExpired" in body
