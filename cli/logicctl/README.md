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

macOS must let the app this runs in (Terminal, or the app your agent runs in) use accessibility
before the first `look`: System Settings › Privacy & Security › Accessibility. Until it does,
`logicctl status` prints `accessibility: not allowed`, Logic running or not, and `look` refuses
without launching Logic. The only dependency is
[logicxkit](https://github.com/phierceweb/logicxkit) 0.17.0, which reads and writes project files.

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

With Logic not running, exit 0:

```
Logic: not running
screen: unlocked
accessibility: allowed
RESULT Logic is not running
```

When Logic runs but does not answer, a line that could not be read says so
(`question on screen: not read (…)`), and the last line is
`RESULT cannot tell what Logic has open: <reason>`, exit 2.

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
note pad: 20 lines, first 'oktodrop mixing recipe'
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
takes Logic over for about half a minute, or for a minute or two when Logic is not running (it
launches Logic).

```
Logic: opening Song (Logic is taken over for about half a minute)
chords: 95 on the chord track, key F Minor
tempo: 120.0 bpm at bar 1
locators: cycle on
mastering assistant: on
note pad: 20 lines, first 'oktodrop mixing recipe'
volumes as Logic shows them: Full track -12.0 dB, Arpeggiator -12.0 dB, …
closed without saving; the bundle is unchanged
RESULT Song: read in Logic; nothing is open
```

`--note-pad` prints the note pad; `--json` prints one object, whose `still_open` is `null` when
Logic does not say.

`mastering assistant: none in this project` when the project's file shows none on the Stereo Out:
the menu is not opened, since it would switch it on.

A menu is pressed only while the project's own window is the one in front in Logic: a menu acts
on whichever window is in front. Otherwise nothing is pressed and the reading says
`not read (… nothing was pressed)`.

The line before `RESULT` says what became of the project, and says only what Logic said:

- `closed without saving`: the tool opened the project, closed it, and Logic says it is closed.
  Said then, and only then. A run that failed before the tool could open the project, or that
  opened nothing: `nothing was opened`. A project open before the run and no longer:
  `it is no longer open: the tool closed nothing`.
- `left open: it was open before`: the project was open before the run and stays open. Or
  `it is still open, but Logic counts it as changed; nothing was saved`.
- `it may still be open in Logic (close it with "Don't Save")`: the tool opened the project, and
  Logic still lists it as open, or the close failed (`; the close failed (…)`).
- `Logic does not say whether the project is still open`: Logic did not answer after the close.
- When the line speaks of the bundle, it ends with `; the bundle is unchanged`,
  `; WARNING: files of the bundle changed`, or `; the bundle was not compared`.

`RESULT` says `read in Logic` only when a reading was made, and `nothing was read` when none was
(exit 2). A line `stopped: a window the tool did not open is on screen (…)` says a window ended
the readings: those not taken yet are `not read (stopped: …)`, and `RESULT` says `stopped, …`.
`read in Logic, then stopped, …` says a window was there once the project was closed. The windows
of the projects that were open before the run, and Logic's start screens, do not stop it; a
window of a project that was not open before the run does, and is named. A window the tool itself
opened and could not close stops it the same way, named as the tool's own:
`stopped: a window the tool opened could not be closed (…)`.

A reading that found nothing says so. `chords: none` is printed only of a Chord track that is
shown and empty: with none shown the line is
`chords: not read (LogicError: the Chord track is not shown)`, and likewise for
`the cycle area is not shown` and `the tempo is not shown`.

When `look` dies after its first line and before its own last line, or is stopped with Ctrl-C,
its last line says so and what may still be open:
`RESULT <project>: not done (<why>); it may still be open in Logic (close it with "Don't Save")`.
A `look` that died before it touched Logic ends with `; nothing was opened` instead. With
`--json` it is one object, with `still_open` `true`, `false` or `null`.

## What every command promises

- Its last line is `RESULT …`. A command that dies before its own last line ends with
  `RESULT <name>: not done (<why>)` and, for `look`, what may still be open: that line is the
  only one.
- It exits 0 when it did what was asked, 1 when it did it partly (the line says what is missing),
  and 2 when it did nothing (the line says why).
- Nothing is clicked that belongs to you. A question already on screen, or any project with
  unsaved changes, makes `look` refuse without opening anything, and so does a missing
  accessibility permission, before Logic is launched. No menu is pressed while the project's own
  window is not the one in front in Logic. A project that was open without changes stays open,
  and the line says so; other projects that were open are opened again afterwards.
- Nothing is written. A project's files are compared before and after `look`: the line
  `the bundle is unchanged` is printed only when they are the same.
- Logic needs to be in English: menus and buttons are found by their titles.

## When it fails

| Message | What to do |
|---|---|
| `refused, nothing was opened (Logic has a window of its own on screen …)` | A question of Logic's, or another window of its own (a plug-in window): close it by hand (a question: answer it), then rerun. |
| `refused, … (Logic has … open with unsaved changes)` | Save or close that project by hand, then rerun. |
| `refused, … (the screen is locked)` | Unlock the Mac. |
| `refused, … (macOS does not let this app use accessibility)`, `accessibility: not allowed` | Allow the app under System Settings › Privacy & Security › Accessibility. `status` shows the line, Logic running or not. |
| `refused, nothing was opened (Logic does not say whether it has this project open…)` | Logic did not answer the question asked before the run; nothing was touched (exit 2). Same fix as `cannot tell what Logic has open`. |
| `cannot tell what Logic has open: …`, `question on screen: not read (…)`, `refused, … (Logic is running but does not answer …)` | Logic runs but does not answer: macOS was not allowed to control it, or Logic is starting. |
| `not a Logic project folder` | Not a `.logicx` folder: check the path. |
| `cannot be read (…)` | The folder is not a project this version of logicxkit reads (an older Logic's file, or a damaged one). |
| `RESULT <project>: not done (…); it may still be open in Logic (close it with "Don't Save")` | `look` died before its own last line (exit 2), or was stopped with Ctrl-C (exit 130). Look at Logic; close the project with "Don't Save" if it is open. |
| `RESULT <name>: not done (…)` | A command died before its own last line (exit 2; 130 for Ctrl-C): the reason is in the line. A `look` that ends with `nothing was opened` touched nothing. |
| `RESULT …: nothing was read` | No reading was made: exit 2. The reason is in the lines: `not read (…)`, or `nothing was read (<why>)`. |
| `… not read (gave up waiting …)` in `look` | Logic's interface changed, or something is on screen. The other readings are still printed; exit 1, or 2 when nothing was read. |
| `… not read (LogicError: the Chord track is not shown)`, `the cycle area is not shown`, `the tempo is not shown` | The project's window does not show it (the Chord track hidden, or a view that has no cycle area or tempo display). Nothing is guessed; the other readings are still printed. Exit 1, or 2 when nothing was read. |
| `… not read (… nothing was pressed)` | A reading wanted to press a menu while another window was in front in Logic, or the project's own window was not there. Nothing was pressed, so no menu landed in a project of yours. The other readings are still printed; exit 1. |
| `mastering assistant: not read (LogicError: the on/off is not shown: …)` | The Mastering Assistant's window did not show whether the plug-in is on, the second time it was opened (its Reanalyze is disabled and its control has no value: off, or still analysing). Look at it by hand. |
| `… window has no close button: it was left open`, `gave up waiting for the … window to close` | The window `look` opened for that reading (the Mastering Assistant's, titled by its output: `Stereo Out`; the Mixer's) stays open: close it by hand. |
| `stopped: a window the tool did not open is on screen (…)` | A window of a project that was not open before the run (those of the projects open before the run do not count). Nothing was pressed in it: close it, then rerun. |
| `stopped: a window the tool opened could not be closed (…)` | A window `look` opened (the Mastering Assistant's) could not be closed, and is still on screen. It is the tool's own: close it by hand. Exit 1. |
| `stopped: the windows could not be checked (…)` | Logic's windows could not be read: the readings stop as at a window above. Check with `logicctl status`, then rerun. |
| `the Mixer is shown in the project's window, and was left there` | The Mixer opened inside the project's window: nothing was pressed, so it stays shown while the project is open. Exit 1. |
| `it may still be open in Logic (close it with "Don't Save")` | The tool opened the project, and Logic still lists it as open, or the close failed. Close it with "Don't Save". |
| `Logic does not say whether the project is still open` | Logic did not answer after the close. Look at Logic; close the project with "Don't Save" if it is open. Exit 1; 2 when nothing was read. |
| `not done: …` | The projects that were open before were not opened again, or the app in front was not put back. Do it by hand; exit 1. |
| `WARNING: files of the bundle changed` | A file of the project is not as it was before the run. Look at what changed; exit 1. |

## Testing

```bash
cd cli/logicctl
.venv/bin/python -m pytest -q
```

`162 passed, 3 deselected`: the three that drive Logic for real are left out by default (below).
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
minute each, so nobody should type or click meanwhile. They open a copy of a project, never an
original: a throwaway copy of the one named in `LOGICTOOL_TEST_PROJECT`, or of the fixture.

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
