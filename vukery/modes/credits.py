"""Credits: coins buy credits, and a game takes one for each player, as MPF's ``credits`` mode.

An optional built-in mode: list ``credits`` in ``modes:``, and say what the
coin switches are worth in a subclass (``modes/credits/mode.py``)::

    class GrandPrixCredits(Credits):
        coins = (Coin("s_credit", 0.25),)
        pricing = {"50c a game, 3 for $1": ((0.50, 1), (1, 3))}

- **Free play or credit play** is the ``free_play`` operator setting every
  machine has (on by default). It can change at any time, in the maintenance
  mode or with MPF's events (``enable_free_play``, ``enable_credit_play``,
  ``toggle_credit_play``).
- **Pricing:** what some money buys, as ``(price, credits)``: one credit first,
  then better and better deals. Coins count toward them from the last game's
  start, so two 50c games and 50c more is only a 3 for $1 if nobody has
  played in between. With several pricings, the operator picks one (the
  ``credits_pricing`` setting).
- **Starting a game, or adding a player,** needs a credit and takes it as the
  player joins. Without one, ``not_enough_credits`` is posted. It asks last,
  once nothing else is in the way of a game.
- **Awards:** a match is a credit for each player who matched, and a replay is
  a credit (the match and replay modes'). Any mode can add one, with
  ``self.machine.modes["credits"].award(1, "mystery")``. On free play an award
  does nothing.
- **Credits are kept** through a restart, and a ``slam_tilt`` takes them all
  (as MPF's).
- **Earnings** are kept in ``data/earnings.yaml``: the money, the coins from
  each slot, paid and free games, and credits awarded. Money is counted on free
  play too, as it's in the cash box all the same.

Scenes read ``{credits.text}`` (``FREE PLAY`` or ``CREDITS 2 1/2``),
``{credits.value}`` (``2 1/2``) and ``{credits.pricing}``.

MPF's credit expiration times, coin lockout output, service credit switch and
tokens aren't here.

Reference: MPF's credits mode,
https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/modes/credits/code/credits.py
"""

from collections.abc import Mapping
from dataclasses import dataclass
from functools import partial
from itertools import pairwise
from math import gcd
from pathlib import Path
from typing import Any, ClassVar

from vukery.core.errors import ConfigError
from vukery.core.modes import on
from vukery.core.variables import FREE_PLAY, Setting, read_yaml, write_yaml
from vukery.core.yaml_values import mapping
from vukery.media.scenes import Scene, SceneFunction, Text, scene
from vukery.modes.built_in import BuiltIn
from vukery.modes.tilt import Moment

PRICING = "credits_pricing"                # the operator setting, with several pricings
UNITS = "credit_units"                     # MPF's machine variable: credits, in the smallest part
DENOMINATOR = "credits_denominator"        # …and how many of those a credit is
EARNINGS_FILE = "earnings.yaml"

Tiers = tuple[tuple[float, int], ...]


@scene
def credits_added() -> Scene:
    return Scene(
        Text("CREDITS", y=0.8, size=0.13, color="ffcc00"),
        Text("{credits.value}", y=0.5, size=0.3),
        Text("{credits.pricing}", y=0.2, size=0.07),
    )


@scene
def credits_needed() -> Scene:
    insert = Text("INSERT COINS", y=0.6, size=0.2, color="ffcc00")

    return Scene(
        insert.blinks(every=0.25),
        Text("{credits.text}", y=0.33, size=0.1),
        Text("{credits.pricing}", y=0.17, size=0.07),
    )


ADDED = Moment(credits_added, 5.0)
NEEDED = Moment(credits_needed, 3.0)


@dataclass(frozen=True)
class Coin:
    """A coin switch, what it's worth, and what the earnings call it (the switch's name by
    default)."""

    switch: str
    value: float
    label: str = ""

    @property
    def name(self) -> str:
        return self.label or self.switch


def cents(money: float) -> int:
    return round(money * 100)


def earnings(data_dir: Path) -> dict[str, Any]:
    """What ``data/earnings.yaml`` keeps."""
    return read_yaml(data_dir / EARNINGS_FILE)


def earnings_lines(kept: dict[str, Any]) -> list[tuple[str, str]]:
    """The earnings to read, for maintenance's audits and ``vuk what audits``."""
    coins = mapping(kept.get("coins"), "earnings: coins")
    awards = mapping(kept.get("awards"), "earnings: awards")
    return [
        ("Earnings", f"${int(kept.get('cents', 0)) / 100:,.2f}"),
        *((f"Coins {name}", f"{int(count):,}") for name, count in coins.items()),
        ("Paid games", f"{int(kept.get('paid_games', 0)):,}"),
        ("Free games", f"{int(kept.get('free_games', 0)):,}"),
        *((f"Credits {reason}", f"{int(count):,}") for reason, count in awards.items()),
    ]


def _tiers_problem(tiers: Tiers) -> str | None:
    """What's wrong with a pricing's tiers (said after its name), if anything."""
    if not tiers or tiers[0][1] != 1:
        return " starts with the price of 1 credit"
    if any(cents(price) <= 0 or credit < 1 for price, credit in tiers):
        return ": prices and credits are above 0"
    for (price, credit), (more, credits_) in pairwise(tiers):
        if more <= price or credits_ * cents(price) <= credit * cents(more):
            return (
                f": {credits_} for {more} has to cost more than {credit} for {price}, and be a "
                "better deal"
            )
    return None


class _Pricing(BuiltIn, built_in=True):
    """The credits there are, in units of the pricing in use, and what coins buy."""

    coins: ClassVar[tuple[Coin, ...]]
    pricing: ClassVar[Mapping[str, Tiers]]
    units_per_credit: int
    _tiers: list[tuple[int, int]]
    _paid: int                         # units paid toward the pricing's deals
    _unit: int
    maximum: ClassVar[int]

    def _check(self) -> None:
        """What a game can get wrong, said as the machine starts."""
        where = type(self).__name__
        self._check_coins(where)
        if not self.pricing:
            raise ConfigError(f"{where}: pricing: needs at least one")
        for name, tiers in self.pricing.items():
            if (problem := _tiers_problem(tiers)) is not None:
                raise ConfigError(f"{where}: pricing: {name!r}{problem}")
        if self.maximum < 0:
            raise ConfigError(f"{where}: maximum is 0 (no limit) or more")

    def _check_coins(self, where: str) -> None:
        if not self.coins:
            raise ConfigError(
                f"{where}: coins: list the coin switches and what they're worth, in a subclass in "
                'modes/credits/mode.py: coins = (Coin("s_coin", 0.25),)'
            )
        for coin in self.coins:
            if coin.switch not in self.machine.switches.switches:
                raise ConfigError(f"{where}: coins: there's no switch named {coin.switch!r}")
            if cents(coin.value) <= 0:
                raise ConfigError(f"{where}: coins: {coin.switch} has to be worth something")

    @property
    def is_free_play(self) -> bool:
        """Whether the operator set free play: no credits needed, none taken."""
        return bool(self.machine.settings.get(FREE_PLAY.name))

    @property
    def units(self) -> int:
        """The credits there are, in the smallest part of one a coin or a price makes."""
        return int(self.machine.variables.get(UNITS) or 0)

    @property
    def pricing_name(self) -> str:
        """The pricing in use: the operator's pick, or the only one."""
        if len(self.pricing) == 1:
            return next(iter(self.pricing))
        return str(self.machine.settings.get(PRICING))

    def _value(self) -> str:
        """The credits to read: ``2``, ``1/2``, ``2 1/2``."""
        whole, part = divmod(self.units, self.units_per_credit)
        if not part:
            return str(whole)
        fraction = f"{part}/{self.units_per_credit}"
        return f"{whole} {fraction}" if whole else fraction

    def _refresh(self) -> None:
        """MPF's machine variables, and what scenes read."""
        whole, part = divmod(self.units, self.units_per_credit)
        value = self._value()
        text = "FREE PLAY" if self.is_free_play else f"CREDITS {value}"
        values = {
            "credits_string": text,
            "credits_value": value,
            "credits_whole_num": whole,
            "credits_numerator": part,
        }
        for name, shown in values.items():
            self.machine.variables.set(name, shown)
        self.publish(text=text, value=value, pricing=self.pricing_name)

    def _set_pricing(self) -> None:
        """Work in the biggest unit that every coin and price is a whole number of. Credits there
        already are worth the same after it."""
        tiers = self.pricing[self.pricing_name]
        prices = [cents(price) for price, _ in tiers]
        self._unit = gcd(*prices, *(cents(coin.value) for coin in self.coins))
        self.units_per_credit = prices[0] // self._unit
        self._tiers = [
            (price // self._unit, credit * self.units_per_credit)
            for price, (_, credit) in zip(prices, tiers, strict=True)
        ]
        self._paid = 0
        self._rescale()
        self._refresh()

    def _rescale(self) -> None:
        """The credits there are, in the new units."""
        variables = self.machine.variables
        before = int(variables.get(DENOMINATOR) or self.units_per_credit)
        variables.set(UNITS, self.units * self.units_per_credit // before, is_persistent=True)
        variables.set(DENOMINATOR, self.units_per_credit, is_persistent=True)

    def _bought(self, paid: int) -> int:
        """What this much buys, with the best deals first."""
        bought = 0
        for price, worth in reversed(self._tiers):
            times, paid = divmod(paid, price)
            bought += times * worth
        return bought + paid


class _Keeping(_Pricing, built_in=True):
    """The earnings, kept and saved at once, and the look of a coin or of a start without a
    credit."""

    earnings: dict[str, Any]
    _showing: SceneFunction | None

    def _count(self, kind: str, name: str = "", by: int = 1) -> None:
        """Count something, and save it now: a coin is too rare to wait, and too dear to lose."""
        if name:
            counts = self.earnings[kind] = mapping(self.earnings.get(kind), f"earnings: {kind}")
            counts[name] = int(counts.get(name, 0)) + by
        else:
            self.earnings[kind] = int(self.earnings.get(kind, 0)) + by
        self._save()

    def _save(self) -> None:
        header = "vukery's earnings (vuk what audits prints them)"
        write_yaml(self.machine.data_dir / EARNINGS_FILE, header, self.earnings)

    @on.event("earnings_reset", "factory_reset")
    def reset_earnings(self) -> None:
        """Step: the earnings audit back to nothing (from the maintenance menu)."""
        self.earnings = {}
        self._save()

    def show(self, moment: Moment) -> None:
        """Step: a moment's look: its show, and its scene."""
        self.hide()
        if moment.show is not None:
            self.play_show(moment.show, key="moment")
        if moment.scene is not None:
            self.show_scene(moment.scene, seconds=moment.seconds)
            self._showing = moment.scene

    def hide(self) -> None:
        """Step: the scene it's showing goes."""
        if self._showing is not None:
            self.remove_scene(self._showing)
            self._showing = None


class _Buying(_Keeping, built_in=True):
    """Coins in, credits bought or awarded, up to its ``maximum``."""

    look: ClassVar[Any]

    def coin(self, coin: Coin) -> None:
        """Step: a coin in: counted, and credits bought with it."""
        self.earnings["cents"] = int(self.earnings.get("cents", 0)) + cents(coin.value)
        self._count("coins", coin.name)
        if self.is_free_play:
            self.info_log("%s on free play: counted, but there's nothing to buy", coin.name)
            return

        paid, self._paid = self._paid, self._paid + cents(coin.value) // self._unit
        self._add(self._bought(self._paid) - self._bought(paid))
        self.show(self.look.added)

    def award(self, credit: int, reason: str) -> None:
        """Step: give some credits (``reason``: what the earnings count them as). Nothing on free
        play."""
        if self.is_free_play or credit < 1:
            return
        self._count("awards", reason, credit)
        self._add(credit * self.units_per_credit)

    @on.event("match_has_match")
    def matched(self, winners: int = 0) -> None:
        """Step: a match won: a credit for each winner."""
        self.award(winners, "match")

    @on.event("replay_awarded")
    def replayed(self, award: str = "") -> None:
        """Step: a replay won in credit play: a credit."""
        if award == "credit":
            self.award(1, "replay")

    def _add(self, units: int) -> None:
        before = self.units
        after = self._capped(before, before + units)
        if after == before:
            return
        self._set_units(after)
        self.info_log("Credits: %s", self._value())
        self.post("credits_added")

    def _capped(self, before: int, after: int) -> int:
        """No more than its ``maximum``: credits already over it stay."""
        most = self.maximum * self.units_per_credit
        if not most or after <= most:
            return after
        self.info_log("That's the most credits there can be (%s)", self.maximum)
        self.post("max_credits_reached")
        return max(before, most)

    def _set_units(self, units: int) -> None:
        self.machine.variables.set(UNITS, units, is_persistent=True)
        self._refresh()

    @on.event("slam_tilt", "credits_reset", "factory_reset")
    def clear(self) -> None:
        """Step: take every credit."""
        self._paid = 0
        self._set_units(0)


class Credits(_Buying, built_in=True):
    """Credits: coins buy them, and each player in a game takes one (see the module's docstring)."""
    is_optional = True
    priority = 1_000_010               # as MPF's: its scenes go over the game's
    start_on = "reset_complete"
    is_game = False

    @dataclass(frozen=True)
    class Look:
        """How it looks: what shows as a coin goes in, and as start is pressed without a credit."""

        added: Moment = ADDED          # a coin went in
        needed: Moment = NEEDED        # start, without a credit

    coins: ClassVar[tuple[Coin, ...]] = ()
    """Its coin switches, and what each is worth: none, unless a machine says."""
    pricing: ClassVar[Mapping[str, Tiers]] = {"50c a game": ((0.50, 1),)}
    """The pricings an operator picks from: each a name, and what's paid for how many credits."""
    maximum: ClassVar[int] = 0
    """No more credits than this: 0 for no limit."""
    look: ClassVar[Look] = Look()
    """What a coin going in shows, and start without a credit."""

    def __init__(self, machine: Any):
        super().__init__(machine)
        self._check()
        self._offer_pricing()
        self.earnings = earnings(machine.data_dir)
        self._handlers: list[Any] = []
        self._showing: SceneFunction | None = None
        self._was_free = self.is_free_play
        self._set_pricing()

    def _offer_pricing(self) -> None:
        """The operator's choice of pricing, when there's more than one."""
        if len(self.pricing) > 1:
            choices = {name: name for name in self.pricing}
            first = next(iter(self.pricing))
            self.machine.settings.add(Setting(PRICING, "Pricing", 110, choices, first, PRICING))

    def scene_functions(self) -> tuple[SceneFunction, ...]:
        shown = (self.look.added.scene, self.look.needed.scene)
        return tuple(dict.fromkeys(each for each in shown if each is not None))

    # --- running all the time

    def mode_start(self) -> None:
        events = self.machine.events
        settings = {FREE_PLAY.name: self._free_play_changed, PRICING: self._pricing_changed}
        self._handlers = [
            *(
                events.add_handler(f"{coin.switch}_active", partial(self.coin, coin))
                for coin in self.coins
            ),
            *(
                events.add_handler(f"machine_var_{self._variable(name)}", changed)
                for name, changed in settings.items()
            ),
            # last, once nothing else is in the way of a game
            events.add_handler("request_to_start_game", self.can_play, priority=-1_000),
            events.add_handler("player_add_request", self.can_play, priority=-1_000),
        ]

    def mode_stop(self) -> None:
        self.machine.events.remove_handlers(self._handlers)
        self._handlers = []

    def _variable(self, setting: str) -> str:
        """The machine variable a setting is kept in."""
        entries = {entry.name: entry for entry in self.machine.settings.entries()}
        return entries[setting].machine_var if setting in entries else setting

    # --- playing

    def can_play(self) -> bool:
        """Decision: whether a game can start or a player join (and if not, why it's shown)."""
        if self.is_free_play or self.units >= self.units_per_credit:
            return True
        self.info_log("Not enough credits: %s", self._value())
        self.post("not_enough_credits")
        self.show(self.look.needed)
        return False

    @on.event("player_will_add")
    def player_joins(self) -> None:
        """Step: a player joins: a credit taken, or a free game counted."""
        self.hide()
        if self.is_free_play:
            self._count("free_games")
            return
        self._count("paid_games")
        self._set_units(max(0, self.units - self.units_per_credit))

    @on.event("game_will_start", "ball_starting")
    def _start_deals_over(self, event: str, player: int = 1, ball: int = 2) -> None:
        """Coins count toward the deals from a game's start, and again once its players are all
        in."""
        if event == "game_will_start" or (player, ball) == (1, 2):
            self._paid = 0

    # --- free play and pricing, changed by the operator

    @on.event("enable_free_play", "enable_credit_play", "toggle_credit_play")
    def _switch_play(self, event: str) -> None:
        match event:
            case "enable_free_play":
                free = True
            case "enable_credit_play":
                free = False
            case _:
                free = not self.is_free_play
        self.machine.settings.set(FREE_PLAY.name, int(free))

    def _free_play_changed(self) -> None:
        if self.is_free_play == self._was_free:
            return
        self._was_free = self.is_free_play
        self._refresh()
        self.post("enabling_free_play" if self.is_free_play else "enabling_credit_play")

    def _pricing_changed(self) -> None:
        self._set_pricing()

