# Handing the machine over

A mode can hand the machine to something else for a while: another program playing a game on it,
say. [Swords of Vengeance](../hardware/system11.md) plays the original Swords of Fury this way,
its ROM running in PinMAME on the game's own computer: the machine's switches go to the ROM, and
what the ROM does with coils, lamps and displays is done with the machine's. It wrote this by
hand first, before vukery had a way to; that has only run in `vuk me` so far, not yet on the
machine.

## Taking the switches

```python
class OriginalGame(Mode):
    start_on = "start_mode_original_game"
    is_game = False

    def mode_start(self):
        self.take_switches(self.switch_changed, sharing=("s_start",))

    def switch_changed(self, name, is_active):
        self.emulator.tell("switch", name, is_active)
```

**`self.take_switches(handler, sharing=())`:** from then on, every switch change goes to
`handler(name, is_active)`, and the machine's ball devices, targets and modes (this one's
`@on.switch` handlers too) don't see it: no `<switch>_active` events are posted. The switches in
`sharing` are seen by both: start, say, to come back to the game. While the switches are taken:

- **Ball search stops.** It can't tell that a ball has moved.
- **The controller's own rules go on:** flippers and slingshots fire as they do in a game, as
  hardware rules. Turn them off and on as the other program says (`autofire_coils`).
- **Coils keep their limits.** A mode fires them with `self.pulse(...)` or the machine's coils,
  and vukery's pulse and hold limits still hold. What else could go wrong is the game's to
  guard: a diverter the other program never lets go of, say.
- **`vuk me` and the logs still see every switch:** what tells the switches' monitors (the
  dashboard, the audits) goes on as it was.

Only one mode has the switches at a time: another that tries is refused.

## Giving them back

**`self.give_switches_back()`**, or the mode stopping, gives the machine back as at power-on:

- its ball devices and drop targets read their switches as they are now, without events;
- once the switches have been still long enough to count, a ball left in a hole or a plunger lane
  goes home, and with `machine: balls_installed`, a ball no device holds is searched for
  (`machine.collect_balls()`, which the machine does as it starts).

Take the switches once vukery's own ball handling has nothing left to do: a ball still on its
way out of a hole would be sent on by both.

## Running another program

The program runs as a child process, started from the mode, and talks to it a line of JSON at a
time. The machine's loop is asyncio's, so `self.machine.create_task(...)` runs the reading:

```python
# modes/original_game/emulator.py
import asyncio
import json
import sys
from pathlib import Path

PROGRAM = Path(__file__).with_name("pinmame.py")
STOP_SECS = 3.0


class Emulator:
    """One run of the other program: ``hear`` is given each message from it, and ``ended`` is
    called if it ends by itself."""

    def __init__(self, machine, hear, ended):
        self.machine, self.hear, self.ended = machine, hear, ended
        self.process = None
        self.is_stopped = False

    def start(self):
        self.machine.create_task(self._run())

    async def _run(self):
        self.process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-I",
            str(PROGRAM),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        while line := await self.process.stdout.readline():
            if not self.is_stopped:
                self.hear(json.loads(line))
        await self.process.wait()
        if not self.is_stopped:
            self.ended()

    def tell(self, *message):
        if self.process is not None and not self.process.stdin.is_closing():
            self.process.stdin.write((json.dumps(message) + "\n").encode())

    def stop(self):
        """Let it save and finish, but not for long."""
        self.is_stopped = True
        self.tell("stop")
        self.machine.clock.call_later(STOP_SECS, self._kill)

    def _kill(self):
        if self.process is not None and self.process.returncode is None:
            self.process.kill()
```

The mode starts it as it takes the switches, hands on what it hears, and stops it as it gives
them back:

```python
    def mode_start(self):
        self.emulator = Emulator(self.machine, self.heard, self.ended)
        self.emulator.start()
        self.take_switches(self.switch_changed, sharing=("s_start",))

    def heard(self, message):
        match message:
            case ["coil", name]:
                self.pulse(name)
            case ["lamp", name, is_on]:
                self.light(name, "on" if is_on else "off")

    def ended(self):
        self.stop()                    # back to vukery's own game

    def mode_stop(self):
        self.emulator.stop()
```

- **The program is the game's,** in its mode's folder, with whatever it needs (a ROM, a library)
  in `data/` or checked for as the mode starts. Say plainly when something's missing, and go back
  to attract.
- **A program that stops answering** is caught with a delay started over on each message
  (`self.delay("silent", 3, self.stuck)`): give the machine back, all its coils off.
- **The lights a mode lit go out with it,** and its scenes with it, as any mode's do.

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

| MPF | vukery |
|---|---|
| a mode handing the machine to FAST's emulation (`emu:`), the game played by its own board | `take_switches` in a mode that runs the other program on the game's computer (PinMAME, say) |
| `collect_balls` at startup | the same, and `machine.collect_balls()` as switches come back |
