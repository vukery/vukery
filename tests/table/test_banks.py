"""A bank of drop targets with one switch for them all (COMBAT's B.O.M.B.S.), played as vuk me
plays it: each target makes the switch active a moment as it drops, the last makes the bank's
all down switch active, and its reset coil raises them all."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from tests.table.drawn import table
from vukery.core.errors import ConfigError
from vukery.media.dashboard import _with_coils
from vukery.table.bank import cut
from vukery.table.config import check
from vukery.table.parts import Moving, Parts, parts
from vukery.table.play import Play
from vukery.table.setup import Setup
from vukery.table.target import DropTarget
from vukery.testing import expect

BANK = {"targets": 5, "all_down": "s_bank_down", "reset_coil": "c_bank_reset"}
PLACED = {"s_bank": (0.5, 1.4)}


def _bank():
    """A table with a bank of five, side by side across it, and what it says."""
    made = parts({"banks": {"s_bank": BANK}}, {}, PLACED, 2.0)
    (whole,) = made.targets
    return Play(table(targets=cut(whole, 5)), Setup(parts=made))


def _knock(play, target):
    """A ball into ``target``, from under it: the switch changes, as they come."""
    ball = play.table.add(target.x, target.y - 0.05)
    ball.vy = 1.0
    said = [m for _ in range(30) for m in play.step(0.01)]
    play.table.balls.remove(ball)
    return said


def _state(pulses):
    return {"rules": {}, "switches": {}, "coils": {"c_bank_reset": {"pulses": pulses}}}


def describe_a_bank_of_drop_targets():
    def it_is_cut_into_its_targets_side_by_side():
        whole = DropTarget("s_bank", 0.5, 1.4, angle=270.0, width=0.25)
        made = cut(whole, 5)
        expect([round(t.x, 3) for t in made]).to_equal([0.4, 0.45, 0.5, 0.55, 0.6])
        expect({round(t.width, 3) for t in made}).to_equal({0.05})
        expect({t.name for t in made}).to_equal({"s_bank"})

    def it_closes_its_switch_a_moment_for_each_target_that_drops():
        play = _bank()
        said = _knock(play, play.table.targets[0])
        expect([(m["name"], m["state"]) for m in said]).to_equal([("s_bank", 1), ("s_bank", 0)])
        expect([t.is_up for t in play.table.targets]).to_equal([False, True, True, True, True])

    def it_closes_its_all_down_switch_once_the_last_one_drops():
        play = _bank()
        said = [m for target in play.table.targets for m in _knock(play, target)]
        expect(said[-3:]).to_contain({"type": "switch", "name": "s_bank_down", "state": 1})
        expect([m["name"] for m in said].count("s_bank_down")).to_equal(1)

    def it_raises_them_all_and_opens_all_down_when_its_reset_coil_fires():
        play = _bank()
        for target in play.table.targets:
            _knock(play, target)
        play.update(_state(0))
        play.update(_state(1))
        expect([t.is_up for t in play.table.targets]).to_equal([True] * 5)
        expect(play.step(0.001)).to_contain({"type": "switch", "name": "s_bank_down", "state": 0})

    def it_rises_by_itself_when_a_hardware_rule_fires_its_reset_coil():
        layout = {"autofire_coils": [{"name": "bank_rule", "coil": "c_bank_reset",
                                      "switch": "s_bank_down"}]}
        made = parts({"banks": {"s_bank": BANK}}, layout, PLACED, 2.0)
        (whole,) = made.targets
        play = Play(table(targets=cut(whole, 5)), Setup(parts=made))
        ruled = {"rules": {"bank_rule": True}, "switches": {}, "coils": {}}
        play.update(ruled)
        for target in play.table.targets:
            _knock(play, target)
        play.update(ruled)
        expect([t.is_up for t in play.table.targets]).to_equal([True] * 5)
        expect(play.step(0.001)).to_contain({"type": "switch", "name": "s_bank_down", "state": 0})

    def it_takes_its_shape_from_the_section_without_paint():
        made = parts({"banks": {"s_bank": {**BANK, "angle": 0, "width": 0.04}}}, {}, PLACED, 2.0)
        (whole,) = made.targets
        expect((whole.angle, round(whole.width, 3))).to_equal((0.0, 0.2))


def describe_a_drop_target_painted_in_the_map():
    def it_comes_back_up_when_its_reset_coil_fires():
        knocked = DropTarget("s_meteor", 0.5, 1.4, is_up=False)
        painted = replace(knocked)                  # the table's: shaped from the paint
        made = Parts(targets=[knocked], resets={"c_bank_reset": ("s_meteor",)})
        moving = Moving(made, table(targets=[painted]))
        moving.update(_state(0), 0.0)
        moving.update(_state(1), 0.0)
        expect(painted.is_up).to_be_true()


def describe_a_banks_settings():
    def it_needs_how_many_targets():
        with pytest.raises(ConfigError, match="targets: how many"):
            check({"banks": {"s_bank": {"all_down": "s_bank_down"}}})

    def it_needs_switches_and_a_coil_the_machine_has():
        machine = SimpleNamespace(coils={"c_bank_reset": object()},
                                  switches=SimpleNamespace(switches={"s_bank": object()}))
        with pytest.raises(ConfigError, match="no switch named s_bank_down"):
            _with_coils(machine, {"banks": {"s_bank": BANK}})
        with pytest.raises(ConfigError, match="reset_coil: no coil named c_nope"):
            _with_coils(machine, {"banks": {"s_bank": {"targets": 5, "reset_coil": "c_nope"}}})


def describe_a_painted_bank():
    def _painted(draw_on):
        from PIL import Image, ImageDraw

        from vukery.table.field import Field
        from vukery.table.painted import found
        from vukery.table.play import shaped
        from vukery.table.table import Level

        image = Image.new("RGB", (400, 800), "white")
        draw_on(ImageDraw.Draw(image))
        made = parts({"banks": {"s_bank": BANK}}, {}, PLACED, 2.0)
        level = Level(Field.from_image(image))
        return shaped(made.targets, {"playfield": found(image)}, {"playfield": level}, made.banks)

    def it_cuts_one_long_patch_into_its_targets():
        targets = _painted(lambda d: d.rectangle((100, 236, 300, 244), fill=(255, 0, 255)))
        expect(sorted(round(t.x, 2) for t in targets)).to_equal([0.3, 0.4, 0.5, 0.6, 0.7])

    def it_makes_each_patch_painted_a_target():
        def three(draw):
            for left in (100, 180, 260):
                draw.rectangle((left, 236, left + 40, 244), fill=(255, 0, 255))
        targets = _painted(three)
        expect(sorted(round(t.x, 2) for t in targets)).to_equal([0.3, 0.5, 0.7])
