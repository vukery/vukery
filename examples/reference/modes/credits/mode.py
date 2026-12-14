"""Credits: what the coin switch is worth, and what a game costs."""

from vukery.modes import Coin, Credits


class ReferenceCredits(Credits):
    coins = (Coin("s_coin", 0.25, label="Quarters"),)      # switch, worth, name in the audits
    pricing = {                                            # several: the operator picks one
        "50c a game, 3 for $1": ((0.50, 1), (1, 3)),       # (price, credits): 1 credit first
        "25c a game": ((0.25, 1),),
    }
    max_credits = 30                                       # default: 0, no limit
