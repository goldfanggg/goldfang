"""The dry run's Lua is sandboxed (2026-11-29, the security pass: a character "name" in the saved files, which any addon
can write, was pasted into Lua source in a runtime with os.execute, io and lupa's python bridge: code on the PC)."""
import pytest

pytest.importorskip("lupa.lua51")

from wowgold import dryrun as D


def test_no_files_programs_or_python_from_lua():
    L = D.runtime()
    for name in ("io", "package", "require", "dofile", "loadfile", "python"):
        assert L.execute(f"return {name}") is None, name
    assert L.execute("return os.execute") is None and L.execute("return os.remove") is None
    assert L.execute("return os.getenv") is None
    assert L.execute("return type(os.time())") == "number" and L.execute("return type(os.date('%Y'))") == "string"


def test_no_way_round_through_the_registry_bytecode_or_python_internals():
    # (2026-11-30, the second security pass: debug.getregistry()._LOADED still had os, io and python, and loadstring
    # took bytecode)
    L = D.runtime()
    assert L.execute("return debug.getregistry") is None and L.execute("return debug.getupvalue") is None
    assert L.execute("return debug.sethook") is None and L.execute("return string.dump") is None
    assert L.execute("return load") is None
    assert type(L.execute("return debug.traceback()")) is str
    f, err = L.execute("return loadstring(string.char(27) .. 'LuaQ')")
    assert f is None and "binary" in err
    assert L.execute("return loadstring('return 1 + 1')()") == 2
    # a Python object handed to Lua: no _ or __ names (the way to Python's internals)
    g = L.globals()
    g.MOCK.pyobj = object()
    ok, e = L.execute("return pcall(function() return MOCK.pyobj.__class__ end)")
    assert ok is False


def test_a_name_with_code_in_it_is_only_a_name():
    L = D.runtime()
    evil = "x', 'y' end; MOCK.pwned = true; --"
    D.identity(L, (evil, "Realm"), "Durotar' end; MOCK.pwned = true --")
    assert L.execute("return MOCK.pwned") is None
    assert L.execute("return (UnitName('player'))") == evil


def test_a_dry_run_still_runs():
    r = D.run(D.SRC, None, src=D.SRC)
    assert not r["errors"], r["errors"][:3]


def test_a_loaded_file_cant_talk_the_bytecode_check_round():
    # 2026-12-22, the PC security review: the check asked the globals type and string.byte, which a file can replace
    import lupa.lua51 as lupa
    made = lupa.LuaRuntime(encoding=None).eval(b"string.dump(function() return 'ran' end)")
    chunk = "".join(f"\\{b:03d}" for b in made)
    for lie in ("type = function() return 'x' end", "string.byte = function() return 0 end",
                "getmetatable('').__index = { byte = function() return 0 end }"):
        L = D.runtime()
        f, err = L.execute(f"pcall(function() {lie} end); return loadstring(\"{chunk}\")")
        assert f is None and "binary" in err, lie
