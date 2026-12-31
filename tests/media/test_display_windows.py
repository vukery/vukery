"""Where a display's window opens: full screen, or placed on its screen with at:."""

from types import SimpleNamespace

import pytest

from vukery.core.errors import ConfigError
from vukery.mc.app import Placed, placing
from vukery.media.server import DisplayConfig
from vukery.testing import expect

SCREEN = SimpleNamespace(x=1920, y=0)          # the second monitor, right of the first


def describe_a_displays_window():
    def it_fills_its_screen_by_default():
        expect(placing({"width": 800, "height": 480}, SCREEN)).to_equal(
            Placed({"fullscreen": True}),
        )

    def it_goes_where_at_says_on_its_screen_at_its_size():   # two displays on one 1280x480 monitor
        placed = placing({"width": 480, "height": 480, "at": [800, 0]}, SCREEN)
        expect(placed.window).to_equal({"width": 480, "height": 480, "style": "borderless"})
        expect(placed.location).to_equal((2720, 0))

    def it_reads_at_from_the_config():
        config = DisplayConfig.from_yaml("side", {"width": 480, "height": 480, "at": [800, 0]})
        expect(config.at).to_equal((800, 0))
        expect(DisplayConfig.from_yaml("main", {}).at).to_be_none()

    @pytest.mark.parametrize("at", [[800], "800, 0", [-1, 0]])
    def it_explains_a_mistake(at):
        with pytest.raises(ConfigError, match="at is where its window goes"):
            DisplayConfig.from_yaml("side", {"at": at})
