"""A project on disk: what it holds, read through logicxkit, without Logic."""
from __future__ import annotations

import contextlib
import datetime
import io
import json
import os
from argparse import Namespace
from dataclasses import dataclass
from pathlib import Path

from logicxkit.logic import _plugins_cmd
from logicxkit.logic._edit import first_project_data
from logicxkit.logic._plugins_cmd import project_plugins
from logicxkit.logic.services.mixer.levels import read_levels
from logicxkit.logic.services.project.manifest import read_manifest
from logicxkit.logic.services.regions.audio_regions import read_audio_regions
from logicxkit.logic.services.song.markers import read_markers
from logicxkit.logic.services.song.signature import Meter, read_signatures
from logicxkit.logic.services.song.tempo import read_tempo_events

from .notepad import NotePad, read_note_pad

BAR_1 = 38400            # the tick of bar 1


@dataclass(frozen=True)
class Plugin:
    name: str           # a native plug-in's name; another's manufacturer and component code
    native: bool
    side_chain: str | None = None      # the channel its side-chain input takes


@dataclass(frozen=True)
class Track:
    name: str
    channel: str        # the mixer's label: "Audio 4", "Output 1-2"
    fader_db: float | None
    pan: int            # 0 to 127; 64 is the centre
    muted: bool
    soloed: bool
    output: str | None
    plugins: tuple[Plugin, ...]


@dataclass(frozen=True)
class Region:
    name: str
    track: str
    start_bar: float | None
    seconds: float | None
    file: str | None


@dataclass(frozen=True)
class Marker:
    name: str
    bar: float | None


@dataclass
class Project:
    path: Path
    logic_version: str
    sample_rate: int | None
    saved: datetime.datetime
    tempo: float | None         # at bar 1
    tempo_events: int
    time_signature: str | None
    key: str | None
    tracks: list[Track]         # the audio tracks
    others: list[str]           # every other track: not handled
    stereo_out: Track | None
    regions: dict[str, list[Region]]
    markers: list[Marker]
    note_pad: NotePad | None
    missing_files: list[str]
    third_party_slots: int

    @property
    def name(self) -> str:
        return self.path.stem


def pan_text(pan: int) -> str:
    """'C' at the centre, else how far left or right: 'L12', 'R40'."""
    offset = pan - 64
    return "C" if offset == 0 else ("L%d" if offset < 0 else "R%d") % abs(offset)


def bar_text(bar: float | None) -> str:
    return "?" if bar is None else ("%g" % round(bar, 2))


def missing_audio_files(project: Path, data: bytes, track_count: int | None) -> list[str]:
    """The audio files the regions point to that are not there."""
    missing = set()
    for region in read_audio_regions(data, track_count):
        if region.file is None:
            continue
        name, folder = region.file.name, region.file.folder or ""
        candidates = [Path(project, "Media", folder, name), Path(project, "Media", name)]
        if os.path.isabs(folder):
            candidates.append(Path(folder, name))
        if not any(candidate.is_file() for candidate in candidates):
            missing.add(name)
    return sorted(missing)


def missing_plugins(project: Path) -> list[str]:
    """Third-party plug-ins this Mac does not list, as logicxkit reads the system's Audio Units.
    Slow the first time (it scans the Audio Units), and only as complete as that list is."""
    args = Namespace(project=str(project), json=True, validate=False, rescan=False)
    with contextlib.redirect_stdout(io.StringIO()) as out:
        _plugins_cmd.cmd_plugins(args)
    lines = out.getvalue().splitlines()
    starts = [i for i, line in enumerate(lines) if line.lstrip().startswith(("[", "{"))]
    if not starts:
        return []                           # nothing to check: no third-party slot in the project
    report = json.loads("\n".join(lines[starts[0]:]))
    if isinstance(report, dict):
        report = [report]
    return sorted({slot["name"] for item in report for slot in item.get("slots", [])
                   if slot.get("status") in ("missing", "broken")})


def read_project(path: Path) -> Project:
    """Everything `show` prints about a project on disk."""
    path = Path(path)
    data = first_project_data(path)
    manifest = read_manifest(path)
    meta = manifest["metadata"]
    track_count = meta.get("tracks")
    channels = {c["owner"]: c for c in manifest["channels"]}
    levels = read_levels(data)
    plugins: dict[str, list[Plugin]] = {}
    third_party = 0
    for ref in project_plugins(data):
        plugins.setdefault(ref.channel, []).append(Plugin(ref.name, ref.native, ref.side_chain))
        third_party += not ref.native

    def strip(owner: int, name: str) -> Track:
        channel, state = channels.get(owner, {}), levels.get(owner, {})
        return Track(name, channel.get("label", "?"), channel.get("fader_db"), state.get("pan", 64),
                     bool(state.get("mute")), bool(state.get("solo")), channel.get("output"),
                     tuple(plugins.get(channel.get("label"), [])))

    tracks, others, stereo_out = [], [], None
    for track in manifest["tracks"]:
        one = strip(track["owner"], track["name"])
        if one.channel.startswith("Audio "):
            tracks.append(one)
        elif one.channel.startswith("Output"):
            stereo_out = one
        else:
            others.append(track["name"])

    events = read_tempo_events(data)
    up_to_bar_1 = [event for event in events if event.position <= BAR_1]
    tempo = (up_to_bar_1 or events)[-1].bpm if (up_to_bar_1 or events) else None
    times, keys = read_signatures(data)
    meter = Meter(times) if times else None
    signature = "%d/%d" % (times[0].numerator, times[0].denominator) if times else meta.get("sig")
    regions: dict[str, list[Region]] = {}
    for region in read_audio_regions(data, track_count):
        rate = region.file.rate if region.file else None
        regions.setdefault(region.track, []).append(
            Region(region.name, region.track, meter.bar(region.start) if meter else None,
                   region.frames / rate if rate else None, region.file.name if region.file else None))
    newest = max(path.glob("Alternatives/*/ProjectData"), key=lambda p: p.stat().st_mtime)
    return Project(
        path, meta.get("logic_version", "?"), meta.get("sample_rate"),
        datetime.datetime.fromtimestamp(newest.stat().st_mtime), tempo, len(events), signature,
        keys[0].name if keys else None, tracks, others, stereo_out, regions,
        [Marker(marker.name, meter.bar(marker.tick) if meter else None) for marker in read_markers(data)],
        read_note_pad(data), missing_audio_files(path, data, track_count), third_party)
