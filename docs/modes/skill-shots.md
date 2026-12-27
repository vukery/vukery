# Skill shots

A skill shot pays for a shot off the ball's launch: a lane, a hole, a well
timed plunge. Declare it on a mode, as a [bank](groups.md) is, and score its
event:

```python
from vukery import Mode, SkillShot


class Skill(Mode):
    start_on = "ball_started"
    scoring = {"skill_shot_hit": 25000}

    skill_shot = SkillShot("s_top_lane", lasts=5, show=top_lane_flashing)
```

## How it works

- **Lit by the ball's launch:** the ball's first plunge out of a plunger lane
  (`ball_plunged`) lights it for `lasts` seconds. Only that one: a later plunge
  on the same ball (a ball save's, a multiball's) doesn't light it, and puts it
  out if it's still lit. A ball that rolls back into the lane wasn't launched:
  its next plunge lights it again, with the whole time.
- **Hit:** one of `hit_by`, switches or events, while it's lit posts
  `<name>_hit`, and it's out. With `will_block`, nothing else scores that
  switch: not its own mode's scoring, nor a lower-priority mode's.
- **Missed:** its time ran out, or the ball hit another playfield switch first (one tagged
  `playfield_active`, other than its own): `<name>_missed`. `hits_before` lets the ball hit
  that many others on the way and still make it: `hits_before=1` for a shot that has to go
  through a lane first.
- `<name>_lit` as it's lit, and `show` plays while it is. `self.skill_shot.disable()` puts it out and keeps
  it out until `enable()`; `is_lit` reads it. `light()` lights it for its time from now, and
  `unlight()` puts it out, as a hit or a miss does, without either's event.

A skill shot is a [shot](shots.md) lit by the ball's launch and missed by the playfield: it takes a
shot's options too.

## A window before the launch

With `lit_on`, events light it instead of the launch, as long as the ball
hasn't been launched yet: a window to plunge in, the plunge being the shot.
[Grand Prix](https://github.com/deathsave/grand-prix) pays for a plunge on its
countdown's final ding:

```python
on_the_ding = SkillShot(
    ("ball_plunged", "s_hole_backfire"),   # the hole too: a plunge the lane didn't see
    lit_on="off_the_line_open",
    lasts=0.9,
    name="off_the_line",
)
```

## Settings

| Setting | Default | |
|---|---|---|
| `hit_by` | (required) | switches or events, or one |
| `lasts` | `10` | seconds it's lit |
| `lit_on` | | events that light it before the launch, instead of the launch |
| `hits_before` | `0` | other playfield switches the ball can hit first |
| `show` | | played while it's lit |
| `will_block` | `false` | nothing else scores its switch |
| `name` | the attribute's | its events: `<name>_hit`, `<name>_missed` |

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

MPF has no skill shot of its own. Its how-to builds one as a mode from several
parts: shots and a shot group for the lanes, a shot profile for lit and
unlit, a timer started on the plunger lane's `eject_success` that fails it
when it runs out, a state machine so a hit and a miss can't both count, and
`variable_player` for the points. vukery's is one part, with these differences:

| MPF's how-to | vukery | Why |
|---|---|---|
| a mode, shots, a shot group, a profile, a timer and a state machine | `SkillShot(...)` on a mode | every skill shot needs the same pieces; one part says them once |
| the timer starts on the plunger lane's `eject_success`, every eject | it's lit by the ball's launch only: not a ball save's, not a multiball's, and again if the ball rolls back | a skill shot is the launch's; a saved ball shouldn't get a second try, and a plunge that rolls back never left |
| `timer_<name>_complete` fails it | `<name>_missed`, when its time runs out or the ball hits something else first | a skill shot is a clean shot: hitting anything else first is a miss, as on most machines. MPF's how-to only times it out; `hits_before` allows a few |
| `skill_success`, `skill_failed` from the state machine | `<name>_hit`, `<name>_missed`, once each a launch | it goes out on either, so they can't both happen |
| lanes that rotate with the flippers (the cookbook's lane change) | not yet: a [bank](groups.md) rotates its lit lane, but a skill shot doesn't take one | no game here has needed it; it's the next thing a skill shot would grow |
| `variable_player` on `skill_success` | the mode's `scoring` on `<name>_hit` | as any event's points |
