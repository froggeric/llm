"""Pieces of project data, built by hand, for tests that must not need Logic."""
import shutil
import struct
import subprocess

from logicxkit.logic.services.stream.stream import reassemble

# the 24-byte file header of a ProjectData: the signature, the format word of Logic 13.0, zeros
FILE_HEADER = bytes.fromhex("2347c0ab") + struct.pack("<H", 2514) + bytes(18)


def record(tag: bytes, payload: bytes) -> bytes:
    """A record as ProjectData holds them: a 36-byte header, then the payload."""
    return (tag + struct.pack("<H", 1) + bytes(8) + struct.pack("<HHH", 0xFFFF, 0xFFFF, 0xFFFF)
            + struct.pack("<I", 2) + struct.pack("<HH", 2, len(payload) & 0xFFFF)
            + struct.pack("<I", len(payload)) + bytes(4) + payload)


def note_pad_record(rtf: bytes) -> bytes:
    """The note pad's record: a 98-byte prefix (its length, the offset 98, the length), then the RTF."""
    size = 98 + len(rtf)
    return record(b"qSxT", struct.pack("<I", size) + bytes(11) + struct.pack("<II", 98, size)
                  + bytes(75) + rtf)


def short_notes_record() -> bytes:
    """The short qSxT record Logic writes before the note pad; it carries no text."""
    return record(b"qSxT", struct.pack("<I", 99) + bytes(95))


def data_stream(*records: bytes) -> bytes:
    return reassemble(FILE_HEADER, list(records))


def clone_tree(source, target) -> None:
    """Copy a bundle: a clone on APFS (no space), a plain copy elsewhere."""
    target.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(["cp", "-c", "-R", str(source), str(target)], capture_output=True)
    if result.returncode:
        shutil.copytree(source, target)
