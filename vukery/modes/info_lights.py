"""Info lights (MPF's ``info_lights:``): the backglass's lights for the ball in play, the players in
the game, whose turn it is, shoot again, tilt, game over and the match.

An optional built-in mode: list ``info_lights`` in ``modes:``, and name its lights in
``info_lights:``, with MPF's keys and two of vukery's::

    info_lights:
      ball_1: {light: l_ball1}       # the ball in play (MPF's form)
      ball_2: l_ball2                # or just the light's name
      player_1: l_player1            # each player in the game
      up_1: l_up1                    # whose turn it is (vukery's)
      shoot_again: l_shoot_again     # the player has an extra ball (vukery's)
      tilt: l_tilt                   # from a tilt until the next ball
      game_over: l_game_over         # flashing, between games (MPF's)
      match_00: l_match00            # the number drawn as the game ends, until the next

A game changes how they look with a subclass (``modes/info_lights/mode.py``): ``flash_every``,
and its steps ``show_game_over``, ``show_tilt`` and ``show_tilt_warning`` (none by default).

Reference: MPF's info lights,
https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/plugins/info_lights.py
"""

import re
from typing import Any, ClassVar, cast

from vukery.core.errors import ConfigError
from vukery.core.modes import on
from vukery.modes.built_in import BuiltIn
from vukery.shows import flash

KEY = re.compile(r"(ball|player|up|match)_\d+|shoot_again|tilt|game_over")


class InfoLights(BuiltIn, built_in=True):
    """The backglass's lights: ball, players, whose turn, shoot again, tilt, game over and match
    (see the module's docstring)."""
    is_optional = True
    priority = 50
    start_on = "reset_complete"
    is_game = False                 # between games too

    flash_every: ClassVar[float] = 0.5
    """Seconds between game over's flashes."""

    def __init__(self, machine: Any):
        super().__init__(machine)
        self.named = _named(machine)
        self._showing: set[str] = set()
        self._drawn: set[str] = set()

    def mode_start(self, **_: Any) -> None:
        self._over()

    # --- the game

    @on.event("game_started", "player_added", "ball_starting", "player_extra_balls")
    def _playing(self) -> None:
        game = self.machine.game
        player = game.player if game is not None else None
        if game is None or player is None or not player.ball:
            return
        self._hide_game_over()
        keys = {_key("ball", player.ball), _key("up", player.number), *self._drawn}
        keys |= {_key("player", other.number) for other in game.players}
        self._show(keys | ({"shoot_again"} if player.extra_balls else set()))

    @on.event("game_will_start")
    def _forget_match(self) -> None:
        self._drawn = set()

    @on.event("match_has_match", "match_no_match")
    def _matched(self, winner_number: int = 0) -> None:
        self._drawn = {_key("match", f"{winner_number:02}")}
        self._show(self._showing | self._drawn)

    @on.event("game_ended")
    def _over(self) -> None:
        self._show(set(self._drawn))
        self._light("tilt", None)
        if "game_over" in self.named:
            self.show_game_over(self.named["game_over"])

    def show_game_over(self, light: str) -> None:
        """Step: between games, ``light`` flashes."""
        self.play_show(flash(light, every=self.flash_every), key="game_over")

    def _hide_game_over(self) -> None:
        self.stop_show("game_over")
        self._light("game_over", None)

    def _show(self, keys: set[str]) -> None:
        lit = {key for key in keys if key in self.named}
        for key in self._showing - lit:
            self._light(key, None)
        for key in lit - self._showing:
            self._light(key, "on")
        self._showing = lit

    def _light(self, key: str, color: str | None) -> None:
        if key in self.named:
            self.light(self.named[key], color)

    # --- tilt

    @on.event("tilt")
    def _tilted(self) -> None:
        if "tilt" in self.named:
            self.show_tilt(self.named["tilt"])

    def show_tilt(self, light: str) -> None:
        """Step: a tilt lights ``light`` until the next ball."""
        self.light(light)

    @on.event("ball_starting")
    def _tilt_over(self) -> None:
        self.stop_show("tilt")
        self._light("tilt", None)

    @on.event("tilt_warning")
    def _warned(self, warnings: int = 1) -> None:
        if "tilt" in self.named:
            self.show_tilt_warning(self.named["tilt"], warnings)

    def show_tilt_warning(self, light: str, warnings: int) -> None:
        """Step: a warning (``warnings`` so far this ball). Nothing, as MPF's: a game's own can
        blink ``light``, with ``self.play_show(..., key="tilt")``."""


def _key(kind: str, number: object) -> str:
    """``ball_1``, ``match_40``: a key of ``info_lights:``, not an event."""
    return f"{kind}_{number}"


def _named(machine: Any) -> dict[str, str]:
    """Each key's light, from ``info_lights:``, checked."""
    named: dict[str, str] = {}
    for key, entry in machine.config.section("info_lights").items():
        where = f"info_lights: {key}"
        if not KEY.fullmatch(str(key)):
            raise ConfigError(
                f"{where}: not one of ball_<n>, player_<n>, up_<n>, match_<nn>, shoot_again, "
                "tilt, game_over"
            )
        light: Any = cast(dict[str, Any], entry).get("light") if isinstance(entry, dict) else entry
        if light not in machine.lights:
            raise ConfigError(f"{where}: no light named {light!r}")
        named[str(key)] = str(light)
    return named
