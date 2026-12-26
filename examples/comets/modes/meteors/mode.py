"""Meteors: knock down all three meteor targets to light the comet at the scope.

Each meteor scores 1,000, and its light stays lit while it's down. With all three down, the
comet's lit until the ball's caught by the scope, which starts Comet Storm; the meteors come
back up a second after the last one drops. The scope's shutter is open only while the comet's
lit, and while the scope has the ball, until it's out.
"""

from vukery import Mode, on

SHUT_AFTER = 1                # seconds after the scope kicks the ball out: it's past the shutter
TARGETS = {"dt_meteor_1": "l_meteor_1", "dt_meteor_2": "l_meteor_2", "dt_meteor_3": "l_meteor_3"}


class Meteors(Mode):
    start_on = "ball_started"

    scoring = {
        "drop_target_dt_meteor_1_down": 1000,
        "drop_target_dt_meteor_2_down": 1000,
        "drop_target_dt_meteor_3_down": 1000,
        "drop_target_bank_meteors_down": 5000,
    }

    player_vars = {"is_comet_lit": False}

    def mode_start(self):
        self._show_comet()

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
    def light_comet(self):
        self.player.is_comet_lit = True
        self._show_comet()

    @on.switch("s_saucer")
    def catch_comet(self):
        self._shutter()               # open, to let the ball back out
        if self.player.is_comet_lit and not self.is_running("comet_storm"):
            self.player.is_comet_lit = False
            self._show_comet()
            self.post("comet_storm_lit")

    @on.switch("s_saucer", state="inactive")
    def kicked_out(self):
        self.delay("shutter", SHUT_AFTER, self._shutter)

    def _show_comet(self):
        self.light("l_comet", "orange" if self.player.is_comet_lit else "off")
        self._shutter()

    def _shutter(self):
        """Open while the comet's lit, or the scope has the ball."""
        shutter = self.machine.coils["c_shutter"]
        if self.player.is_comet_lit or self.machine.switches.is_active("s_saucer"):
            shutter.enable()
        else:
            shutter.disable()
