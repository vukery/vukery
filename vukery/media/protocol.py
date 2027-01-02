"""The vukery media protocol: JSON messages, one per line, over a local socket.

The engine decides what's shown; media controllers only render.

1. A media controller connects and says hello::

       {"type": "hello", "version": 2, "displays": ["main"], "audio": false}

2. The engine answers with everything it needs::

       {"type": "welcome", "version": 2,
        "displays": {"main": {"width": 800, "height": 480, "is_letterboxed": false}},
        "scenes": {"score": {"type": "scene", "background": "000000", "actors": [...]}},
        "showing": {"main": "attract"}, "player": null,
        "players": {}, "font": "DejaVu Sans",                     # media: font: (null: the media
        controller's own) "fonts": {"stencil": {"file": "/.../assets/fonts/stencil.ttf", "family":
        "Stencil Std", "weight": "bold", "is_italic": false}}, "images": {"attract": {"file":
        "/.../assets/images/attract.png", "width": 1920, "height": 1080}}}

   A scene's ``background`` may have a ``corner_radius`` (a fraction of its height) for the
   ``corners`` it lists (``bottom_left``, ``top_left``, ``top_right``, ``bottom_right``).
   A scene or text may have a ``font``: one of ``fonts`` by name, a system font, or ``default``
   (the media controller's own, whatever the machine's ``font`` is).
   An ``image`` actor names one of ``images``; its ``width`` and ``height`` (fractions
   of its scene) are optional, and the image keeps its proportions when one is missing.
   Its name may hold live values, as a text may (``fuel-{player.level_fuel}``): fill them in
   as it's drawn, and draw nothing while no image has that name. With ``crossfade`` (seconds),
   a new name fades in over the old picture instead of replacing it at once.

   ``videos`` are listed as ``images`` are. A ``video`` actor names one, and plays it once, from
   when its scene is shown.

   ``started`` is false while the machine is still starting. The media controller loads what it
   needs, says so, and keeps its waiting screen up until the engine, having heard from all of
   them, says it's under way::

       {"type": "loaded"}                          # from the media controller
       {"type": "started"}                         # from the engine: what's shown and played next

3. Then, as things change::

       {"type": "show", "display": "main", "scene": "score"}      # the scene now on a display
       # it slides in from a side, and pushes out what was there, as it looked just then. It may be
       # the scene that's there already
       {"type": "show", "display": "main", "scene": "tip",
        "enter": {"side": "right", "seconds": 0.3}}
       # the scenes drawn over it, lowest first, whatever it is (the welcome has "overlays" too).
       # No background but their own: what's under them shows through
       {"type": "overlays", "display": "main", "scenes": ["tip_hint"]}
       {"type": "player", "number": 1, "vars": {"score": 1000}}   # player variables
       {"type": "turn", "number": 2}               # whose turn it is (null: no game)
       # for scenes: {high_score.initials}
       {"type": "values", "mode": "high_score", "values": {"initials": "AB"}}
       {"type": "sound", "action": "play", "id": 7, "sound": "ping_2", "name": "ping",
        "track": "effects", ...}
       # fade_out: seconds to go quiet first. Or stop_looping: finish the loop it's on
       {"type": "sound", "action": "stop", "id": 7, "fade_out": 0.5}
       {"type": "sound", "action": "set_volume", "id": 7, "volume": 0.6}   # as it plays
       {"type": "volume", "volume": 0.75}             # how loud everything plays, 0.0 to 1.0
       {"type": "bye"}                                # the engine is stopping

   The welcome also lists the sounds still ``playing`` (with ``elapsed``), for
   a media controller that connects late, and the ``volume``; an ``audio:
   true`` hello is one that plays them.

   A sound played with ``"report": true`` is one the engine wants to hear about: as it starts,
   and when it's over, or won't play after all (its track stayed busy)::

       {"type": "sound", "action": "played", "id": 7}      # from the media controller
       {"type": "sound", "action": "stopped", "id": 7}

4. The ``vuk me`` dashboard says ``"dashboard": true`` in its hello. It also
   gets the machine's layout and ``state`` messages, and may send ``switch``
   (``name``, ``state``) and ``event`` (``name``, ``params``) messages back, which
   the engine takes only on the simulated platforms.

Messages a media controller doesn't recognize must be ignored, so the
protocol can grow without breaking older controllers.
"""

import json
from typing import Any

VERSION = 3  # 2: slides became scenes (vukery.media.scenes); 3: will_repeat… in moves and blinks
DEFAULT_PORT = 5051
# the longest message either end reads: a game's welcome holds all its scenes, past asyncio's
# 64 KiB default
LINE_LIMIT = 16 * 1024 * 1024


def encode(message: dict[str, Any]) -> bytes:
    return json.dumps(message, separators=(",", ":")).encode() + b"\n"


def decode(line: bytes) -> dict[str, Any]:
    message = json.loads(line)
    if not isinstance(message, dict) or "type" not in message:
        raise ValueError(f"Not a vukery media message: {line[:80]!r}")
    return message  # type: ignore[return-value]
