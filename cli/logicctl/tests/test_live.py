"""For real, in Logic: `LOGICTOOL_LIVE=1 .venv/bin/python -m pytest -m live`.

These tests take Logic over for about a minute each. Nobody should type or click meanwhile,
and no other run may be using Logic."""
import os

import pytest

from logicctl import cli, session

pytestmark = pytest.mark.live


@pytest.fixture(autouse=True)
def only_when_asked():
    if os.environ.get("LOGICTOOL_LIVE") != "1":
        pytest.skip("set LOGICTOOL_LIVE=1 to drive Logic for real")


def test_status_for_real(capsys):
    assert cli.main(["status"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] in ("Logic: running", "Logic: not running")
    assert out[-1].startswith("RESULT ")


def test_look_for_real(real_project, capsys):
    assert session.refusals(session.status()) == [], "Logic must be free for this test"
    before = session.bundle_digest(real_project)
    code = cli.main(["look", str(real_project)])
    out = capsys.readouterr().out.splitlines()
    assert code == 0, out                      # the whole output when it fails
    assert "closed without saving; the bundle is unchanged" in out
    assert out[-1] == "RESULT %s: read in Logic; nothing is open" % real_project.stem
    assert session.bundle_digest(real_project) == before
    assert session.open_state(real_project) == "closed"


def test_look_leaves_open_what_was_open(real_project, capsys):
    """Review focus 4, for real: a project that was open without changes stays open, and Logic
    still counts it as unchanged: the tool's Mixer window is closed again, and nothing is saved."""
    assert session.refusals(session.status()) == [], "Logic must be free for this test"
    logic = session.connect()
    session.open_project(logic, real_project)
    try:
        code = cli.main(["look", str(real_project)])
        out = capsys.readouterr().out.splitlines()
        assert code == 0, out                  # the whole output when it fails
        assert "left open: it was open before" in out, out
        assert out[-1] == "RESULT %s: read in Logic; it is still open, as it was" % real_project.stem
        assert session.document_state(real_project) == "open", (      # open, and not modified
            "Logic does not have the project as it was saved: %r" % (session.open_documents(),))
    finally:
        session.close_without_saving(logic, real_project)
    assert session.open_state(real_project) == "closed"
