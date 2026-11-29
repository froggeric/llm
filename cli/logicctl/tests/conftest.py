"""A real project to read: the one named in the environment, else the fixture made by hand."""
import os
from pathlib import Path

import pytest

from helpers import clone_tree

TINY = Path(__file__).resolve().parent / "fixtures" / "tiny.logicx"


def real_project_path():
    named = os.environ.get("LOGICTOOL_TEST_PROJECT")
    if named:
        return Path(named)
    return TINY if TINY.is_dir() else None


@pytest.fixture(scope="session")
def real_project():
    path = real_project_path()
    if path is None or not (path / "Alternatives").is_dir():
        pytest.skip("no real project to read: set LOGICTOOL_TEST_PROJECT to a .logicx folder, or make "
                    "tests/fixtures/tiny.logicx (README, Testing); got %s" % path)
    return path


@pytest.fixture
def project_copy(real_project, tmp_path):
    """A throwaway copy of the real project, under a name with a space: for tests that damage it,
    and for those that open it in Logic. An original is never damaged, never opened."""
    copy = tmp_path / "a copy.logicx"
    clone_tree(real_project, copy)
    return copy
