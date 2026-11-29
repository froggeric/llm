#!/usr/bin/env python3
"""Finish the test fixture: a second of sine wave on both tracks of tests/fixtures/tiny.logicx.

    .venv/bin/python tests/make_fixture.py

`tiny.logicx` is made by hand in Logic first (README, Testing): an empty project with two audio
tracks, named Audio 1 and Audio 2, saved into tests/fixtures and closed. This writes
tests/fixtures/sine.wav and puts it on both tracks through logicxkit, then prints what the
fixture reads as."""
import math
import shutil
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures"
TINY = FIXTURES / "tiny.logicx"
SINE = FIXTURES / "sine.wav"
LOGICXKIT = str(Path(sys.executable).with_name("logicxkit"))    # beside this Python: PATH is not relied on


def write_sine(path: Path, seconds: float = 1.0, rate: int = 48000) -> None:
    with wave.open(str(path), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(rate)
        frames = bytearray()
        for i in range(int(seconds * rate)):
            value = int(8000 * math.sin(2 * math.pi * 440 * i / rate))
            frames += struct.pack("<hh", value, value)
        out.writeframes(bytes(frames))


def main() -> int:
    if not TINY.is_dir():
        sys.stderr.write("make %s first (README, Testing)\n" % TINY)
        return 2
    write_sine(SINE)
    staging = Path(tempfile.mkdtemp())
    try:
        subprocess.run([LOGICXKIT, "logic", "regions", str(TINY), "--out", str(staging),
                        "--audio", "Audio 1:1:%s" % SINE, "--audio", "Audio 2:1:%s" % SINE], check=True)
        built = staging / "tiny.logicx"
        if not built.is_dir():
            sys.stderr.write("logicxkit wrote no project\n")
            return 1
        shutil.rmtree(TINY)
        shutil.move(str(built), str(TINY))
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    subprocess.run([sys.executable, "-m", "logicctl.cli", "show", str(TINY)], check=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
