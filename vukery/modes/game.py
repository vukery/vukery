"""Game: players, balls and turns, as an async loop with MPF's events.

Ported in structure from MPF's game mode:
https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/modes/game/code/game.py

Events, in order (``(queue)`` events can be held by any handler)::

    game_will_start → game_starting (queue) → game_started
    per turn:  player_turn_will_start → player_turn_starting (queue) → player_turn_started
    per ball:  ball_will_start → ball_starting (queue) → ball_started
               … the ball drains …
               ball_will_end → ball_ending (queue) → ball_ended
    game_will_end → game_ending (queue) → game_ended

A game abandoned (maintenance, entered mid-game) skips straight to ``ball_will_end`` and
``game_ended``: no bonus, high scores or match.

Adding a player: ``player_add_request`` (boolean, can be refused) →
``player_will_add`` → ``player_adding`` (queue) → ``player_added``.

Both flippers at once: ``flipper_cancel``.

As a game ends (after ``game_ending``), each player's score is kept in a machine variable, MPF's
``player1_score``, ``player2_score``…, across restarts, for attract to show; a number with no
player in that game has none.

The log says when a game starts and ends, with the game's id (when it started:
``2026-12-18-213004``), and whose ball each one is (``Player 2, ball 2``), so a game is easy to
find in it.
"""

import asyncio
from datetime import datetime
from typing import Any, ClassVar

from vukery.core.modes import on
from vukery.core.player import Player
from vukery.modes.built_in import BuiltIn


def _initial_value(spec: Any) -> Any:
    """A config's player variable: its ``initial_value``, 0, or the value itself."""
    match spec:
        case {"initial_value": value}:
            return value
        case dict():
            return 0
        case value:
            return value


class _Players(BuiltIn, built_in=True):
    """The players: who's up, and adding one with start during the first ball."""

    players: list[Player]
    _player: Player | None
    _is_start_down: bool

    @property
    def player(self) -> Player | None:
        """The player whose turn it is."""
        return self._player

    @player.setter
    def player(self, value: Player | None) -> None:
        self._player = value

    def _current(self) -> Player:
        if self._player is None:
            raise RuntimeError("The game has no player yet")
        return self._player

    @property
    def max_players(self) -> int:
        """The game's ``max_players`` (4 by default)."""
        return int(self.machine.config.section("game").get("max_players", 4))

    @on.event("sw_start")
    def start_pressed(self, **_: Any) -> None:
        """Step: the start button goes down. Nothing happens until it's let go."""
        self._is_start_down = True

    @on.event("sw_start_inactive")
    def start_released(self, **_: Any) -> None:
        """Step: during the first ball, the start button, let go, adds a player (MPF's
        add_player_switch_tag)."""
        if not self._is_start_down:
            return

        self._is_start_down = False
        if self.player and self.player.ball <= 1 and len(self.players) < self.max_players:
            self.events.post_boolean("player_add_request", callback=self._player_add_allowed)

    def _player_add_allowed(self, ev_result: bool = True, **_: Any) -> None:
        if ev_result:
            self.machine.create_task(self._add_player())

    def _initial_player_vars(self) -> dict[str, Any]:
        """The modes' ``player_vars``, and the config's (MPF: ``initial_value`` per variable)."""
        initial: dict[str, Any] = {}
        for mode in self.machine.modes.modes.values():
            for part in reversed(type(mode).__mro__):   # a base class's and a mixin's too
                initial |= vars(part).get("player_vars", {})
        configured = self.machine.config.section("player_vars").items()
        return initial | {str(name): _initial_value(spec) for name, spec in configured}

    async def _add_player(self) -> None:
        events = self.machine.events
        number = len(self.players) + 1
        await events.post_async("player_will_add", number=number)
        player = Player(events, number, self._initial_player_vars())
        self.players.append(player)
        self.info_log("Player %d added", number)
        if self.player is None:
            self.player = player
        await events.post_queue_async("player_adding", player=player, number=number)
        await events.post_async("player_added", player=player, num=number, number=number)

    def _keep_scores(self) -> None:
        """MPF's ``player<n>_score`` machine variables: the game's scores, and none past them."""
        variables = self.machine.variables
        for player in self.players:
            variables.set(f"player{player.number}_score", player.score, is_persistent=True)
        for number in range(len(self.players) + 1, self.max_players + 1):
            variables.remove(f"player{number}_score")


class _Balls(_Players, built_in=True):
    """A ball: it starts, it's served, and it ends."""

    _ball_over: asyncio.Event | None = None
    balls_in_play: int
    is_ball_ending: bool

    def _ball_over_event(self) -> asyncio.Event:
        if self._ball_over is None:
            self._ball_over = asyncio.Event()
        return self._ball_over

    async def _run_ball(self, extra_ball: bool = False) -> None:
        events = self.machine.events
        info = await self._start_ball(extra_ball)
        ball_over = self._ball_over_event()
        ball_over.clear()
        await self._serve(info)
        await events.post_async("ball_started", **info)
        players = "single_player" if len(self.players) == 1 else "multi_player"
        await events.post_async(f"{players}_ball_started")

        await ball_over.wait()

        await self._end_ball()

    async def _end_ball(self) -> None:
        events = self.machine.events
        self.is_ball_ending = True
        await events.post_async("ball_will_end")
        # the ball's modes stop in here (ModeController)
        await events.post_queue_async("ball_ending")
        await events.post_async("ball_ended")

    async def _serve(self, info: dict[str, Any]) -> None:
        """The ball counts as in play from ``ball_starting`` on, so a multiball started there
        counts its balls on top of it; then it waits in the plunger lane for the player (MPF)."""
        has_trough = self.machine.trough() is not None
        if has_trough:
            self.machine.playfield.forget_requests()     # the last ball's
            self.balls_in_play = 1
        await self.machine.events.post_queue_async("ball_starting", **info)
        if has_trough:
            self.machine.playfield.add_ball(player_controlled=True)

    async def _start_ball(self, extra_ball: bool) -> dict[str, Any]:
        """The ball's number (an extra ball keeps it), the log, and ``ball_will_start``."""
        events, player = self.machine.events, self._current()
        self.is_ball_ending = False
        if not extra_ball:
            player.ball += 1
        info: dict[str, Any] = {
            "ball": player.ball,
            "player": player.number,
            "is_extra_ball": extra_ball,
        }
        extra = " (extra ball)" if extra_ball else ""
        self.info_log("Player %d, ball %d%s", player.number, player.ball, extra)
        await events.post_async("ball_will_start", **info)
        return info


class _Turns(_Balls, built_in=True):
    """The game's loop: each player's turn, a ball at a time, until the last player's last ball."""

    id: str | None = None   # when it started, for the log: 2026-12-18-213004
    is_ending: bool
    is_slam_tilted: bool

    @property
    def balls_per_game(self) -> int:
        """The operator's ``balls_per_game`` setting (the game's ``balls_per_game`` by default)."""
        return int(self.machine.settings.get("balls_per_game"))

    async def _run(self) -> None:
        events = self.machine.events
        await events.post_async("game_will_start")
        await events.post_queue_async("game_starting", game=self)
        await self._add_player()
        await events.post_async("game_started")

        while not self.is_ending:
            await self._play_turn()
            self._next_turn()

        await self._end_game()

    def _next_turn(self) -> None:
        """The next player's turn, or the game's over: after the last player's last ball, or a
        slam tilt."""
        player = self._current()
        if self.is_slam_tilted or self._was_last_turn(player):
            self.is_ending = True
        else:
            self._player = self.players[player.number % len(self.players)]

    async def _play_turn(self) -> None:
        """A player's turn: their ball, and their extra balls."""
        await self._start_turn()
        await self._run_ball()
        while self._current().extra_balls and not self.is_ending and not self.is_slam_tilted:
            self._current().extra_balls -= 1
            await self._run_ball(extra_ball=True)
        await self._end_turn()

    def _was_last_turn(self, player: Player) -> bool:
        """The last player's last ball."""
        return player.ball >= self.balls_per_game and player.number == len(self.players)

    async def _end_game(self) -> None:
        events = self.machine.events
        self._log_scores()
        await events.post_async("game_will_end")
        await events.post_queue_async("game_ending")
        self._keep_scores()
        stopped = asyncio.get_running_loop().create_future()
        self.machine.modes.stop_game_modes(then=lambda: stopped.set_result(None))
        await stopped
        await events.post_async("game_ended")

    def _log_scores(self) -> None:
        """Each player's final score, in the log: kept even if the display isn't."""
        scores = ", ".join(f"player {p.number}: {p.score:,}" for p in self.players)
        self.info_log("Game %s over. %s", self.id, scores)

    async def _start_turn(self) -> None:
        events, player = self.machine.events, self._current()
        await events.post_async("player_turn_will_start", player=player, number=player.number)
        await events.post_queue_async("player_turn_starting", player=player, number=player.number)
        await events.post_async("player_turn_started", player=player, number=player.number)

    async def _end_turn(self) -> None:
        events, player = self.machine.events, self._current()
        await events.post_async("player_turn_will_end", player=player, number=player.number)
        await events.post_queue_async("player_turn_ending", player=player, number=player.number)
        await events.post_async("player_turn_ended", player=player, number=player.number)

class Game(_Turns, built_in=True):
    """Core: a game can't replace it, only change it with a subclass (balls and players are in the
    game: section)."""

    renamed_state: ClassVar[dict[str, str]] = BuiltIn.renamed_state | {
        "tilted": "is_tilted",
        "slam_tilted": "is_slam_tilted",
        "ending": "is_ending",
    }

    priority = 20
    start_on = "game_start"
    stop_on = "game_ended"
    is_game = False  # the game itself starts outside a game

    _task: asyncio.Task[None] | None = None

    def __init__(self, machine: Any):
        super().__init__(machine)
        self.players: list[Player] = []
        self._player: Player | None = None
        self.balls_in_play = 0
        self.is_ending = False
        # this ball is tilted (the tilt mode sets and clears it), as MPF's; slam tilted: no extra
        # balls, and the game ends after this ball
        self.is_tilted = self.is_slam_tilted = False
        self.is_ball_ending = False   # from ball_will_end until the next ball starts
        self._is_start_down = False   # start went down in this game, so letting it go adds a player

    @property
    def is_ball_in_play(self) -> bool:
        """A ball is out and still counts: it isn't ending, and the ball isn't tilted."""
        return self.balls_in_play > 0 and not self.is_ball_ending and not self.is_tilted

    def mode_start(self, **_: Any) -> None:
        self.players, self.player, self.balls_in_play, self.is_ending = [], None, 0, False
        self.is_tilted = self.is_slam_tilted = self.is_ball_ending = False
        self._is_start_down = False   # the press that started it isn't one that adds a player
        self.machine.game = self
        self.id = f"{datetime.now():%Y-%m-%d-%H%M%S}"
        self.info_log("Game %s started", self.id)
        self._ball_over = asyncio.Event()
        self._task = self.machine.create_task(self._run())

    def mode_stop(self, **_: Any) -> None:
        if self.machine.game is self:
            self.machine.game = None

    # --- reacting to the playfield

    # after anything (like a ball save) that changes `balls`
    @on.event("ball_drain", priority=-1000)
    def ball_drained(self, balls: int = 0, **_: Any) -> None:
        """Step: balls drained (after anything, like a ball save, that keeps them): the last one
        in play ends the ball."""
        if balls <= 0 or self.balls_in_play <= 0:
            return
        self.balls_in_play = max(self.balls_in_play - balls, 0)
        if self.balls_in_play == 0:
            self.end_ball()

    def end(self) -> None:
        """Step: end the game after this ball, ending the ball now (e.g. when ball search gives up
        on the last ball)."""
        self.is_ending = True
        self.end_ball()

    def abandon(self) -> None:
        """Step: stop the game where it is (maintenance, entered mid-game): the flippers and ball
        saves go off (``ball_will_end``), the game's modes stop and ``game_ended`` is posted,
        with no bonus, high scores or match."""
        if self._task is not None:
            self._task.cancel()
            self._task = None
        self.is_ending = self.is_ball_ending = True
        self.balls_in_play = 0
        self.info_log("Game %s abandoned", self.id)
        self._log_scores()

        events = self.machine.events
        events.post("ball_will_end")
        self.machine.modes.stop_game_modes(then=lambda: events.post("game_ended"))

    def end_ball(self) -> None:
        """Step: end the current ball now (e.g. after a tilt)."""
        self.balls_in_play = 0
        if self._ball_over:
            self._ball_over.set()

    # --- both flippers

    @on.event("sw_left_flipper")
    def left_flipper_pressed(self) -> None:
        """Step: the left flipper button, for ``flipper_pressed``."""
        self.flipper_pressed("left")

    @on.event("sw_right_flipper")
    def right_flipper_pressed(self) -> None:
        """Step: the right flipper button, for ``flipper_pressed``."""
        self.flipper_pressed("right")

    def flipper_pressed(self, side: str) -> None:
        """Step: both flipper buttons down post ``flipper_cancel``, as MPF's ``both_flippers``
        combo: what hurries up the bonus. ``side`` is the flipper pressed second, the one that
        made it both (``"left"`` or ``"right"``)."""
        sides = [self.machine.switches.tagged(f"{each}_flipper") for each in ("left", "right")]
        if all(any(switch.state for switch in switches) for switches in sides):
            self.post("flipper_cancel", side=side)
