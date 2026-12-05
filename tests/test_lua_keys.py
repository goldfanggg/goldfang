"""Goldfang's data files load whatever the names in them (2026-11-29, the security pass: a character named "Zoë" or a
key "end" was written bare and broke the whole file)."""
import pytest

lupa = pytest.importorskip("lupa")

from wowgold.addon import lua_name, to_lua


def test_keys_that_arent_plain_names_are_quoted():
    t = lupa.LuaRuntime().execute("return " + to_lua({"Zoë": 1, "end": 2, "ok_key": 3, "1x": 4}))
    assert t["end"] == 2 and t["ok_key"] == 3 and t["1x"] == 4
    assert not lua_name("Zoë") and not lua_name("end") and lua_name("ok_key")
