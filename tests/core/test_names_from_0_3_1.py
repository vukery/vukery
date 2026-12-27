"""0.3.1's names for what a part plays, each turned into the show 0.3.2 plays: 0.4 drops them."""

import pytest

from vukery import BallSave, Carousel, ExtraBall, Mystery, Prize
from vukery.core.errors import ConfigError
from vukery.modes import Moment
from vukery.shows import sound
from vukery.testing import expect


def _steps(show):
    return show.made


def describe_a_sound_by_its_name():
    def it_is_a_moments_sound():
        expect(_steps(Moment(None, 0.75, "tilt1").show)).to_equal(_steps(sound("tilt1")))
        expect(_steps(Moment(None, sound="tilt3").show)).to_equal(_steps(sound("tilt3")))

    def it_is_a_prizes_sound():
        expect(_steps(Prize(None, "won", "ding").show)).to_equal(_steps(sound("ding")))
        expect(_steps(Prize(None, "won", sound="ding").show)).to_equal(_steps(sound("ding")))

    def it_is_a_carousels_sound():
        carousel = Carousel("tip", sound="whoosh")

        expect(_steps(carousel.settings.show)).to_equal(_steps(sound("whoosh")))


def describe_a_mysterys_sound():
    def it_is_vukerys_tick_by_its_name():
        mystery = Mystery(Prize(None, "won"), sound="mystery_tick")

        expect(mystery.is_ticking).to_be(True)

    def it_is_another_sound():
        mystery = Mystery(Prize(None, "won"), sound="ding")

        expect(_steps(mystery.show)).to_equal(_steps(sound("ding")))
        expect(mystery.is_ticking).to_be(False)

    def it_is_none():
        expect(Mystery(Prize(None, "won"), sound=None).show).to_be(None)


def describe_an_extra_balls_collected_by():
    def it_is_hit_by():
        expect(ExtraBall(collected_by="s_inlane").hit_by).to_equal("s_inlane")


def describe_a_ball_saves_light():
    def it_is_a_show_flashing_its_lights():
        saving = BallSave(light=("l_one", "l_two"), light_color="ffa500", light_flash=0.5)
        on, off = _steps(saving.show)

        expect(on.duration).to_equal(0.5)
        expect([(light.target, light.color) for light in on.lights]).to_equal(
            [("l_one", "ffa500"), ("l_two", "ffa500")],
        )
        expect([light.color for light in off.lights]).to_equal(["off", "off"])

    def it_flashes_for_more_than_no_time():
        with pytest.raises(ConfigError, match="more than 0 seconds"):
            BallSave(light="l_one", light_flash=0)
