# What it weighs

```console
vuk what weighs          # about how much memory the game takes on vukery-os
vuk what weighs --trim   # and makes what's bigger than it's drawn the size it's drawn at
```

Before picking the computer for a machine, ask what the game needs. `vuk what weighs` reads the
game's assets and adds up what they take once they're loaded, as the displays hold them, with
what every game takes besides. It says what computer that wants, and what would make it lighter:

```text
On vukery-os, grand-prix takes about 966 MB:

  the system        383 MB   Linux and vukery-os, X, and uv run
  the machine        43 MB   vuk us
  the screen        140 MB   the media controller: Python, pyglet and the fonts
  pictures (46)     167 MB   decoded, and on the graphics card
  sounds (241)      113 MB   decoded; 12 more stream
  videos (1)        120 MB   each its ffmpeg, opened ahead

A computer with 2 GB holds it comfortably (75% of it at most).

The biggest sounds, decoded (10 MB a minute):
      6 MB  at_the_track2.ogg
      ...

Bigger than they're drawn: at the largest display's size, 108 MB less.
     54 MB  death_save.mov 1280x720 → 800x450
      9 MB  flag-0.png 1620x971 → 800x480
      ...

vuk what weighs --trim makes them so (git has the originals).
```

It's an estimate, not a measurement: how big a file is on disk says little, so it counts what
each becomes.

- **A picture** is decoded, four bytes a pixel, and held twice: pyglet keeps it, and so do the
  graphics, as a texture. On the small computers vukery-os runs on, the graphics share the
  computer's memory.
- **A sound** is decoded to 16-bit stereo, about 10 MB a minute, whatever the file. Music
  doesn't count: a file over 1 MB streams from disk as it plays, and so does a track's with
  `is_preloaded: false`, until it's played. A long effect costs as much as its length, so
  trimming the silence off its end lightens it.
- **A video** has its `ffmpeg` running all the time, because the next showing of each is
  opened ahead. Decoding it takes memory for each pixel of the video's own size, not the size
  it's drawn at.
- **The rest** is the same for every game: Linux and vukery-os, X, `uv run`, `vuk us`, and the
  displays' Python, pyglet and fonts. It was measured on Grand Prix, vukery-os on a 4 GB Celeron
  N3350, where `vuk what weighs` comes within a few percent of what the machine used.

`vuk me`'s artwork (`assets/images/playfield` and `backbox`) isn't counted: the displays load
it only if a scene shows it.

**Comfortably** is three quarters of the computer's memory at most: the rest is for the kernel's
caches, and for what nobody counted.

## Bigger than it's drawn

A picture is drawn no bigger than the largest display, so one that's bigger costs memory and
shows nothing more. `--trim` makes each such picture the largest display's size (the same shape)
and each such video too (as H.264, its sound as it was), in place, then weighs the game again.
The originals are what git has: commit before trimming, and `git diff --stat` shows what it did.

On a HiDPI display, one with twice as many pixels along each side as its size says, a picture
twice the display's size is as sharp as the screen. Apple calls that Retina. Say so, and neither
`vuk what weighs` nor `--trim` will ask for less:

```yaml
displays:
  main:
    width: 800
    height: 480
    is_hidpi: true    # default: false
```

A scene can draw a picture bigger than its display (`Image(..., width=2)`, to move across it).
`vuk what weighs` doesn't read the scenes, so check that one before `--trim`.
