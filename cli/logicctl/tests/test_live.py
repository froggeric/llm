"""For real, in Logic: `LOGICTOOL_LIVE=1 .venv/bin/python -m pytest -m live`.

These tests take Logic over for about a minute each. Nobody should type or click meanwhile,
and no other run may be using Logic. They open a copy of the project (`project_copy`), never the
original: neither the one named in `LOGICTOOL_TEST_PROJECT` nor the fixture."""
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


def test_look_for_real(project_copy, capsys):
    assert session.refusals(session.status()) == [], "Logic must be free for this test"
    before = session.bundle_digest(project_copy)
    code = cli.main(["look", str(project_copy)])
    out = capsys.readouterr().out.splitlines()
    assert code == 0, out                      # the whole output when it fails
    assert "closed without saving; the bundle is unchanged" in out
    assert out[-1] == "RESULT %s: read in Logic; nothing is open" % project_copy.stem
    assert session.bundle_digest(project_copy) == before
    assert session.open_state(project_copy) == "closed"


def test_look_leaves_open_what_was_open(project_copy, capsys):
    """Review focus 4, for real: a project that was open without changes stays open, and Logic
    still counts it as unchanged: the tool's Mixer window is closed again, and nothing is saved."""
    assert session.refusals(session.status()) == [], "Logic must be free for this test"
    logic = session.connect()
    session.open_project(logic, project_copy)
    try:
        code = cli.main(["look", str(project_copy)])
        out = capsys.readouterr().out.splitlines()
        assert code == 0, out                  # the whole output when it fails
        assert "left open: it was open before" in out, out
        assert out[-1] == "RESULT %s: read in Logic; it is still open, as it was" % project_copy.stem
        assert session.document_state(project_copy) == "open", (       # open, and not modified
            "Logic does not have the project as it was saved: %r" % (session.open_documents(),))
    finally:
        session.close_without_saving(logic, project_copy)
    assert session.open_state(project_copy) == "closed"
