"""A project's note pad (Logic's View › Note Pads), as its ProjectData holds it."""
from __future__ import annotations

from dataclasses import dataclass

from logicxkit.logic.services.song.rtf import rtf_text
from logicxkit.logic.services.stream.stream import HEADER, project_records

NOTES_TAG = b"qSxT"      # the record that holds a note pad


@dataclass(frozen=True)
class NotePad:
    text: str

    @property
    def lines(self) -> list[str]:
        """The lines that carry words, with tabs, non-breaking spaces, bullets and doubled
        spaces made single spaces."""
        out = []
        flat = self.text.replace("\t", " ").replace("\u00a0", " ").replace("\u2043", " ")
        for line in flat.splitlines():
            line = " ".join(line.split())
            if line:
                out.append(line)
        return out

    @property
    def line_count(self) -> int:
        return len(self.lines)

    @property
    def first(self) -> str:
        return self.lines[0] if self.lines else ""


def read_note_pad(data: bytes) -> NotePad | None:
    """The note pad of a project's data, or None when the project has none.

    Logic writes a short qSxT record without text before the one that holds the note pad,
    so only a record whose payload carries RTF counts."""
    for record in project_records(data):
        if record.tag != NOTES_TAG:
            continue
        payload = record.raw[HEADER:]
        start = payload.find(b"{\\rtf")
        if start >= 0:
            return NotePad(rtf_text(payload[start:]))
    return None
