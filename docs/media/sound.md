# Sound

!!! note "What works"
    Sounds, sound pools and tracks, played by modes, mixed with MPF's rules
    (priorities, queueing, loops, fades, ducking) and played by the pyglet
    media controller, and by [shows](shows.md). Markers and the other MPF sound
    settings come later; vukery stops with an error if your config uses one.

## Sound files

**Every file in `assets/sounds/` is a sound,** named by its file name without
the extension: `assets/sounds/explosion.ogg` is the sound `explosion`. Use
`.ogg`, `.wav`, `.mp3` or `.flac`. vukery decodes everything but `.wav` with
the `ffmpeg` command (see [Getting started](../getting-started/index.md)): short
sounds once, into memory, and long ones (music, over 1 MB) as they play. A
sound that loops (`loops: -1`), short or long, goes around without a gap. `vuk what` says
whether `ffmpeg` is there; without it, only `.wav` sounds play (but for a long one that
loops).

**What's decoded is kept,** in `~/.cache/vukery/sounds/` (or `$XDG_CACHE_HOME`), so the
machine's next start doesn't decode it again: that takes about half a second a sound on a
small computer, minutes for a whole machine's. A sound that changes is decoded again, and what
hasn't been used for 30 days is forgotten. It's outside the game, so it's never copied or
committed with it; deleting it only makes the next start slow.

**A folder names the track:** `assets/sounds/music/theme.ogg` plays on the
`music` track. Files directly in `assets/sounds/` play on `effects`. A machine
that configures no tracks has those two, `music` and `effects`.

**Numbered files are a pool:** with `rev1.ogg`, `rev2.ogg` and `rev3.ogg`,
`self.play_sound("rev")` plays one of them at random.

**vukery has a sound of its own,** `mystery_tick`, a prize wheel's peg, which a
[mystery](../modes/mystery.md) plays on each tick as it spins. A game's own file by that
name plays in its place.

So most sounds need no configuration at all.

**A file that isn't there** (a `sounds:` entry's `file:`, or the file named for it) stops a
machine in production. In development and test it's a warning, and the sound plays as a
moment's silence, so it ends at once and its `events_when_stopped` post: a game whose media
aren't in its repo still runs (see [Environments](../running/index.md#environments)).

## Playing a sound

A mode plays a sound, or one of a pool's (MPF: `sound_player`):

```python
from vukery import Mode, on


class Base(Mode):
    @on.switch("s_bumper_1")
    def bumper(self):
        self.play_sound("bullet_ping_pool")

    def mode_start(self):
        self.play_sound("base_bgm", start_at=50)   # 50 seconds into the file
```

| Option | | MPF `sound_player` |
|---|---|---|
| `volume` | multiplies the sound's volume, up to full: `0.5` is half as loud, `2` twice | `volume` replaces it |
| `loops` | replaces its loops: `0` once, `-1` forever, `2` three times | `loops` |
| `priority` | added to its priority | `priority` |
| `start_at` | seconds into the file, the first time through | `start_at` |
| `delay` | seconds to wait before playing | `delay` |
| `max_queue_time` | replaces its `max_queue_time` | `max_queue_time` |
| `fade_in` | replaces its `fade_in`: seconds to come up to its volume | `fade_in` |
| `fade_out` | replaces its `fade_out`: seconds to go quiet when it's stopped | `fade_out` |
| `events_when_played`, `events_when_stopped` | replace its [events](#when-a-sound-starts-and-ends), as tuples | the same |
| `mode_end_action` | `"stop"` or `"stop_looping"`: what this play does as the mode stops, instead of the sound's own | the same |

**A list plays one of them at random,** `"name|3"` three times as likely, as a pool's members
are weighed. Where an MPF pool had a condition on a sound (`sound{current_player.x==4}`), the
game builds the list with `if`s:

```python
lines = ["pit_crew_1", "pit_crew_2|2"]
if self.player.laps_led == 4:
    lines.append("pit_crew_leader")
self.play_sound(lines)
```

`self.stop_sound("base_bgm")` stops it (or whatever a pool played under its
name), over its `fade_out`; `self.stop_sound("base_bgm", fade_out=0.75)` takes
another. One still waiting on its `delay` doesn't play.
`self.stop_sound(track="voice")` stops every sound on a track, whichever mode
played it (MPF's `track_player` `stop_all_sounds`), when a mission's time runs
out; `self.stop_sound(track="__all__")` stops every sound on every track, music
too (MPF's `__all__`), as the lights go out. **When a mode stops, its sounds stop** or finish the loop they're on,
as each sound's `mode_end_action` says, and its delayed sounds don't play.

`self.set_sound_volume("base_bgm", 1.2)` changes how loud it is while it
plays: its own volume times that, up to full. A loop that builds as the
player gets closer. The next time it's played, it has its own again.

### What things sound like

A switch or an event that just plays a sound needs no handler: a mode's
`sounds` table says what it sounds like while the mode runs (MPF's
`sound_player`), as its `scoring` table says what it scores:

```python
class GreenFlag(Mode):
    priority = 2000
    sounds = {
        "sw_tag_slings": "boing",              # a switch tag: any switch tagged slings
        "s_inlane2": "swoop",                  # a switch
        "race_switches": "rev",                # a switch group: each of its switches
        "chain_complete": "fly_by",            # an event
        "sw_tag_bell": None,                   # quiet: the pit's bell isn't heard
        "sw_tag_pops": lambda mode: mode.machine.random.choice(NOTES),   # picked as it's hit
    }


class RedLine(Mode):
    priority = 3000
    sounds = {"race_switches": None}           # quiet: it makes its own
```

- **A hit plays one sound: the highest running mode's.** A mode with an entry
  for it plays that, and no mode under it plays anything. `None` is quiet.
- **For a switch, a mode looks it up by its name, then its tags
  (`sw_<tag>`), then the switch groups it's in.** So Red Line's
  `race_switches` quiets Green Flag's slings, whichever key each uses; and
  within Green Flag, a sling's tag entry comes before the group's.
- **A function of the mode** picks the sound as it's hit, or `None`.
- **Any other key is an event.**
- **The sound is the mode's own,** as if it had played it: it stops with
  the mode, as its `mode_end_action` says. A sound with options (a volume, a
  delay, loops) is played from a handler.

### A mode's music

A mode's music is declared on it, like its `scoring`. **Only the highest running
mode's music is heard:** a multiball's takes over from the race's as it starts,
and the race's comes back as it ends. No mode stops another's music, or knows
it's there.

```python
from vukery import Mode, Music


class GreenFlag(Mode):
    priority = 2000
    music = Music("blinding_lights", after=6)   # once the countdown's over


class Grooveline(Mode):
    priority = 3000
    music = Music("groove_thing")                # instead of blinding_lights, while it runs


class RedLine(Mode):
    priority = 4000
    music = Music()                              # none: quiet, and the race's with it
```

| Option | | Default |
|---|---|---|
| `after` | seconds to wait each time it's to be heard: the mode starting, or one above it stopping | `0` |
| `start_at` | seconds into the file, or a function of the mode (`lambda mode: ...`) | `0` |
| `resume_at` | seconds into the file when it comes back, if not `start_at` | `start_at` |
| `priority` | added to the sound's own, as `play_sound`'s | `0` |
| `volume` | 0.0 to 1.0, times the sound's own, as `play_sound`'s | the sound's own |

It loops until its mode stops, or a mode above it has music (or `Music()`, for
quiet). Of two modes at the same priority, the one that started last is heard.
On the mode, `self.music.is_heard` says whether it is. Anything else that loops
through a mode (a crowd, the sea) is a `play_sound` with `loops=-1`.

**Music that starts on an event** (a step of an intro's show, in MPF) is a small
mode of its own, holding only the `Music`, started by that event (`start_on`)
at a priority above the mode it plays for, and stopped with it (`stop_on`).

```python
class HeistMusic(Mode):
    priority = 310                    # above the heist's own, 300
    start_on = "heist_intro_done"
    stop_on = "mode_heist_stopped"

    music = Music("heist_theme")
```

### Crossfades

Stop one sound and play another, each with a fade:

```python
self.stop_sound("engine_start", fade_out=0.75)
self.play_sound("engine_idle", loops=-1, fade_in=0.75)
```

**A sound that's fading out has given up its place,** so this works on a track
that plays one sound at a time too: the new song doesn't wait for the old one.
A fade out is for a sound that's *stopped*; one that gets to its end just ends.

### When a sound starts and ends

A sound can post events as it's heard, and once it's over: a picture that
comes up with the callout, or a second callout after the first.

```python
def jackpot(self):
    self.play_sound(
        "jackpot",
        events_when_played=("jackpot_heard",),
        events_when_stopped=("jackpot_over",),
    )

@on.event("jackpot_heard")
def show_it(self):
    self.show_scene(jackpot)
```

They follow what's really playing, which the media controller knows: a callout
waiting for its track hasn't started, and one that never gets to play posts
neither. With no sound running, neither is posted, so **never let the rules
depend on them**: scores and modes shouldn't wait for a sound.

A sound's settings can name them too, with MPF's names.

**Markers** post events as a sound gets to a time in it, in seconds from the start of its file,
and `events_when_about_to_finish` posts `about_to_finish_time` seconds before it ends by itself:
music handing over to its next part, or a light show on the beat. Both are timed from when the
media controller says it's heard starting (the end from how long it has left, which the media
controller knows), and none are posted once it's over. They're settings of the sound:

```yaml
sounds:
  mission_theme:
    markers:
      - time: 12.5
        events: theme_chorus
      - time: 40
        events: theme_bridge, theme_lights
    events_when_about_to_finish: theme_ending
    about_to_finish_time: 2s
```

## Settings (YAML)

Only a sound that needs a setting (its volume, ducking, a priority…) is listed, in MPF's sections
and with MPF's names.

```yaml
sound_system:
  tracks:
    music:
      volume: 0.4
      simultaneous_sounds: 1
    effects:
      volume: 0.6
      simultaneous_sounds: 6
    voice:
      volume: 0.8
      simultaneous_sounds: 1

sounds:
  base_bgm:
    file: base_bgm.ogg        # in assets/sounds/; leave it out when the name is the file name
    track: music
    volume: 0.7
    loops: -1
    priority: 100
    mode_end_action: stop
  flash_score:
    file: flash-score-steve-it.ogg
    track: voice
    max_queue_time: 0.5s
    ducking:
      target: music
      attenuation: -5db
      release_point: 1s
      release: 6s

sound_pools:
  shot_and_ping_pool:
    type: random
    sounds:
      - gun_shot_distant_sfx|5    # weighs the pick: 5 times as likely as a weight of 1
      - bullet_ping_1_sfx
```

### Tracks (`sound_system: tracks:`)

| Setting | Default | |
|---|---|---|
| `volume` | `0.5` | 0.0 to 1.0, or decibels: `-6db` |
| `simultaneous_sounds` | `8` | how many sounds it plays at once |
| `is_preloaded` | `true` | load its sounds as the machine starts, so their first play isn't late |
| `ducking` | none | what its sounds turn down while they play: a sound's [`ducking`](#ducking) settings, for the whole track |

Without tracks, there are two: `music` and `effects`. A sound plays on
`effects` unless it says otherwise; with tracks of your own and no `effects`,
on `sfx` (an MPF game's name for it), or else the first track. `buffer`,
`frequency` and `channels` are accepted and left to pyglet.

### Sounds (`sounds:`)

| Setting | Default | |
|---|---|---|
| `file` | the sound's name | the file in `assets/sounds/` |
| `track` | `effects` | (or `sfx`, or the first track) |
| `volume` | `0.5` | 0.0 to 1.0, or decibels: `-6db`. 1.0 is the file as recorded: to play one louder, make the file louder (MPF amplifies past 1.0) |
| `priority` | `0` | decides who plays when a track is full |
| `loops` | `0` | `0` once, `-1` forever, `2` three times |
| `loop_start_at` | `0` | where each loop goes back to (`10.52s`): what's before it, an introduction say, is only heard the first time |
| `fade_in` | `0` | how long it takes to come up to its volume as it starts (`0.2s`) |
| `fade_out` | `0` | how long it takes to go quiet when it's stopped |
| `max_queue_time` | none (waits) | how long it may wait for a full track; `0`: play now or not at all |
| `simultaneous_limit` | none | at most this many of it play at once |
| `stealing_method` | `oldest` | one over the limit: `oldest` or `newest` stops that copy, `skip` doesn't play the new one |
| `mode_end_action` | `stop_looping` | `stop`, or `stop_looping` to finish the pass it's on |
| `ducking` | | turns another track down while it plays, below |
| `events_when_played` | none | posted as it's heard starting |
| `events_when_stopped` | none | posted once it's over |
| `markers` | none | a list, each a `time` in the file and the `events` posted as it gets there |
| `events_when_about_to_finish` | none | posted `about_to_finish_time` (default `0`) before it ends by itself |

### Ducking

| Setting | Default | |
|---|---|---|
| `target` | (required) | the track to turn down, or several (`music, levelup`) |
| `attack` | `10ms` | how long turning it down takes |
| `attenuation` | `1.0` | how far down: a volume or decibels (`-5db`) |
| `release_point` | `0` | how long before the sound ends to start turning it back up |
| `release` | `10ms` | how long turning it back up takes |

### Pools (`sound_pools:`)

| `type` | Which of its `sounds` plays |
|---|---|
| `random` (default) | any of them (`name\|3` weighs a sound) |
| `random_force_next` | any but the last one, so never the same one twice in a row |
| `random_force_all` | any that hasn't played yet, until they all have |
| `sequence` | each in turn |

The pool's `track` is accepted; each sound plays on its own track.

[Numbered files](#sound-files) are a `random` pool already. To change how
they're picked, give only the type:

```yaml
sound_pools:
  rev:                        # rev1, rev2 and rev3
    type: random_force_all
```

## How sounds are mixed

The engine decides what to play: a pool's pick, delays, and what stops when a
mode stops. The media controller mixes, as MPF's does:

- **A full track:** a new sound with a higher priority stops the
  lowest-priority sound playing; otherwise it waits up to its
  `max_queue_time`, and the highest priority waiting plays next.
- **A sound never waits behind itself.** On a full track, a sound that
  isn't let in by its priority stops the oldest copy of itself playing there
  and plays at once. A copy is the same sound, or any sound from the same
  pool. So a run of pop bumper pings stays on time with no settings: each
  hit pings, cutting off the oldest ring-out. It only queues behind *other*
  sounds. (vukery's choice: MPF queues it.)
- **`simultaneous_limit`** caps one sound below its track's limit, as in MPF:
  `simultaneous_limit: 2` keeps two pings at most, and `stealing_method`
  says which copy goes.
- **On time:** the media controller hands each sound to the mixer as its
  message arrives, not at the next frame.
- **Volume** is the sound's, times its track's, times any fade and ducking, times
  the machine's: the `volume` setting every machine has (0 to 20, full by
  default), which an operator changes in
  [maintenance](../modes/built-in/maintenance.md#adjustments). It's kept in
  MPF's `master_volume` machine variable, from 0.0 to 1.0.

**Who plays sound:** in `vuk me`, the dashboard. With `vuk us`, the first
display's media controller (`python -m vukery.mc . --display main --audio`),
or, for a machine without displays, one that only plays sound.

## Testing sounds

Specs check what was played, without a sound card:

```python
def it_pings_on_the_bumpers(game):
    game.start_game()
    game.switch("s_bumper_1")
    expect(game).to_have_played("bullet_ping_pool")     # any of the pool's sounds
    expect(game).not_to_have_played("base_bgm")
    expect(game.sounds()).to_equal(["bullet_ping_2_sfx"])  # what was picked, in order
```

`expect(game).to_have_played("name", times=2)` counts. `game.machine.media.random.seed(1)`
makes pool picks repeat from run to run.

In a spec, a sound with [events](#when-a-sound-starts-and-ends) is heard as
soon as it's played. `game.finish_sound("jackpot")` gets it to its end, and
`stop_sound` ends it too:

```python
def it_shows_a_picture_while_the_callout_plays(game):
    game.mode("base").jackpot()
    game.advance()
    expect(game.scene()).to_equal("jackpot")
    game.finish_sound("jackpot")
    expect(game).to_have_posted("jackpot_over")
```

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

| MPF | vukery |
|---|---|
| `sounds:`, `sound_pools:`, `sound_system: tracks:` | the same sections and settings (the ones above) |
| `sound_player: event: sound_name` | the mode's [`sounds`](#what-things-sound-like) table, `{"event": "sound_name"}`, or `self.play_sound("sound_name")` in a handler |
| `sound_player` `action: stop` | `self.stop_sound("sound_name")` |
| `track_player` `action: stop_all_sounds` | `self.stop_sound(track="voice")` |
| `track_player` `__all__:` `action: stop_all_sounds` | `self.stop_sound(track="__all__")` |
| `sound_player` `{condition}` | an `if` in the handler |
| a sound's or a `sound_player`'s `ducking:` (the music turned down under a voice line) | the sound's [`ducking`](#ducking) in `config/sounds.yaml`, or the whole track's |
| a pool's sound with a condition (`sounds: a{current_player.x==4}, b`) | `self.play_sound([...])`, the list built with `if`s |
| `assets: sounds:` and `sounds/` folders | `assets/sounds/`, every file a sound |
| track `events_when_played` and other track events | not yet |
| `simultaneous_limit`, `stealing_method` | the same |
| the `master_volume` machine variable | the same, set by the built-in `volume` setting |
| a full track queues another copy of a sound that's playing | it stops the oldest copy and plays (pools count as one sound) |
| `fade_in`, `fade_out` | the same, on the sound, or as it's played or stopped |
| a sound fading out keeps its place on its track | it gives it up: the next one starts right away |
| `events_when_played`, `events_when_stopped` | the same |
| `markers`, `events_when_about_to_finish`, `about_to_finish_time` | the same; a looping sound's end is after its last loop, and one looping forever never posts it |
| `events_when_looping`, `key` | not yet |
| pool types | the same; `random` unless you say, where MPF's is `sequence` |
