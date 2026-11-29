---
name: logic
description: Use when the user asks what a Logic Pro project on a Mac holds (tracks, faders, plug-ins, tempo, key, chords, locators, note pad, volumes, missing files), or whether Logic is free. Runs `logicctl status`, `logicctl show <project>` and `logicctl look <project>`. It looks and changes nothing.
---

# Logic Pro projects from the command line

`logicctl` looks at Logic Pro projects. Today it can look at a project; step by step it learns mix
moves, the Mastering Assistant, finishing a song and bouncing, which are designed and not built
yet. If `logicctl` is not on the PATH, `cli/logicctl/README.md` has the install commands. The
design is `cli/logicctl/docs/DESIGN.md`.

## Commands

| Need | Command | Takes Logic over |
|---|---|---|
| Is Logic running, what has it open, is a question on screen, is accessibility allowed | `logicctl status` | no |
| What a project holds (tracks, faders, plug-ins, tempo, key, regions, markers, note pad, missing files) | `logicctl show "<project>.logicx"` | no, under a second |
| The same as one JSON object | `logicctl show "<project>.logicx" --json` | no |
| Every region, every marker, the note pad in full | add `--regions`, `--markers`, `--note-pad` to `show` | no |
| Which third-party plug-ins this Mac does not list | add `--check-plugins` to `show` | no |
| What Logic itself shows: chords, key, tempo, locators, Mastering Assistant, note pad, volumes | `logicctl look "<project>.logicx"` | yes, about half a minute (a minute or two when Logic is not running: it is launched) |
| The same as one JSON object, or with the note pad in full | `logicctl look "<project>.logicx" --json`, `logicctl look "<project>.logicx" --note-pad` | yes, the same |

## Rules

The design's section 3 has all nine safety rules; each holds. These are the ones to act on.

1. **Before anything that opens Logic: `logicctl status`.** If it names a question on screen, a
   project with unsaved changes, or `accessibility: not allowed`, stop and tell the user. The tool
   refuses by itself: never work around a refusal, and never answer Logic's questions for the user.
2. **`show` reads the file and never opens Logic.** Use it first; use `look` only for what only
   Logic can tell (chords, what its interface shows) or to confirm what was written to a file.
3. **Say it before `look` runs:** "Logic will be taken over for about half a minute; please don't
   type or click." When `status` says Logic is not running, say that it will be launched, and
   taken over for a minute or two. Never run it while the user works in Logic, and never two Logic
   commands at once.
4. **Read the `RESULT` line first.** It is always the last line, when a command dies too. Exit 0
   did what was asked, 1 partly (the line says what is missing), 2 nothing (the line says why).
   Quote the line to the user.
5. **S3: a window the tool did not open stops the tool.** `stopped: …` in `look` names it. Nothing
   was pressed in that window: ask the user to close it, then rerun.
6. **S4: the tool closes only the project it opened, and saves nothing.** A project that was open
   before stays open (`left open: it was open before`); the other projects that were open are
   opened again afterwards.
7. **Audio tracks only.** Tracks listed under "not handled" are MIDI or software instrument
   tracks: leave them alone.
8. **Nothing is changed in step 1.** When commands that write exist (from step 2 on), each has
   `--dry-run`: run that first, read it to the user, and run it for real only when they agree.
9. **A project is changed only while Logic does not have it open**, and the project as it was is
   kept as a clone beside it.

## Reading the output

- `show`: a fader of `-12.0 dB`, `pan C` (centre), `muted`; `1 region, bar 1.27, 198.0 s` (where
  the region starts and how long it is); a plug-in named by code (`WsFy/Tk25`) is a third-party one;
  `not handled` counts the tracks that are not audio tracks; `warnings` names missing audio files.
- `look`: `note pad: 20 lines, first '…'`; `closed without saving; the bundle is unchanged` means
  nothing was written; `left open: it was open before` means the project stays open because the
  user had it open.
- A reading that says `not read (…)` failed and the others still printed: exit 1. When the
  `RESULT` line says `nothing was read`, no reading was made: exit 2. Tell the user which. A line
  that says `not read (… nothing was pressed)` means that another window was in front in Logic
  and no menu was pressed.

## When a project may still be open

When `look` ends with `it may still be open in Logic (close it with "Don't Save")`, in the line
before `RESULT` or in the `RESULT` line itself (also after `not done (…)`), the tool may have left
the project open. Tell the user exactly that: "Logic may have `<project>` open. Look at Logic, and
close it with "Don't Save" if it is." Do not run `look` again, and do not close anything in Logic
yourself, until they say it is closed.

## When it fails

The table in `cli/logicctl/README.md` ("When it fails") gives the fix for every message. The
common ones: a question on screen, another window of Logic's, or unsaved changes (the user
answers or closes), a locked screen, macOS not allowing accessibility for the app this runs in.
