"""The base mode: three lanes with lane change, and a bonus multiplier ladder."""

from vukery import Bank, Ladder, Mode, on


class Base(Mode):
    start_on = "ball_started"

    scoring = {
        "lanes_hit": 100,        # any lane (a Bank event)
        "lanes_complete": 5000,  # all three lit
    }

    # What each player has of their own, and what it starts a game as
    # (smells fine: vuk what smells would say nothing reads them, as this game has no display)
    player_vars = {"lane_hits": 0, "last_lane": None}   # smells fine

    # A bank: the switch group's lanes light the light group's lights, one for one. The flipper
    # buttons shift the lit lanes left and right. Each player keeps their own (player.lanes: "x.x").
    lanes = Bank(
        "lanes",
        "l_lanes",
        rotate_left_on="s_left_flipper",
        rotate_right_on="s_right_flipper",
    )

    # A ladder: lit from the bottom step up (player.bonus_x: how many steps are lit).
    bonus_x = Ladder("l_bonus_x", color="orange")

    @on.event("lanes_complete")
    def raise_bonus_x(self):
        self.bonus_x.advance()

    @on.switch("lanes")          # a switch group works wherever a switch does
    def count_lane(self, index):
        self.player.lane_hits += 1
        self.player.last_lane = index    # 0, 1 or 2: where the switch is in the group
