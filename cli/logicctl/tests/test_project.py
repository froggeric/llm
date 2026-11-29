from logicctl.project import bar_text, missing_plugins, pan_text, read_project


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
