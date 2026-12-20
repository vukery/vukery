"""Built-in modes: what vukery ships, and how a game changes them.

A game changes a built-in mode the way it would any Python class: a subclass in
``modes/<name>/mode.py`` (an optional one is also listed in ``modes:``, which turns it on).
It can change any public setting (class attributes, the ``look``), override any public method
(its steps, and the decisions it asks itself), and add ``@on`` handlers. A step overridden
keeps the events it ran on; call ``super()`` to keep what it did::

    from vukery.modes import Bonus

    class CombatBonus(Bonus):
        display_seconds = 1.2

        def count(self, entry, score, hits):
            super().count(entry, score, hits)
            self.play_sound("explosion")

Each mode's docs list its steps: they're the interface, and they keep working from one version
to the next. Private names (``_x``) are vukery's own and may change at any time: overriding one
is refused as the class is defined.

**Optional** built-in modes (high score, replay, match…) can also be
replaced outright: a mode of the game's own with the same name, not a
subclass, runs instead. **Core** ones (attract, game) can't.
"""

from typing import Any, ClassVar

from vukery.core.errors import ConfigError
from vukery.core.modes import Mode


class BuiltInMode(Mode):
    """Base class for vukery's own modes. ``built_in=True`` marks vukery's classes."""

    is_optional: ClassVar[bool] = False
    built_in_class: ClassVar[type[BuiltInMode]]   # the vukery class a game's subclass changes

    def __init_subclass__(cls, built_in: bool = False, **kwargs: Any) -> None:
        if built_in:
            super().__init_subclass__(**kwargs)
            cls.built_in_class = cls
            return
        base = cls.built_in_class
        cls.name = base.name   # a game's subclass is still the built-in mode, by its name
        super().__init_subclass__(**kwargs)
        if refused := sorted(name for name in vars(cls) if _is_vukerys_private(base, name)):
            raise ConfigError(
                f"{cls.__name__} changes vukery's {base.name} mode, but "
                f"{', '.join(refused)} {'is' if len(refused) == 1 else 'are'} private to it, and "
                "may change in any version: override its public steps instead (its docs list "
                "them), or give a helper of your own another name."
            )


def _is_vukerys_private(base: type, name: str) -> bool:
    """A private name (not a dunder) that vukery's own classes define."""
    if not name.startswith("_") or name.startswith("__"):
        return False
    return any(name in vars(parent) for parent in base.__mro__)


def resolve(built_in: type[BuiltInMode], game_class: type[Mode]) -> type[Mode]:
    """What runs as a built-in mode when the game has a mode of the same name."""
    if issubclass(game_class, built_in):
        return game_class   # customized
    if built_in.is_optional:
        return game_class   # replaced
    raise ConfigError(
        f"modes: {built_in.name} is vukery's {built_in.__name__}, which a game can't replace. "
        f"Change it with a subclass of vukery.modes.{built_in.__name__}."
    )
