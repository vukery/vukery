# Versions and upgrades

vukery is before 1.0, and says so plainly. Here's how its versions are numbered,
what an upgrade can change, and how you find out before a machine does.

## How versions are numbered

Every push to `main` is a version, tagged (`v0.2.13`), with its own entry in the
[changelog](../changelog.md).

- **The last digit** (0.2.12 to 0.2.13): new things, and fixes. A game's code
  keeps working, but what it does can change where vukery's own rules change, and
  a game's specs can notice. When they can, the changelog entry says what to change.
- **The middle digit** (0.1 to 0.2): a change that breaks games, such as names
  that changed. The changelog lists each one, and
  [Coming from MPF](../getting-started/coming-from-mpf.md) keeps the names in one table.

There's no 1.0 yet. It waits until vukery is mature.

## Nothing changes quietly

- **An old name is refused, with its new one.** A renamed setting in a mode or
  in the config stops the machine and says what it's called now, and state read
  by its old name is an error that names the new one. A game never runs half
  upgraded.
- **Unknown settings are refused** in every section of the config, so a setting
  that was misspelled, or taken out, can't be ignored without anyone noticing.
- **The engine and its media controller check that they match.** They speak a
  versioned protocol (version 3 today), and the engine refuses a media controller
  that speaks another. Both come from the same vukery.

## Upgrading a game

A game says which vukery it runs in its `uv.lock`, so it keeps running the same
one until you move it:

```console
uv sync --upgrade-package vukery   # the latest
vuk you                            # its specs, before anything else
```

Read the changelog's entries between the two versions first, and run the specs
after. They play the game on virtual time, so they catch a changed rule before
the machine does. On a machine running [vukery-os](../running/vukery-os.md), **UPDATE** in the
[maintenance menu](../modes/built-in/maintenance.md#update) brings the game's newest
release, and the vukery its `uv.lock` names.
