# logicctl

Look at, mix, finish and bounce Logic Pro projects from the command line, on macOS with Logic
Pro 13.0. Made for a coding agent and its user: every command prints a few lines a person can
read at a glance, and nothing of yours is ever clicked, saved or replaced behind your back.

Today it can **look at a project**. Step by step it learns mix moves (levels and note pads), the
Mastering Assistant, finishing a song, and bouncing: the design is in `docs/DESIGN.md`.

## Install

Needs [uv](https://docs.astral.sh/uv/). From a checkout of this repository:

```bash
cd cli/logicctl
uv venv .venv
uv pip install --python .venv -e ".[dev]"
.venv/bin/logicctl --help
```

The command is then `.venv/bin/logicctl` (symlink it where you like).

macOS must let the app this runs in (Terminal, or the app your agent runs in) use accessibility,
the first time `look` runs: System Settings › Privacy & Security › Accessibility. The only
dependency is [logicxkit](https://github.com/phierceweb/logicxkit) 0.17.0, which reads and writes
project files.

## Commands

### `logicctl status`

Is Logic running, what has it open, is a question on screen. Never launches Logic and opens
nothing.

```
Logic: running
open: /Users/me/Music/Song.logicx — unsaved changes
question on screen: none
screen: unlocked
accessibility: allowed
RESULT Logic running, 1 project open, 1 with unsaved changes
```

### `logicctl show <project.logicx>`

What the project holds, read from the file in under a second. No Logic.

```
Song.logicx — Logic Pro 13.0 (7801), saved 2026-11-28 21:07, 48 kHz
audio tracks (8):
  Full track       Audio 1       -12.0 dB  pan C  muted  1 region, bar 1.27, 198.0 s
  Arpeggiator      Audio 2       -12.0 dB  pan C  1 region, bar 1.27, 198.0 s   Channel EQ, WsFy/Tk25 (side chain: Synth Lead)
stereo out: 0.0 dB, Mastering Assistant
not handled: 2 tracks (Bass MIDI, Keys)
tempo: 120.0 bpm at bar 1, 40 tempo events; 4/4; key F minor
markers: 5
note pad: 20 lines, first "oktodrop mixing recipe"
warnings: 1 audio file missing (Old.wav); 5 third-party plug-in slots, listed by code (--check-plugins names the ones this Mac does not list)
RESULT Song: 8 audio tracks, 2 tracks not handled, 2 warnings
```

- Tracks whose channel is not an audio channel are listed as not handled and never changed.
- A third-party plug-in is named by its manufacturer and component code (as `WsFy/Tk25`). With
  `--check-plugins` the ones this Mac does not list are named too; that reads the system's Audio
  Unit list with `auval -l`, which opens nothing and can be incomplete. When that list cannot be
  read, the warnings say so and `show` exits 1.
- `--regions` lists every audio region, `--markers` every marker, `--note-pad` prints the note pad.
- `--json` prints the same information as one JSON object, all of it whatever the flags.

### `logicctl look <project.logicx>`

What Logic itself shows: it opens the project in Logic, reads, and closes it without saving. It
takes Logic over for about half a minute.

```
Logic: opening Song (Logic is taken over for about half a minute)
chords: 95 on the chord track, key F Minor
tempo: 120.0 bpm at bar 1
locators: cycle on
mastering assistant: on
note pad: 20 lines, first "oktodrop mixing recipe"
volumes as Logic shows them: Full track -12.0 dB, Arpeggiator -12.0 dB, …
closed without saving; the bundle is unchanged
RESULT Song: read in Logic; nothing is open
```

`--note-pad` prints the note pad; `--json` prints one object.

## What every command promises

- Its last line is `RESULT …`.
- It exits 0 when it did what was asked, 1 when it did it partly (the line says what is missing),
  and 2 when it did nothing (the line says why).
- Nothing is clicked that belongs to you. A question already on screen, or any project with
  unsaved changes, makes `look` refuse without opening anything. A project that was open without
  changes stays open, and the line says so.
- Nothing is written. A project's files are compared before and after `look`: the line
  `the bundle is unchanged` is printed only when they are the same.
- Logic needs to be in English: menus and buttons are found by their titles.

## When it fails

| Message | What to do |
|---|---|
| `refused, nothing was opened (Logic has a window of its own on screen …)` | Answer Logic's question by hand, then rerun. |
| `refused, … (Logic has … open with unsaved changes)` | Save or close that project by hand, then rerun. |
| `refused, … (the screen is locked)` | Unlock the Mac. |
| `refused, … (macOS does not let this app use accessibility)` | Allow the app under System Settings › Privacy & Security › Accessibility. |
| `cannot tell what Logic has open: …` | Logic runs but does not answer: macOS was not allowed to control it, or Logic is starting. |
| `cannot be read (…)` | The folder is not a project this version of logicxkit reads (an older Logic's file, or a damaged one). |
| `… not read (gave up waiting …)` in `look` | Logic's interface changed, or something is on screen. The other readings are still printed; exit 1. |

## Testing

```bash
cd cli/logicctl
.venv/bin/python -m pytest -q
```

`121 passed, 3 deselected`: the three that drive Logic for real are left out by default (below).
The tests that read a real project take the fixture `tests/fixtures/tiny.logicx`, or the project
named in `LOGICTOOL_TEST_PROJECT` when it is set; without either they are skipped and say so.
With a real project the count is the same:

```bash
LOGICTOOL_TEST_PROJECT="/path/to/a real project.logicx" .venv/bin/python -m pytest -q
```

**The fixture**, `tests/fixtures/tiny.logicx`, holds two audio tracks, each with one region of a
second of `sine.wav` (the wave is in the bundle, `Media/Audio Files/sine.wav`), and no note pad.
Logic Pro 13.0 wrote the track names `sine` and `Audio 2` when it was made on this Mac, and
`logicctl show` on it ends with `RESULT tiny: 2 audio tracks, 0 tracks not handled, 0 warnings`.
`tests/test_fixture.py` says what Logic wrote: if Logic writes other names when the fixture is
made again, change the test to what Logic wrote, and say so in the commit.

The fixture is made once, by hand, since Logic 13 cannot make a project from a script:

1. `.venv/bin/python tests/make_fixture.py` writes the wave, `sine.wav`, into a new folder under
   the system's temp folder (or into the folder given as its argument) and prints where it is.
2. In Logic: File › New, with two audio tracks (in the Create New Track panel: Audio, "Number of
   tracks to create" 2, Create). Put a second of the wave on each track as one region: drag the
   file onto a track. File › Save: name the project `tiny`, save it into
   `cli/logicctl/tests/fixtures/`. File › Close Project.

Of what Logic writes at a save, the repository keeps what it needs to open the project (the
project file with its metadata and display state, `Resources/ProjectInformation.plist`, the wave);
the window image and the file backups are left out.

The tests that drive Logic for real are left out by default. They take it over for about a
minute each, so nobody should type or click meanwhile:

```bash
LOGICTOOL_LIVE=1 LOGICTOOL_TEST_PROJECT="/path/to/a real project.logicx" .venv/bin/python -m pytest -m live
```

## Limits

- Audio tracks only. MIDI and software instrument tracks are listed, not handled.
- Logic Pro 13.0 in English, on macOS. Other versions are untested.
- `logicxkit` is pinned to exactly 0.17.0: this package uses its internals.

## Licence

The repository's licence (PolyForm Noncommercial 1.0.0) covers this package. `logicxkit` is
Apache-2.0.
