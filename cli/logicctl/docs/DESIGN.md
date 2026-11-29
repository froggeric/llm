# logicctl: design

*Written 2026-11-29. The shape, the safety rules and step 1 were approved in conversation that
day, and the user approved this document the same day.*

## 1. Purpose

`logicctl` lets a coding agent, or its user in a terminal, work on Logic Pro projects of any
kind: look at them, make mix moves, finish a song, bounce and export. It works on audio tracks,
on macOS, with Logic Pro 13.0.

It comes in steps, each usable as soon as it lands:

| Step | What it adds |
|---|---|
| 1 | Look at a project, and the base every step stands on |
| 2 | Mix moves: levels and note pads, one project's settings carried onto others |
| 3 | The Mastering Assistant: its settings, its character, a new analysis |
| 4 | Finish a song: chords, tempo, locators, Mastering Assistant, save |
| 5 | Bounce and export: the project bounce with varispeed, stems, short extracts, loudness |
| 6 | More for mixing and mastering, as use shows what is missing |

This document describes the base and step 1. Steps 2 to 6 each get a design of their own before
they are built.

Out of scope until further notice: MIDI and software instrument tracks (listed, never changed),
other versions of Logic, other operating systems.

## 2. Shape

### 2.1 In the repository

```
cli/logicctl/
  pyproject.toml
  README.md              how to install and use it; the rules; troubleshooting
  docs/DESIGN.md         this document
  src/logicctl/
    cli.py               the commands, their output, their exit codes
    project.py           a project on disk
    notepad.py           the note pad
    session.py           Logic as it is: running, open, asking, locked, allowed
    ax.py                the accessibility core
    views.py             what Logic shows
  tests/                 the tests
    fixtures/            tiny.logicx: a small project the tests read
claude/skills/logic/
  SKILL.md
```

`cli/` is a new group in the repository, beside `mcp/`: command-line tools. The skill sits with
the other skills.

### 2.2 Three layers

- **File layer** (`project.py`, `notepad.py`): reads, and from step 2 on edits, a `.logicx` on disk.
  It stands on logicxkit 0.17.0 and never needs Logic. A read takes about a second.
- **App layer** (`session.py`, `ax.py`, `views.py`): Logic itself, through macOS accessibility and
  AppleScript: what it has open, opening a project, reading what it shows, closing it, and from
  step 3 on the Mastering Assistant and bouncing.
- **Commands** (`cli.py`): one command per job.

A job uses the file layer when that is enough, and the app layer only for what needs Logic: an
analysis, a bounce, or the answer to "what does Logic show?".

### 2.3 What a command promises

- It prints a few lines that can be read at a glance. `--json` prints the same information as one
  JSON object, for a machine.
- Its last line is `RESULT …`.
- It exits 0 when it did what was asked, 1 when it did it partly (the `RESULT` line says what is
  missing or was left alone), and 2 when it did nothing (refused or failed; the `RESULT` line says
  why).
- Every line is in English.

### 2.4 Dependencies and install

- Python 3.12 or newer. The standard library, and `logicxkit` pinned to exactly 0.17.0, because
  the tool uses that package's internals and a later version may move them. (logicxkit is
  Apache-2.0.)
- Installed with `uv tool install`, from a checkout of this repository or from GitHub; that gives
  the command `logicctl`. The exact commands go into the README once they have been tried.
- The skill is used by copying or linking `claude/skills/logic` into the skills directory.

## 3. Safety rules

These hold for every step. Each is enforced in the code, and the skill restates it.

| # | Rule | How it is enforced |
|---|---|---|
| S1 | A project is edited on disk only while Logic does not have it open, nor its backup. If Logic cannot be asked, nothing is written. | `session.py` asks Logic for its open documents before any write (from step 2 on). Step 1 has no write. |
| S2 | Nothing of the user's is ever clicked. | Before a command touches Logic, a question already on screen makes it refuse, and so does any open project with unsaved changes. |
| S3 | A window the tool did not open stops the tool. | While the tool works, any window other than the project's, Logic's progress window (titled "Logic Pro") and a help tag (the tooltip that follows the pointer, which Logic lists among its windows) makes it stop and leave everything as it is: nothing is pressed in that window, its own project is closed without saving, and the `RESULT` line names the window. Any other window of Logic's that the tool did not open is left as it is, named, and stops the run. One window is answered: while the tool's project is being opened, a "save?" prompt that Logic asks about another project gets Cancel, which changes nothing, and the run then stops and says so. A window the tool itself opened and could not close stops the tool too, named as the tool's own. |
| S4 | The tool closes only the project it opened, and saves nothing unless saving is the job. | A project that was open before the command stays open. Other projects that were open are opened again afterwards. Closing without saving answers the "save?" prompt with "Don't Save", for that one project. |
| S5 | No write without a way back. | The project as it was is kept as `<name>.logicx.old`, a clone that costs no space, the first time the tool writes it; an existing one is never replaced. A change is staged beside the project, compared with the original, and swapped in only when the comparison passes. (From step 2 on.) |
| S6 | Every change has a dry run that says exactly what would happen. | `--dry-run` on every command that writes. (From step 2 on.) |
| S7 | The last line says what was done, what was left alone, and what is still open in Logic. | The `RESULT` line. |
| S8 | Audio tracks and their channel strips only. | A track whose channel is not an audio channel is listed as not handled, and never changed. |
| S9 | Logic is taken over only while a command runs, and the command says so first. | A command of the app layer prints a first line naming the project and how long Logic is taken over. |

## 4. Step 1: look at a project

Three commands. None of them writes a project.

### 4.1 `logicctl status`

Asks Logic what it is doing. It never launches Logic.

```
Logic: running
open: /Users/me/Music/Song.logicx — unsaved changes
question on screen: none
screen: unlocked
accessibility: allowed
RESULT Logic running, 1 project open, 1 with unsaved changes
```

- Logic not running:

  ```
  Logic: not running
  screen: unlocked
  accessibility: allowed
  RESULT Logic is not running
  ```

  exit 0. Accessibility is read without Logic (`AXIsProcessTrusted`), so its line is printed
  whether or not Logic runs; `look` refuses, before it launches Logic, when it is not allowed.
- Logic running but not answering (macOS has not allowed control of it, or a call that hangs):
  a line that could not be read says so (`question on screen: not read (<reason>)`), and the last
  line is `RESULT cannot tell what Logic has open: <reason>`, exit 2.
- With a question on screen, Logic reports no documents. The `question` line quotes the question
  and the `RESULT` line counts it.

### 4.2 `logicctl show <project.logicx>`

Reads the file. Logic is not needed.

```
aquarium.logicx — Logic Pro 13.0 (7801), saved 2026-11-28 21:07, 48 kHz
audio tracks (8):
  Full track       Audio 1       -12.0 dB  pan C  muted  1 region, bar 1.27, 198.0 s
  Arpeggiator      Audio 2       -12.0 dB  pan C  1 region, bar 1.27, 198.0 s   Channel EQ, ChromaGlow, Trackspacer (side chain: Synth Lead), Wider
stereo out: 0.0 dB, Mastering Assistant
not handled: 2 tracks (Bass MIDI, Keys)
tempo: 120.0 bpm at bar 1, 14 tempo events; 4/4; key F minor
markers: 5
note pad: 20 lines, first 'oktodrop mixing recipe'
warnings: 1 audio file missing (Bass.wav); 2 third-party plug-in slots, listed by code (--check-plugins names the ones this Mac does not list)
RESULT aquarium: 8 audio tracks, 2 tracks not handled, 2 warnings
```

What it reads, and where from:

- **Tracks and their channels**: name, channel, fader, pan, mute and solo, output. Sends are not
  read yet.
- **Plug-ins**: every slot of each channel, in order. A native one by name. A third-party one by
  its manufacturer and component code (`WsFy/Tk25`): its Audio Unit name is not read. A side-chain
  input is named.
- **Tempo, time signature, key**: the tempo at bar 1, and how many tempo events the project has
  (more than one makes it a tempo map).
- **Regions and markers**: each audio region's name, position, length and file; the markers.
- **The note pad.**
- A path or a window title that macOS hands back in another Unicode form (decomposed, for
  accented and Greek letters) names the same project.
- **Warnings**: audio files the regions point to that are not there; third-party plug-in slots,
  listed by code (`--check-plugins` names the ones this Mac does not list, with a caveat when the
  system's Audio Unit list could not be read). A warning about an alternative saved by an earlier
  Logic is not built.

Flags: `--regions` lists every audio region, `--markers` every marker, `--note-pad` prints the
note pad. `--json` holds all of it whatever the flags.

### 4.3 `logicctl look <project.logicx>`

In Logic, under the rules of section 3.

```
Logic: opening aquarium (Logic is taken over for about half a minute)
chords: 95 on the chord track, key F Minor
tempo: 120.0 bpm at bar 1
locators: cycle on
mastering assistant: on
note pad: 20 lines, first 'oktodrop mixing recipe'
volumes as Logic shows them: Full track -12.0 dB, Pink noise -12.0 dB, …
closed without saving; the bundle is unchanged
RESULT aquarium: read in Logic; nothing is open
```

- Flags: `--note-pad` prints the note pad. `--json` holds all of it; its `still_open` is `null`
  when Logic does not say.
- Logic is launched when it is not running; the first line says so.
- A project that was open before, without changes, stays open: `left open: it was open before`,
  then `RESULT aquarium: read in Logic; it is still open, as it was`. The other projects that were
  open are opened again afterwards.
- Every file of the bundle is compared before and after: the line before `RESULT` ends with
  `; the bundle is unchanged` only when they are the same.
- The line before `RESULT` says what became of the project, and only what Logic said:
  `closed without saving` (only when the tool closed it and Logic says it is closed),
  `nothing was opened`, `left open: it was open before`, `it may still be open in Logic (close
  it with "Don't Save")`, or `Logic does not say whether the project is still open`.
- A reading Logic does not answer in time is `not read (…)` and the others are still printed: exit
  1, and 2 when no reading was made (`RESULT …: nothing was read`).
- A reading that cannot find what it reads is `not read (…)` too, and nothing is invented:
  `chords: none` only of a Chord track that is shown and empty, otherwise
  `not read (LogicError: the Chord track is not shown)`; likewise `the cycle area is not shown`
  and `the tempo is not shown`.
- A menu is pressed only while the project's own window is the window in front in Logic, since a
  menu acts on whichever window is in front. Otherwise nothing is pressed, and the reading is
  `not read (… nothing was pressed)`.
- The Mastering Assistant is read in the window that `Mix › Mastering Assistant…` opens, as soon
  as it is there. When that window does not show whether the plug-in is on (`Reanalyze` disabled
  and its control without a value: off, or still analysing), the window is closed and opened once
  more; when it shows nothing then either, the line is
  `mastering assistant: not read (LogicError: the on/off is not shown: …)`.
- A window the tool did not open stops the readings (`stopped: …`), except the windows of the
  projects that were open before the run and Logic's start screens. A window the tool itself
  opened and could not close stops them too, named as the tool's own. A Mixer window of the project
  that is open before is read where it is; otherwise the tool opens one and closes it.
- A run that dies before its own last line, or is stopped with Ctrl-C (exit 130), ends with one
  line as well: `RESULT aquarium: not done (<why>); it may still be open in Logic (close it with
  "Don't Save")`, or with `; nothing was opened` when `look` had not touched Logic. With `--json`
  it is one object.
- It refuses (exit 2), with the reason in the `RESULT` line, when a question is on screen, when a
  project is open with unsaved changes, when the screen is locked, when macOS does not allow
  accessibility (before Logic is launched), or when the folder is not a project.
- It needs Logic in English: menus and buttons are found by their titles.

### 4.4 What step 1 leaves out

- No command changes a project, saves one, or leaves one open that it opened.
- No summary over a folder of projects. That comes with step 2, which works on several projects.

## 5. Testing

- **Offline, always run.** `pytest` reads a small project in `tests/fixtures/`, and pieces of
  project data built in the test: the note pad record, the track listing, the text and JSON output
  of `show`, the `RESULT` line and the exit codes. The fixture, `tests/fixtures/tiny.logicx`, is
  made by hand in Logic once, since Logic 13 cannot make a project from a script: two audio tracks
  with a second of sine wave each (the README's Testing section has the steps). A test that needs a
  real project takes it, or else one named by `LOGICTOOL_TEST_PROJECT`; without either it is
  skipped. No offline test opens Logic or asks it anything: the calls that would are replaced,
  and the code around them runs as it is.
- **In Logic, opt-in.** `LOGICTOOL_LIVE=1` runs `status` and `look` for real. They take Logic
  over, so they run only when the user says Logic is free. `look` is run on a copy of the project,
  never on an original.

## 6. To find out when Logic is free

- How `look` behaves on a project without regions, with very many tracks, or in full-screen view.
- What Logic 13 shows when a project with a missing audio file is opened. It has not been
  recorded: a window of Logic's there stops `look` under S3 and is named in `stopped: …`; which
  window it is has to be seen in Logic.
- Whether `AXMainWindow`, which `look` reads before it presses a menu, names the project's window
  as expected while another app is in front.
- For step 3: the controls of the Mastering Assistant window, among them the character.
- For step 5, found on 2026-11-29: Logic Pro 13.0's scripting has no bounce command (its dictionary
  holds the thirteen commands of the standard suite and nothing else). The Bounce dialog
  (File › Bounce › Project or Section…) and the save panel behind its OK are exposed whole to
  accessibility, so a bounce is driven through them without a keystroke: the file name is set in
  the panel's "Save As" field, the folder is Logic's setting `defaultBouncePath` (the last one
  bounced into), and the file is then moved where it belongs. A bounce made that way matched the
  user's own bounce of a project: correlation 0.99999996, the difference 72 dB under the signal.
  The dialog keeps Logic's last used settings, which have to be read and checked every time.

## 7. What the later steps add

Each is designed on its own before it is built. In outline:

- **Step 2, mix moves:** `levels set`, `pan set`, `notepad set`, and `recipe apply`, which carries
  a reference project's faders and note pad onto others. All in the file layer, under S1, S5 and
  S6.
- **Step 3, Mastering Assistant:** `mastering show`, `mastering set --character …`, and
  `mastering analyze`, which re-analyses and waits for it.
- **Step 4, finish a song:** `finish`: chords, tempo, locators, Mastering Assistant and save, for
  a project whose song is an audio region named by the caller or found as the longest one.
- **Step 5, bounce and export:** `bounce` (with varispeed, for instance to 432 Hz),
  `export stems`, `extract` for short, level-matched extracts, and loudness readings. A project
  can carry varispeed switched on in its file, as the user's `aloha-oe` does: then its bounce is
  already retuned, and the command reports the state rather than changing it.
- **Step 6:** left open on purpose.

## 8. Documentation that changes with it

- The root `README.md` of the repository: a section on `logicctl`, and a line in its layout.
- `cli/logicctl/README.md`: install, commands, the rules, troubleshooting, limits.
- `claude/skills/logic/SKILL.md`: when to use it, the commands that exist, the rules, and where to
  read more.
