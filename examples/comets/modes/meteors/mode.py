"""Meteors: knock down all three meteor targets to light the comet at the scope.

Each meteor scores 1,000, and its light stays lit while it's down. The comet is a state machine,
each player's own: dark, then lit once all three are down, until the scope catches the ball,
which starts Comet Storm, flashing it until the storm's over. The meteors come back up a second
after the last one drops. The scope's shutter is open only while the comet's lit, and while the
scope has the ball, until it's out.
"""

from vukery import Mode, on
from vukery.shows import flash, lit, unlit

SHUT_AFTER = 1                # seconds after the scope kicks the ball out: it's past the shutter
TARGETS = {"dt_meteor_1": "l_meteor_1", "dt_meteor_2": "l_meteor_2", "dt_meteor_3": "l_meteor_3"}
COMET = {                     # each state's show, under one key: the next one replaces it
    "dark": unlit("l_comet"),
    "lit": lit("l_comet", "orange"),
    "storming": flash("l_comet", "orange"),
}


class Meteors(Mode):
    start_on = "ball_started"

    scoring = {
        "drop_target_dt_meteor_1_down": 1000,
        "drop_target_dt_meteor_2_down": 1000,
        "drop_target_dt_meteor_3_down": 1000,
        "drop_target_bank_meteors_down": 5000,
    }

    player_vars = {"comet": "dark"}     # the comet's state: dark, lit or storming

    def mode_start(self):
        if self.player.comet == "storming":          # a storm ends with its ball
            self.player.comet = "dark"
        self.go(self.player.comet)

    def mode_stop(self):
        self.machine.coils["c_shutter"].disable()

    @on.event("drop_target_dt_meteor_1_down", "drop_target_dt_meteor_2_down",
              "drop_target_dt_meteor_3_down")
    def light_meteor(self, device):
        self.light(TARGETS[device.name])

    @on.event("drop_target_bank_meteors_up")
    def unlight_meteors(self):
        for light in TARGETS.values():
            self.light(light, "off")

    @on.event("drop_target_bank_meteors_down")
    def meteors_down(self):
        if self.player.comet == "dark":              # in a storm, Comet Storm adds a ball
            self.go("lit")

    @on.switch("s_saucer")
    def catch_comet(self):
        self._shutter()               # open, to let the ball back out
        if self.player.comet == "lit":
            self.go("storming")
            self.post("comet_storm_lit")

    @on.event("mode_comet_storm_stopped")
    def storm_over(self):
        self.go("dark")

    @on.switch("s_saucer", state="inactive")
    def kicked_out(self):
        self.delay("shutter", SHUT_AFTER, self._shutter)

    def go(self, state):
        """The comet's next state, and its look."""
        self.player.comet = state
        self.play_show(COMET[state], key="comet")
        self._shutter()

    def _shutter(self):
        """Open while the comet's lit, or the scope has the ball."""
        shutter = self.machine.coils["c_shutter"]
        if self.player.comet == "lit" or self.machine.switches.is_active("s_saucer"):
            shutter.enable()
        else:
            shutter.disable()
