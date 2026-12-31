"""A game's mode can't define one of Mode's own methods: it would break the mode."""

import pytest

from vukery import Mode
from vukery.core.errors import ConfigError
from vukery.testing import expect


def describe_a_modes_own_names():
    def it_refuses_one_vukery_calls():
        with pytest.raises(ConfigError, match="MissionTimer: is_running, start: Mode's own"):

            class MissionTimer(Mode):
                def start(self, seconds):
                    pass

                def is_running(self, *names):
                    return True

    def it_refuses_a_private_one_too():
        with pytest.raises(ConfigError, match="_leave: Mode's own"):

            class Leaving(Mode):
                def _leave(self):
                    pass

    def it_takes_the_hooks():
        class Hooked(Mode):
            def mode_will_start(self):
                pass

            def mode_start(self):
                pass

            def mode_stop(self):
                pass

            def adjust_score(self, points, source):
                return points

        expect(Hooked.name).to_equal("hooked")

    def it_takes_a_setting_by_mpfs_name():
        class Lanes(Mode):
            priority = 300

        expect(Lanes.priority).to_equal(300)
