# Credits

!!! note "What works"
    Built: coins, pricing, what a game costs, awards, earnings, the screens.
    Tried in specs, not with a coin mech yet. MPF's credit expiration times, coin
    lockout output, service credit switch and tokens come later.

An optional [built-in mode](index.md), as MPF's `credits`. List it in `modes:`,
and say what your coin switches are worth:

```yaml
modes:
  - credits
```

```python
# modes/credits/mode.py
from vukery.modes import Coin, Credits


class GrandPrixCredits(Credits):
    coins = (Coin("s_credit", 0.25),)
    pricing = {"50c a game, 3 for $1": ((0.50, 1), (1, 3))}
    maximum = 30
```

**It starts on free play.** The operator changes that with the `free_play`
[setting](../../running/settings-and-audits.md), in
[maintenance](maintenance.md)'s adjustments. A machine that should start on credit
play sets the default:

```yaml
settings:
  free_play:
    label: Free play
    sort: 100
    key_type: int
    values:
      0: "Off"
      1: "On"
    default: 0
```

## On credit play

- **Each player takes a credit** as they join. Without one, start shows `INSERT
  COINS` and posts `not_enough_credits`. It asks last: with a ball missing,
  the machine looks for the ball, and doesn't ask for money it can't use.
- **Coins add up** to parts of a credit: a quarter toward 50c is `1/2`.
- **A match is a credit** for each player who [matched](match.md), and a
  [replay](replay.md) is one, instead of its extra ball.
- **Credits last** through a restart. A slam tilt takes them all, as in MPF.

On free play, coins buy nothing and awards do nothing, but the money is still
counted, since it's in the cash box.

## Pricing

Each pricing has a name, which players and the operator read, and what some money
buys as `(price, credits)`. The first is the price of one credit, and each one
after it is a better deal.

Coins count toward the deals in any order: with 3 for $1, the fourth quarter adds a
credit and a half. They start over when a game starts, and again at player 1's second ball,
once everyone's in.

With more than one, the operator picks, in the `credits_pricing` setting the mode
adds ("Pricing"). The first is the default:

```python
    pricing = {
        "50c a game, 3 for $1": ((0.50, 1), (1, 3)),
        "75c a game, 3 for $2": ((0.75, 1), (2, 3)),
    }
```

## Awarding credits

Any mode can, saying what for. The earnings count them by that name:

```python
self.machine.modes["credits"].award(1, "mystery")
```

An operator's free credit is a [maintenance item](maintenance.md):

```python
def add_credit(mode):
    mode.machine.modes["credits"].award(1, "service")


class GrandPrixMaintenance(Maintenance):
    items = (MenuItem("ADD A CREDIT", add_credit),)
```

## Earnings

`data/earnings.yaml` keeps the money, the coins from each slot, paid and free
games, and the credits awarded. They're in maintenance's
[audits](maintenance.md#audits), with **RESET EARNINGS**, and in `vuk what audits`:

```text
Earnings:
    $12.75  earnings
        51  coins s_credit
        31  paid games
         2  free games
         5  credits match
```

A `Coin`'s `label` is its name there: `Coin("s_left_coin", 0.25, label="Left slot")`.

Tag the coin switches `no_audit_free`, so that on free play the auditor doesn't report
them as broken.

## Events

MPF's:

| Event | When |
|---|---|
| `credits_added` | a coin or an award added some |
| `not_enough_credits` | someone pressed start without one |
| `max_credits_reached` | there were more than `maximum`; the rest are lost |
| `enabling_free_play`, `enabling_credit_play` | it changed |

It listens for these: `enable_free_play`, `enable_credit_play`,
`toggle_credit_play`, `credits_reset`, `earnings_reset`, `factory_reset` (both of those) and
`slam_tilt`.

## Its settings

| Setting | Default |
|---|---|
| `coins` | none: a machine has to say |
| `pricing` | `{"50c a game": ((0.50, 1),)}` |
| `maximum` | `0`: no limit |
| `look` | `Credits.Look(added=Moment(credits_added, 5), needed=Moment(credits_needed, 3))` |

A `Moment` (from `vukery.modes`) is a scene, its seconds and a show (`sound("coin")` for a sound).

Scenes read `{credits.text}` (`FREE PLAY`, or `CREDITS 2 1/2`),
`{credits.value}` (`2 1/2`) and `{credits.pricing}`, any time, so attract can show
them:

```python
Text("{credits.text}", x=0.97, y=0.06, size=0.05, anchor="right")
```

## Its steps

Override any of these in the mode's subclass (see [changing a built-in mode](index.md#changing-one)). A step keeps the events it runs on; call `super()` to keep what it does.

| Step | When |
|---|---|
| `coin(coin)` | a coin goes in: counted, and credits bought with it |
| `award(credit, reason)` | a game gives credits (none on free play) |
| `matched(winners)` | a match won: a credit for each winner |
| `replayed(award)` | a replay won in credit play: a credit |
| `player_joins()` | a player joins: a credit taken, or a free game counted |
| `clear()` | every credit taken (a slam tilt, `credits_reset`) |
| `reset_earnings()` | the earnings back to nothing |
| `show(moment)` / `hide()` | a moment's look, and taking it away |

| Decision | Returns |
|---|---|
| `can_play()` | whether a game can start or a player join (and if not, it says so) |

It also tells `is_free_play` (the operator's setting), `units` (the credits
there are, in the smallest part of one a coin or price makes) and
`pricing_name` (the pricing in use).

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../../getting-started/coming-from-mpf.md).

| MPF | vukery |
|---|---|
| `credits: switches:` (`switch`, `value`, `label`) | `coins = (Coin(switch, value, label),)` |
| `pricing_tiers:` (`price`, `credits`) | a pricing, `((price, credits), …)` |
| `max_credits` | `maximum` |
| `free_play: yes` | the `free_play` setting, and its default |
| `events:` for a match or a replay | built in; `award()` for the rest |
| `credits_string`, `credits_value`, `credits_whole_num`, `credits_numerator`, `credits_denominator`, `credit_units` | the same machine variables |
| `price_per_game_string_0` | `{credits.pricing}` |
| the slides in the mode's config | the `look` |
| `persist_credits_while_off_time` | credits are always kept |
| `data/earnings.yaml` | the same file, with simpler entries: start it over |
