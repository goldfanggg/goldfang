"""tools/hotfixes.py: what's new on Blizzard's hotfix page since it was last read."""
from tools import hotfixes as H

PAGE = """<html><script>var gold = "not a line, though long enough";</script><article><h2>December 18, 2026</h2><ul>
<li>Flask of the Titans now requires 20 <a href="#">Gromsblood</a> (was 30).</li>
<li>Fixed an issue with the weather in some places.</li></ul></article><p>Gold footer that isn&#39;t part of it</p></html>"""


def test_new_lines_are_ours_first_and_only_until_read():
    ours, others = H.new_lines(PAGE, set())
    assert ours == ["Flask of the Titans now requires 20 Gromsblood (was 30)."]
    assert others == ["December 18, 2026", "Fixed an issue with the weather in some places."]
    assert H.new_lines(PAGE, {H.key(x) for x in H.lines(PAGE)}) == ([], [])


def test_a_changed_line_is_new_again():
    seen = {H.key(x) for x in H.lines(PAGE)}
    assert len(H.new_lines(PAGE.replace("20 <a", "15 <a"), seen)[0]) == 1
