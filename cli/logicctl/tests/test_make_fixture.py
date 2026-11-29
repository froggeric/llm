"""The script that writes the fixture's wave, run here on temp folders. The project itself is
made by hand in Logic (README, Testing): nothing here builds one."""
import math
import struct
import tempfile
import wave
from pathlib import Path

import pytest

import make_fixture

FIXTURES = Path(make_fixture.__file__).resolve().parent / "fixtures"


def fixtures_as_they_are() -> dict:
    return {str(path.relative_to(FIXTURES)): (path.stat().st_mtime_ns, path.stat().st_size)
            for path in FIXTURES.rglob("*")}


@pytest.fixture
def fixtures_untouched():
    """Whatever the script is asked, tests/fixtures/ is as it was."""
    before = fixtures_as_they_are()
    yield
    assert fixtures_as_they_are() == before


@pytest.mark.usefixtures("fixtures_untouched")
def test_main_writes_the_wave_into_the_folder_given_and_says_what_is_left_to_do(tmp_path, monkeypatch,
                                                                               capsys):
    monkeypatch.chdir(tmp_path)
    assert make_fixture.main("a wave") == 0
    out = capsys.readouterr().out
    folder = tmp_path / "a wave"
    wave_path = folder / "sine.wav"
    assert out.splitlines()[0] == str(wave_path) and wave_path.is_file()
    assert sorted(path.name for path in folder.iterdir()) == ["sine.wav"]
    for words in ("File › New", "to 2", "`tiny`", "tests/fixtures/", "File › Close Project"):
        assert words in out, words


@pytest.mark.usefixtures("fixtures_untouched")
def test_main_without_a_folder_writes_into_a_new_folder_under_the_temp_folder(monkeypatch, capsys):
    with tempfile.TemporaryDirectory() as temp:
        monkeypatch.setattr(tempfile, "tempdir", temp)
        waves = []
        for _ in range(2):
            assert make_fixture.main() == 0
            waves.append(Path(capsys.readouterr().out.splitlines()[0]))
        assert [wave.is_file() for wave in waves] == [True, True]
    assert [wave.name for wave in waves] == ["sine.wav", "sine.wav"]
    assert waves[0].parent != waves[1].parent
    assert all(wave.parent.parent == Path(temp) for wave in waves)


def test_the_wave_is_a_stereo_second_of_a_440_hz_sine(tmp_path):
    wave_path = tmp_path / "sine.wav"
    make_fixture.write_sine(wave_path)
    with wave.open(str(wave_path), "rb") as source:
        assert (source.getnchannels(), source.getsampwidth(), source.getframerate(),
                source.getnframes()) == (2, 2, 48000, 48000)
        frames = struct.unpack("<%dh" % (2 * source.getnframes()),
                               source.readframes(source.getnframes()))
    left, right = frames[0::2], frames[1::2]
    assert left == right
    assert left[0] == 0 and 7999 <= max(map(abs, left)) <= 8000
    for i in (1, 27, 109, 2718, 47999):                   # a 440 Hz sine of amplitude 8000
        assert left[i] == int(8000 * math.sin(2 * math.pi * 440 * i / 48000))
