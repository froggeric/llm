"""The fixture made by hand (README, Testing). These run once it exists; until then the other
tests take a real project from LOGICTOOL_TEST_PROJECT."""
from pathlib import Path

import pytest

from logicctl import cli
from logicctl.project import read_project

TINY = Path(__file__).resolve().parent / "fixtures" / "tiny.logicx"


@pytest.fixture
def tiny():
    if not TINY.is_dir():
        pytest.skip("make tests/fixtures/tiny.logicx by hand first (README, Testing)")
    return TINY


def test_the_fixture_holds_two_audio_tracks_with_a_second_of_sine(tiny):
    project = read_project(tiny)
    assert [track.name for track in project.tracks] == ["sine", "Audio 2"]    # what Logic 13.0 wrote
    for track in project.tracks:
        (region,) = project.regions[track.name]
        assert abs(region.seconds - 1.0) < 0.01 and region.file == "sine.wav"
    assert project.missing_files == []
    assert project.note_pad is None


def test_show_on_the_fixture(tiny, capsys):
    assert cli.main(["show", str(tiny)]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == (
        "RESULT tiny: 2 audio tracks, 0 tracks not handled, 0 warnings")
