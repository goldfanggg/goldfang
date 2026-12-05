"""What leaves the PC in error and bug reports is cleaned (wowgold.share.clean_error; 2026-11-29, the security pass)."""
import os

from wowgold.share import clean_error

BS = chr(92)   # a backslash


def test_folder_paths_with_spaces_and_network_shares_go_whole():
    p = BS.join(["C:", "Users", "Jane Doe", "AppData", "Local", "x.lua"])
    assert clean_error(p + ":12: attempt to index nil", []) == "<path>:12: attempt to index nil"
    unc = BS * 2 + BS.join(["NAS", "Users", "jane", "file.txt"])
    assert clean_error(unc + " failed", []) == "<path> failed"
    assert clean_error("saved to D:/Games/My WoW/WTF/x.lua", []).startswith("saved to <path>")


def test_battletags_emails_and_your_windows_name_go():
    assert clean_error("ask Ayla#12345 or mail a.b@c.com", []) == "ask <battletag> or mail <email>"
    user = os.environ.get("USERNAME") or os.environ.get("USER") or ""
    if len(user) >= 3:
        assert user.lower() not in clean_error(f"hello {user} there", []).lower()


def test_your_characters_and_the_addon_path_as_before():
    assert clean_error("Tarn did it", ["Tarn Ember"]) == "<character> did it"
    assert clean_error("Interface/AddOns/Goldfang/Guide.lua:120: oops", []) == "Interface/AddOns/Goldfang/Guide.lua:120: oops"
