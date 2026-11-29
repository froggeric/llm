import subprocess
from types import SimpleNamespace

import pytest

from logicctl import project as project_module
from logicctl.project import CannotSay, bar_text, missing_plugins, pan_text, read_project


def test_pan_and_bar_text():
    assert [pan_text(64), pan_text(0), pan_text(127), pan_text(70)] == ["C", "L64", "R63", "R6"]
    assert [bar_text(1.2727), bar_text(None)] == ["1.27", "?"]


def test_a_whole_project_reads(real_project):
    project = read_project(real_project)
    assert project.name == real_project.stem
    assert project.tracks, "the project has audio tracks"
    assert all(track.channel.startswith("Audio ") for track in project.tracks)
    assert project.stereo_out is None or project.stereo_out.channel.startswith("Output")
    assert project.tempo is None or project.tempo > 0
    assert project.tempo_events >= 1
    assert project.time_signature
    assert project.logic_version.startswith("Logic Pro")
    assert project.sample_rate in (44100, 48000, 88200, 96000, 176400, 192000) or project.sample_rate is None
    assert isinstance(project.others, list) and isinstance(project.markers, list)
    assert project.missing_files == []


def test_a_path_with_a_space(project_copy):
    assert read_project(project_copy).name == "a copy"


def test_a_deleted_audio_file_is_reported(project_copy):
    project = read_project(project_copy)
    with_file = [region for regions in project.regions.values() for region in regions if region.file]
    if not with_file:
        return                      # nothing to delete in this project: nothing to test here
    victim = project_copy / "Media" / "Audio Files" / with_file[0].file
    victim.unlink()
    assert with_file[0].file in read_project(project_copy).missing_files


def test_the_plug_in_check_answers_a_list(real_project):
    """Only as complete as the system's Audio Unit list: here just the shape is checked."""
    assert isinstance(missing_plugins(real_project), list)


# ---- the plug-in check against what auval -l lists ----

LISTED = ("aufx Tk25 WsFy  -  Wavesfactory: Trackspacer 2.5     (file:///Library/…) [AUv2]\n"
          "aufx PvWr PLVR  -  Polyverse Music: Wider     (file:///Library/…) [AUv2]\n")
TRACKSPACER, WIDER, NOVA = ("aufx", "Tk25", "WsFy"), ("aufx", "PvWr", "PLVR"), ("aufx", "Td5a", "Tdrl")


def a_runner(answer):
    """A stand-in for subprocess.run, as missing_plugins runs auval -l; answer: (exit code, output)."""
    def run(argv, **options):
        return subprocess.CompletedProcess(argv, answer[0], stdout=answer[1], stderr="")

    return run


def the_project_holds(monkeypatch, *components):
    """The project on disk is said to hold these third-party components: (type, subtype, maker)."""
    refs = [SimpleNamespace(component=one, native=False, name="%s/%s" % (one[2], one[1])) for one in components]
    monkeypatch.setattr(project_module, "first_project_data", lambda path: b"")
    monkeypatch.setattr(project_module, "project_plugins", lambda data: refs)


def test_the_plug_ins_this_mac_lists_are_not_missing(tmp_path, monkeypatch):
    the_project_holds(monkeypatch, TRACKSPACER, WIDER)
    assert missing_plugins(tmp_path / "Song.logicx", run=a_runner((0, LISTED))) == []


def test_a_plug_in_this_mac_does_not_list_is_named_by_its_maker_and_code(tmp_path, monkeypatch):
    the_project_holds(monkeypatch, TRACKSPACER, NOVA)
    assert missing_plugins(tmp_path / "Song.logicx", run=a_runner((0, LISTED))) == ["Tdrl/Td5a"]


def test_the_list_is_read_with_auval_l_and_nothing_else(tmp_path, monkeypatch):
    """`auval -l` opens no Audio Unit. `auval -a` opens every one, and crashes on macOS 27.2.1."""
    the_project_holds(monkeypatch, TRACKSPACER)
    asked = []

    def run(argv, **options):
        asked.append(list(argv))
        return subprocess.CompletedProcess(argv, 0, stdout=LISTED, stderr="")

    assert missing_plugins(tmp_path / "Song.logicx", run=run) == []
    assert [argv[1:] for argv in asked] == [["-l"]]


def test_when_the_list_cannot_be_read_nothing_is_said_of_the_plug_ins(tmp_path, monkeypatch):
    """Never "every plug-in missing": a non-zero exit, with or without output, and no output."""
    the_project_holds(monkeypatch, TRACKSPACER, NOVA, WIDER)
    for answer in ((139, ""), (1, LISTED), (0, "")):
        with pytest.raises(CannotSay):
            missing_plugins(tmp_path / "Song.logicx", run=a_runner(answer))


def test_without_auval_nothing_is_said_of_the_plug_ins(tmp_path, monkeypatch):
    the_project_holds(monkeypatch, TRACKSPACER)
    monkeypatch.setattr(project_module.shutil, "which", lambda name: None)
    with pytest.raises(CannotSay):
        missing_plugins(tmp_path / "Song.logicx", run=a_runner((0, LISTED)))
