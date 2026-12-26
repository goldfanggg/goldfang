"""The public repository's privacy check (wowgold.publiccheck, 2026-11-22: nothing of the owner's in the published
copy, no other addon's name where players read). Every value here is made up."""
import json
import sqlite3

from wowgold import publiccheck as P

CREDITS = """# Credits
| **FakeQuests / FakeQuestsDB** (the team) | quests | GPLv3 |
| **Blizzard Battle.net API** | prices | terms |
Goldfang is not affiliated with FakeQuests, FakeAuctions or Blizzard Entertainment.
If you have them installed, Goldfang reads (never ships) data from: FakeAuctions and its Helper (prices), FakeBags. Done.
"""


def tree(tmp_path, files):
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        (p.write_bytes if isinstance(text, bytes) else lambda t: p.write_text(t, encoding="utf-8"))(text)
    return tmp_path


PRIVATE = {"owner name": {"Pat Example", "Example"}, "email": {"pat@example.invalid"}, "windows username": {"patx"},
           "character": {"Testchar", "Bank"}, "account id": {"FAKEACCT1"}, "secret": {"s3cr3t-token"}}


def test_credits_gives_the_names_and_leaves_goldfang_and_blizzard_out():
    names = P.credits_names(CREDITS)
    assert {"FakeQuests", "FakeQuestsDB", "FakeAuctions", "FakeBags", "Helper"} <= names
    assert not {n.lower() for n in names} & {"blizzard", "goldfang", "entertainment"}


def test_private_values_and_player_facing_addon_names_fail_with_file_and_line(tmp_path):
    root = tree(tmp_path, {
        "CREDITS.md": CREDITS,
        "README.md": "Goldfang plans your gold.\nWorks without FakeAuctions.\n",
        "wowgold/reader.py": "# reads FakeAuctions.lua\nPATH = r'C:\\Users\\patx\\x'\n",
        "tests/test_x.py": 'who = "Testchar Realm"\nauthor = "Vzi"\n',
        "docs/notes.md": "mail pat@example.invalid, account fakeacct1, key s3cr3t-token, by Pat Example\n",
        "addon/Goldfang/Goldfang.toc": "## Author: Vzi\n## OptionalDeps: FakeAuctions\n",
        "addon/Goldfang/Settings.lua": 'sub = "Bank character"  -- a bank alt\n',
        "addon/Goldfang/Assets/icon.png": b"\x89PNG\0\0\0" + b"tEXtAuthor\0C:\\Users\\patx\\pics" + b"\0" * 10,
    })
    r = P.scan(root, PRIVATE, P.credits_names(CREDITS))
    errs = "\n".join(r["errors"])
    assert "README.md:2: [other addon: FakeAuctions]" in errs                 # where players read
    assert "wowgold/reader.py:2: [windows username]" in errs
    assert "tests/test_x.py:1: [character]" in errs
    for cat in ("email", "account id", "secret", "owner name"):
        assert f"docs/notes.md:1: [{cat}]" in errs
    assert "addon/Goldfang/Assets/icon.png: [windows username] in the file's bytes" in errs
    # the values themselves never show
    assert not any(v in errs for vs in PRIVATE.values() for v in vs if v != "Bank")
    # the author name, the .toc's load order and an ordinary word that's also a first name are fine
    assert "Vzi" not in errs and "Goldfang.toc" not in errs and "Settings.lua" not in errs
    assert any("ordinary word" in n for n in r["notes"])
    # code that reads another addon's file: a warning, unless --strict
    assert any(w.startswith("wowgold/reader.py:1: [other addon: FakeAuctions]") for w in r["warnings"])
    assert not any("CREDITS.md" in e for e in r["errors"] + r["warnings"])
    strict = P.scan(root, PRIVATE, P.credits_names(CREDITS), strict=True)
    assert any(e.startswith("wowgold/reader.py:1:") for e in strict["errors"])


def test_saying_goldfang_was_built_from_another_addon_fails_even_in_code(tmp_path):
    """2026-11-22, the owner: naming an addon you have installed is fine; "something that says I used this to build my
    data is probably not great"."""
    root = tree(tmp_path, {
        "CREDITS.md": CREDITS + "Built on FakeQuests data (GPLv3).\n",      # the licences' place: fine
        "wowgold/reader.py": "# reads FakeAuctions.lua when it's installed\n",
        "wowgold/route.py": "# the route (was FakeQuests' order)\n# vendor places (was FakeQuests's NPC data)\n",
        "wowgold/post.py": "# posts the way FakeAuctions would\nprice = 1  # FakeAuctions-style market value\n",
        "docs/dev.md": "Tooltips built from FakeQuestsDB.\n",
    })
    r = P.scan(root, PRIVATE, P.credits_names(CREDITS))
    errs = "\n".join(r["errors"])
    assert "wowgold/route.py:2: [built from another addon: FakeQuests]" in errs
    assert "wowgold/post.py:1: [built from another addon: FakeAuctions]" in errs
    assert "wowgold/post.py:2: [built from another addon: FakeAuctions]" in errs
    assert "docs/dev.md:1: [built from another addon: FakeQuestsDB]" in errs
    assert "reader.py" not in errs and "CREDITS.md" not in errs                   # reading an installed one: fine
    assert any(w.startswith("wowgold/reader.py:1: [other addon") for w in r["warnings"])


def test_a_clean_tree_passes(tmp_path):
    root = tree(tmp_path, {"CREDITS.md": CREDITS, "README.md": "Goldfang, by Vzi.\n", "wowgold/a.py": "x = 1\n"})
    r = P.scan(root, PRIVATE, P.credits_names(CREDITS))
    assert r["errors"] == [] and r["warnings"] == []
    assert "ok: nothing private" in P.summary(r, root)


def test_private_values_are_read_from_the_pc_not_written_anywhere(tmp_path):
    home = tmp_path / "home"
    (home / "data").mkdir(parents=True)
    con = sqlite3.connect(home / "data" / "wowgold.sqlite")
    con.executescript("""CREATE TABLE addon_characters (character TEXT); INSERT INTO addon_characters VALUES ('Testchar Realm');
      CREATE TABLE source_files (src_path TEXT);
      INSERT INTO source_files VALUES ('D:\\Games\\_forever_\\WTF\\Account\\FAKEACCT1\\SavedVariables\\Goldfang.lua');""")
    con.commit()
    con.close()
    (home / "work" / "sv").mkdir(parents=True)
    (home / "work" / "sv" / "Goldfang.lua").write_text('GoldfangDB = { ["c"] = "Othertest - Some Realm" }', encoding="utf-8")
    (home / "tools").mkdir()
    (home / "tools" / "rename_characters.py").write_text('FULL = {"Oldname Realm": "Tarn Ember"}\nFIRST = {"Oldtwo": "Lira"}\n',
                                                         encoding="utf-8")
    (home / "data" / "share.json").write_text(json.dumps({"install": "abc123fake", "token": None}), encoding="utf-8")
    git = {"user.name": "Pat Example", "user.email": "pat@example.invalid"}.get
    env = {"USERNAME": "patx", "USERPROFILE": "C:\\Users\\patx", "BLIZZARD_CLIENT_SECRET": "fake-secret-1"}
    v = P.private_values([home], env=env, git=lambda k: git(k) or "")
    assert {"Pat Example", "Example"} <= v["owner name"] and "pat@example.invalid" in v["email"]
    assert v["windows username"] == {"patx"} and v["account id"] == {"FAKEACCT1"}
    assert {"Testchar", "Othertest", "Oldname", "Oldtwo"} <= v["character"] and "Tarn" not in v["character"]
    assert {"abc123fake", "fake-secret-1"} <= v["secret"]
    # the published author name is never a finding
    v2 = P.private_values([], env={"USERNAME": "Vzi"}, git=lambda k: "")
    assert v2["windows username"] == set()


def test_in_the_games_quest_data_only_the_owners_whole_name_counts(tmp_path):
    # 2026-11-28: a Classic NPC in Quests.lua with the owner's first name read as the owner. In the game's data a name
    # part alone is an NPC's or a quest's; the whole name, a character or an email there still fail, and anywhere else
    # the part alone still fails
    root = tree(tmp_path, {
        "CREDITS.md": CREDITS,
        "addon/Goldfang/Quests.lua": 'ns.qdb.svc = {["Mining"]="10062@A@Grimble Example@10:74,46"}\n',
        "addon/Goldfang/Data.lua": 'x = "Example"\n',
    })
    errs = "\n".join(P.scan(root, PRIVATE, P.credits_names(CREDITS))["errors"])
    assert "Quests.lua" not in errs and "addon/Goldfang/Data.lua:1: [owner name]" in errs
    (root / "addon/Goldfang/Quests.lua").write_text('-- by Pat Example\nwho = "Testchar"\n', encoding="utf-8")
    errs = "\n".join(P.scan(root, PRIVATE, P.credits_names(CREDITS))["errors"])
    assert "addon/Goldfang/Quests.lua:1: [owner name]" in errs and "addon/Goldfang/Quests.lua:2: [character]" in errs


def test_the_history_reads_the_games_quest_data_the_same_way(tmp_path):
    # 2026-12-04: release/Quests.lua committed for the build server has the Classic NPC with the owner's first name; the
    # history check read it as the owner and stopped every update. An earlier version of the game's data: only the whole
    # name counts there; any other file's earlier version with the part alone still fails
    import subprocess
    root = tree(tmp_path, {"CREDITS.md": CREDITS, "release/Quests.lua": '"10062@A@Grimble Example@10:74,46"\n'})
    git = lambda *a: subprocess.run(["git", *a], cwd=root, check=True, capture_output=True,
                                    env={**__import__("os").environ, "GIT_AUTHOR_NAME": "Vzi", "GIT_AUTHOR_EMAIL": "n@x.invalid",
                                         "GIT_COMMITTER_NAME": "Vzi", "GIT_COMMITTER_EMAIL": "n@x.invalid"})
    git("init", "-q")
    git("add", "-A")
    git("commit", "-q", "-m", "one")
    (root / "release/Quests.lua").write_text('"10063@A@Someone Else@10:74,46"\n', encoding="utf-8")
    git("commit", "-q", "-am", "two")
    errs = "\n".join(P.scan(root, PRIVATE, P.credits_names(CREDITS))["errors"])
    assert ".git" not in errs, errs
    (root / "notes.txt").write_text("thanks Example\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "three")
    (root / "notes.txt").write_text("thanks\n", encoding="utf-8")
    git("commit", "-q", "-am", "four")
    errs = "\n".join(P.scan(root, PRIVATE, P.credits_names(CREDITS))["errors"])
    assert ".git: [owner name] in an earlier version of a file" in errs


def test_no_source_file_holds_control_characters():
    """a NUL in Tracker.lua made git and every search take the guide box's file for a binary one (its changes showed
    nowhere), and a backspace in questdb.py's pattern, meant as \\b, never matched (2026-12-22)"""
    import subprocess
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    files = subprocess.run(["git", "ls-files", "addon", "wowgold", "tools", "server", "site", "tests"], cwd=root,
                           capture_output=True, text=True).stdout.split("\n")
    exts = (".lua", ".py", ".js", ".css", ".html", ".toc", ".xml", ".conf", ".md")
    bad = [f for f in files if f.endswith(exts) and (root / f).exists()
           and set((root / f).read_bytes()) & (set(range(32)) - {9, 10, 13})]
    assert not bad, bad


def test_what_is_committed_would_pass_the_public_check(tmp_path):
    """2026-12-22, the review: a comment said a figure had been another addon's alone, which stops the release, and only
    on the day of it. Your own names and keys are looked for then; the rest is looked for here"""
    import subprocess

    import pytest
    try:
        from tools import make_public_repo as M
        M._extract(tmp_path)
    except (OSError, ImportError, subprocess.CalledProcessError):
        pytest.skip("not a git checkout")
    assert P.check(tmp_path, private={})["errors"] == []
