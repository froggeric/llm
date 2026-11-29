#!/usr/bin/env python3
"""Write the wave of the test fixture: a second of sine wave, as sine.wav.

    .venv/bin/python tests/make_fixture.py [folder]

The wave goes into <folder>, or into a new folder under the system's temp folder when none is
given. This prints where it is and the steps left to take in Logic: tests/fixtures/tiny.logicx is
made by hand there (README, Testing), since Logic 13 cannot make a project from a script. Nothing
here writes into tests/fixtures/."""
import math
import struct
import sys
import tempfile
import wave
from pathlib import Path

WAVE = "sine.wav"
STEPS = (
    "The project is made by hand in Logic (README, Testing):",
    "1. File › New. In the Create New Track panel choose Audio, set \"Number of tracks to create\" "
    "to 2, press Create.",
    "2. Drag this wave onto each track, as one region: a second on each.",
    "3. File › Save. Name the project `tiny` and save it into cli/logicctl/tests/fixtures/.",
    "4. File › Close Project.",
)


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


def main(folder=None) -> int:
    """Write sine.wav into <folder> (a new folder under the system's temp folder when none is
    given), and print where it is and the steps left to take in Logic."""
    where = (Path(folder).resolve() if folder is not None
             else Path(tempfile.mkdtemp(prefix="logicctl-fixture-")))
    where.mkdir(parents=True, exist_ok=True)
    path = where / WAVE
    write_sine(path)
    print(path)
    print()
    print("\n".join(STEPS))
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 2:
        sys.stderr.write("usage: %s [folder]\n" % Path(sys.argv[0]).name)
        sys.exit(2)
    sys.exit(main(sys.argv[1]) if len(sys.argv) > 1 else main())
