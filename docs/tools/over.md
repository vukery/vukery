# Replaying a game (`vuk over`)

A machine records every game it plays. `vuk over` pulls one onto your computer and plays it again
in the test environment, on virtual time, with your game's code: every switch changes when it did,
and every random pick comes out as it did. You get the game's whole log at debug level, and,
with `--logs`, the machine's own log for the same minutes next to it.

It's for the game that went wrong on the machine: a ball that didn't count, a mode that didn't
start, a flipper that didn't flip. Play the game, then from the game's folder on your computer:

```console
$ vuk over --logs
Pulling the newest game from grand-prix.local…
2026-12-18-183345: grand-prix v0.3.38 (4be1c2a), vukery 0.0.123, 312.4 s
  it ended as it did on the machine: 1,284,350
  the replay's log: tests/recordings/2026-12-18-183345.replay.log
  the machine's log: tests/recordings/2026-12-18-183345.machine.log
```

## What it records

The machine records in every environment but `test`: `vuk us` on real hardware and on the
development platform, and `vuk me`. Each game goes into its own file in the game's `log/`
folder, named for when it started:

```
log/recordings/2026-12-18-183345.jsonl
```

The machine keeps the newest 50 and deletes older ones as each game starts. `log/` is in a game's
`.gitignore`, so recordings never end up in git.

A recording holds what went *into* the game, not what the game did:

- what it started from: the game's version and commit, vukery's version, the files in `data/`
  (settings, machine variables, high scores) and every switch's state;
- each switch change;
- each pick of `machine.random`, with where in the code it was made;
- each sound that got to its end (only for a sound with `events_when_played` or
  `events_when_stopped`: only the media controller knows when a sound ends);
- each event posted from [vuk me](dashboard.md)'s keyboard;
- the players' scores, as the game ends.

Each line has its time, in seconds since the game started. Lines are written as they happen, so
`vuk over` can pull a game that's still going. A game the machine stopped in (a restart, a power
cut) has no end, and replays up to its last line.

## What a replay does

`vuk over` starts the game folder you're in, in the test environment, with the recording's `data/`
files and switch states. It doesn't touch your own `data/` folder. Then it starts the game and
moves the clock to each line in turn: it sets the switch, finishes the sound or posts the event.
The game's code does the rest, as it did on the machine: balls, modes, scores, lights and shows.

A pick of `machine.random` gets what it got on the machine, made at the same line of the same
file. If you've fixed something since and the line has moved, the pick still lines up: it takes
the next recorded pick of the same kind in the same file. A pick the recording doesn't have
(new code) is made at random from the recording's seed, and the report lists it.

It reports one of these:

| Report | What it means |
|---|---|
| `it ended as it did on the machine` | Same scores at `game_ended` |
| `it ended differently` | Your code isn't what the machine ran, or the game depends on something a recording doesn't hold (see below) |
| `a game still going` | The recording has no end: it replayed up to the last line |

`vuk over` exits with 1 when the game ended differently, so a script can use it.

### The logs

Both logs go next to the recording, in `tests/recordings/`:

| File | What's in it |
|---|---|
| `<name>.replay.log` | Everything the replay logged, at debug level, whatever the game's `logging:` config says |
| `<name>.machine.log` | With `--logs`: the machine's own log, from 5 seconds before the game to 5 seconds after it. It also reads the previous log file if the game started in it. |

The two logs read alike: the same format, the same component names. The replay's times are from
the test clock, not from when the game was played: go by the order of events. The machine's log
has what a replay can't show, the hardware's side: what the boards said, and the coil reports of
the [flippers](../devices/flippers.md#in-the-log). The machine's log is only as detailed as its
[level](../running/logging.md#the-logging-config): it's `debug` unless the game's `logging:` config turns it
down, and the boards' LED and lamp messages are left out unless they're named there.

`tests/recordings/` is in a new game's `.gitignore`. Copy a recording you want to keep somewhere
else, or take it out of `.gitignore`.

## Running it

| Command | What it does |
|---|---|
| `vuk over` | Pulls the machine's newest game and replays it |
| `vuk over --list` | Lists the machine's recordings, newest first |
| `vuk over 2026-12-18-183345` | Pulls that one and replays it |
| `vuk over tests/recordings/2026-12-18-183345.jsonl` | Replays one you've already pulled |
| `vuk over --logs` | Also pulls the machine's log for the game's time span |
| `vuk over --from ADDRESS` | The machine's address, when it isn't the game folder's name with `.local` (`grand-prix.local` for a folder named `grand-prix`) |

It reaches the machine as the `vukery` user, with your computer's own `ssh` and `scp`, and looks
for the game in that user's `game/` folder, as [vukery-os](../running/vukery-os.md) sets it up.
`vuk in` puts your SSH key on the machine, so nothing asks for a password.

## What a replay can't bring back

- **Your code has to be what the machine ran.** The report gives the recording's game version
  and commit, and the ones you're replaying on when they differ. Check out the commit to see the
  game as it was played.
- **The hardware's side:** a coil that didn't fire, a board that dropped a message, a switch that
  bounced faster than the platform reports. The recording only has the switch changes vukery saw.
  That's what `--logs` is for.
- **Time from outside the game:** code that reads the wall clock (`datetime.now()`) gets your
  computer's time.
- **What happened before the game started:** attract mode isn't recorded. Coins and settings
  are, through `data/`.

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

MPF's switch player plays back a list of switch changes from its config. `vuk over` plays back a
whole game the machine recorded: the switches, and the random picks and finished sounds the game
went by.
