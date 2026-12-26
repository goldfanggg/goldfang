"""Guards for share server lines a mutation run could break without any other test noticing."""
import json

from server import dash as D
from server.app import Store
from tests.test_dashboard import SECRET, _bundle, _install


def test_a_known_install_with_an_empty_token_is_refused(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    status, first = st.accept("tarn1", "", _bundle())
    assert status == 200 and first["token"]
    assert st.accept("tarn1", "", _bundle())[0] == 403
    assert st.accept("tarn1", first["token"], _bundle())[0] == 200


def test_a_dashboard_session_past_its_expiry_is_refused(tmp_path):
    st = Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    inst, token = _install(st)
    _, code = st.login_start(inst, token)
    _, got = st.login(json.dumps({"code": code["code"]}).encode(), ip="10.0.0.1")
    auth = "Bearer " + got["session"]
    expires = st.con.execute("SELECT expires FROM sessions").fetchone()[0]
    assert D.session_account(st.con, auth, expires, key=st.ip_key)
    assert D.session_account(st.con, auth, expires + 1, key=st.ip_key) is None
    assert st.me(auth, tmp_path / "pub", now=expires + 1)[0] == 401
