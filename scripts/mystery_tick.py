"""Make vukery's own mystery tick: vukery/assets/sounds/mystery_tick.wav.

One peg of a prize wheel going past the pointer: a click and a ping, both dying away. A
mystery plays it on each tick as it spins, fast at first and slowing to a stop. Made here from
nothing, so it's vukery's, MIT like the rest. A WAV: it's 5 KB.

    uv run python scripts/mystery_tick.py
"""

import math
import random
import wave
from pathlib import Path

RATE = 44_100
SECONDS = 0.06
PING_HZ = 2200
CLICK_FADE = 900              # how fast each dies away (a second's worth of e)
PING_FADE = 90
LOUDNESS = 0.7

OUT = Path(__file__).parents[1] / "vukery" / "assets" / "sounds" / "mystery_tick.wav"


def sample(t, noise):
    click = noise.uniform(-1, 1) * math.exp(-t * CLICK_FADE)
    ping = math.sin(2 * math.pi * PING_HZ * t) * math.exp(-t * PING_FADE)
    return LOUDNESS * (0.5 * click + 0.6 * ping)


def frames():
    noise = random.Random(1986)          # the same sound every time it's made
    count = round(RATE * SECONDS)
    samples = [max(-1.0, min(1.0, sample(index / RATE, noise))) for index in range(count)]
    return b"".join(int(value * 32767).to_bytes(2, "little", signed=True) for value in samples)


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(OUT), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(frames())
    print(OUT)


if __name__ == "__main__":
    main()
