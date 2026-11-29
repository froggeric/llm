"""The script that finishes the fixture: run here on temp folders, with its commands replaced."""
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import make_fixture

LOGICXKIT = str(Path(sys.executable).with_name("logicxkit"))


def stand_in_for_run(monkeypatch, tmp_path) -> list[list[str]]:
    """make_fixture on temp folders, its two commands replaced: what it started comes back."""
    tiny = tmp_path / "tiny.logicx"
    tiny.mkdir()
    monkeypatch.setattr(make_fixture, "TINY", tiny)
    monkeypatch.setattr(make_fixture, "SINE", tmp_path / "sine.wav")
    started = []

    def run(argv, **options):
        started.append(list(argv))
        if argv[1:3] == ["logic", "regions"]:
            (Path(argv[argv.index("--out") + 1]) / "tiny.logicx").mkdir()
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(make_fixture, "subprocess", SimpleNamespace(run=run))
    return started


def test_the_script_starts_logicxkit_next_to_the_interpreter(monkeypatch, tmp_path):
    """Nothing puts the venv's bin folder on PATH: the command is taken from beside the Python
    that runs the script, or the script cannot run as its docstring says."""
    started = stand_in_for_run(monkeypatch, tmp_path)
    assert make_fixture.main() == 0
    assert [argv[0] for argv in started] == [LOGICXKIT, sys.executable]
    assert (tmp_path / "tiny.logicx").is_dir() and (tmp_path / "sine.wav").is_file()


def test_the_command_exists_next_to_the_interpreter():
    assert os.access(LOGICXKIT, os.X_OK), LOGICXKIT
