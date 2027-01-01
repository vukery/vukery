"""Switches painted in the map, as walls: blue rubbers (a slingshot's kicking face, a pop
bumper's ring) and yellow targets. A ball against the paint hits the switch placed nearest it;
against black, nothing."""

from PIL import Image, ImageDraw

from vukery.table.field import Field
from vukery.table.painted import found, owners, rubbers, shape
from vukery.table.play import shaped, spinning
from vukery.table.setup import Setup
from vukery.table.table import Level, Spot, Table
from vukery.table.target import THICK, DropTarget
from vukery.testing import expect

ACROSS, DOWN = 400, 800
BLUE, YELLOW, MAGENTA = (0, 0, 255), (255, 255, 0), (255, 0, 255)
GREEN, RED = (0, 255, 0), (255, 0, 0)


def _table(draw_on, switches, paint="blue"):
    """A table drawn by ``draw_on``, its switches at ``switches`` ({name: (x, y)}), rubbers
    (``paint`` blue) or targets (yellow)."""
    image = Image.new("RGB", (ACROSS, DOWN), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, ACROSS - 1, DOWN - 1), outline="black", width=8)
    draw_on(draw)
    level = Level(Field.from_image(image), slope=0.0)
    owned = owners(found(image)[paint], switches, level.size)
    level = Level(level.field, 0.0, painted=owned)
    spots = [Spot(name, x, y, is_rubber=paint == "blue", is_painted=name in owned.values())
             for name, (x, y) in switches.items()]
    return Table({"playfield": level}, switches=spots)


def _sling(draw):
    """A block across the middle: its top face blue, its bottom black."""
    draw.rectangle((100, 380, 300, 420), fill="black")
    draw.rectangle((100, 380, 300, 384), fill=BLUE)


def _closed(table, ball, seconds=0.5):
    return [c.name for c in table.step(seconds) if c.kind == "switch" and c.state]


def describe_a_painted_rubber():
    def it_closes_its_switch_for_a_ball_against_the_blue():
        table = _table(_sling, {"s_sling": (0.5, 1.0)})
        ball = table.add(0.5, 1.2)
        ball.vy = -1.0
        expect(_closed(table, ball)).to_contain("s_sling")

    def it_closes_nothing_for_a_ball_against_the_black():
        table = _table(_sling, {"s_sling": (0.5, 1.0)})
        ball = table.add(0.5, 0.8)
        ball.vy = 1.0
        expect(_closed(table, ball)).to_equal([])

    def it_kicks_a_ball_straight_off_the_blue():
        table = _table(_sling, {"s_sling": (0.5, 1.0)})
        ball = table.add(0.5, 1.2)
        ball.vy = -1.0
        while "s_sling" not in [c.name for c in table.step(0.001)]:
            pass                                        # until it's hit, as the coil fires
        table.kick("s_sling", 3.0)
        expect(ball.vy).to_be_greater_than(2.5)

    def it_belongs_to_the_switch_placed_nearest():
        def two(draw):
            draw.ellipse((60, 160, 140, 240), fill=BLUE)       # a pop, top left
            draw.ellipse((260, 160, 340, 240), fill=BLUE)      # and one top right
        table = _table(two, {"s_pop_left": (0.25, 1.5), "s_pop_right": (0.75, 1.5)})
        ball = table.add(0.75, 1.65)
        ball.vy = -1.0
        expect(_closed(table, ball)).to_equal(["s_pop_right"])

    def it_closes_all_the_way_round_a_pop():
        def pop(draw):
            draw.ellipse((160, 360, 240, 440), fill=BLUE)
        table = _table(pop, {"s_pop": (0.5, 1.0)})
        ball = table.add(0.65, 1.0)
        ball.vx = -1.0
        expect(_closed(table, ball)).to_contain("s_pop")


def _target(draw):
    """A wide stand-up target across the middle, painted yellow."""
    draw.rectangle((120, 396, 280, 404), fill=YELLOW)


def describe_a_rubber_that_doesnt_kick():
    def it_is_navy_and_counts_blue_as_rubber_too_but_not_black_or_a_soft_edge():
        image = Image.new("RGB", (4, 1), "white")
        for column, colour in enumerate(((0, 0, 128), BLUE, (0, 0, 0), (128, 128, 128))):
            image.putpixel((column, 0), colour)
        expect(sorted(rubbers(image))).to_equal([(0, 0), (1, 0)])


def describe_a_painted_target():
    def it_closes_its_switch_for_a_ball_that_hits_it():
        table = _table(_target, {"s_standup": (0.5, 0.98)}, paint="yellow")
        ball = table.add(0.62, 0.8)
        ball.vy = 1.0
        expect(_closed(table, ball)).to_contain("s_standup")

    def it_is_a_wall_the_ball_bounces_off():
        table = _table(_target, {"s_standup": (0.5, 0.98)}, paint="yellow")
        ball = table.add(0.5, 0.8)
        ball.vy = 1.0
        table.step(0.4)
        expect(ball.y).to_be_less_than(1.0)
        expect(ball.vy).to_be_less_than(0.0)


def _drops(draw_on):
    image = Image.new("RGB", (ACROSS, DOWN), "white")
    draw_on(ImageDraw.Draw(image))
    return image


def describe_a_painted_drop_target():
    def it_is_floor_in_the_map_the_table_puts_its_wall_up():
        image = _drops(lambda d: d.rectangle((150, 396, 250, 404), fill=MAGENTA))
        expect(Field.from_image(image).distance(0.5, 1.0)).to_be_greater_than(0.05)

    def it_is_shaped_as_painted():
        image = _drops(lambda d: d.rectangle((150, 396, 250, 404), fill=MAGENTA))
        (patch,) = found(image)["magenta"]
        x, y, angle, width = shape(patch, image.size)
        expect((round(x, 2), round(y, 2), round(width, 2))).to_equal((0.5, 1.0, 0.25))
        expect(round(angle) % 180).to_equal(90)       # its face looks up and down the table

    def it_shapes_the_drop_target_placed_nearest():
        def two(draw):
            draw.rectangle((60, 396, 140, 404), fill=MAGENTA)
            draw.line((260, 360, 340, 440), fill=MAGENTA, width=8)    # slanted, on the right
        image = _drops(two)
        level = Level(Field.from_image(image))
        left, right = DropTarget("s_left", 0.3, 1.1), DropTarget("s_right", 0.7, 1.1)
        made = shaped([left, right], {"playfield": found(image)}, {"playfield": level})
        expect([round(t.x, 2) for t in made]).to_equal([0.25, 0.75])
        expect(round(made[1].width, 2)).to_be_greater_than(0.25)

    def it_faces_the_floor_not_the_wall_behind_it():
        for wall, facing in (((150, 404, 250, 460), 90), ((150, 340, 250, 396), 270)):
            def against(draw, wall=wall):
                draw.rectangle(wall, fill="black")
                draw.rectangle((150, 396, 250, 404), fill=MAGENTA)
            image = _drops(against)
            level = Level(Field.from_image(image))
            (made,) = shaped([DropTarget("s_drop", 0.5, 1.0)], {"playfield": found(image)},
                             {"playfield": level})
            expect(round(made.angle) % 360).to_equal(facing)

    def it_puts_its_face_at_the_front_of_the_paint():
        def thick(draw):
            draw.rectangle((150, 404, 250, 460), fill="black")
            draw.rectangle((150, 380, 250, 404), fill=MAGENTA)     # 24 pixels deep
        image = _drops(thick)
        level = Level(Field.from_image(image))
        (made,) = shaped([DropTarget("s_drop", 0.5, 1.0)], {"playfield": found(image)},
                         {"playfield": level})
        edge = (800 - 380) / 400                    # its front, in widths
        expect(abs(made.y + THICK - edge)).to_be_less_than(0.003)   # its front face there

    def it_leaves_a_drop_target_with_no_paint_as_configured():
        image = _drops(lambda d: None)
        level = Level(Field.from_image(image))
        target = DropTarget("s_drop", 0.4, 1.2, angle=270, width=0.05)
        expect(shaped([target], {"playfield": found(image)}, {"playfield": level})).to_equal(
            [target])


CYAN = (0, 255, 255)


def _lane():
    """A rollover painted across the middle of an open box."""
    image = Image.new("RGB", (ACROSS, DOWN), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, ACROSS - 1, DOWN - 1), outline="black", width=8)
    draw.rectangle((180, 390, 220, 410), fill=CYAN)
    level = Level(Field.from_image(image), slope=0.0)
    rolled = owners(found(image)["cyan"], {"s_lane": (0.5, 1.05)}, level.size)
    level = Level(level.field, 0.0, rolled=rolled)
    return Table({"playfield": level}, switches=[Spot("s_lane", 0.5, 1.05, is_painted=True)])


def describe_a_painted_rollover():
    def it_is_floor_in_the_map():
        image = _drops(lambda d: d.rectangle((180, 390, 220, 410), fill=CYAN))
        expect(Field.from_image(image).distance(0.5, 1.0)).to_be_greater_than(0.05)

    def it_closes_its_switch_for_a_ball_rolling_over_it():
        table = _lane()
        ball = table.add(0.5, 0.8)
        ball.vy = 1.0
        changes = [(c.name, c.state) for c in table.step(0.6) if c.kind == "switch"]
        expect(changes).to_equal([("s_lane", 1), ("s_lane", 0)])     # over it, and past it
        expect(ball.y).to_be_greater_than(1.2)                        # not slowed: it rolls

    def it_closes_nothing_for_a_ball_beside_it():
        table = _lane()
        ball = table.add(0.2, 0.8)
        ball.vy = 1.0
        expect(_closed(table, ball, 0.6)).to_equal([])

    def it_belongs_to_the_switch_placed_nearest():
        image = _drops(lambda d: (d.rectangle((60, 390, 100, 410), fill=CYAN),
                                  d.rectangle((300, 390, 340, 410), fill=CYAN)))
        spots = {"s_left": (0.2, 1.1), "s_right": (0.8, 1.1)}
        owned = owners(found(image)["cyan"], spots, image.size)
        expect(sorted(set(owned.values()))).to_equal(["s_left", "s_right"])


def _spinner(draw):
    """A lane's spinner: its blade across it, green alone."""
    draw.rectangle((180, 396, 220, 404), fill=GREEN)


def describe_a_painted_spinner():
    def it_is_green_alone_and_floor_in_the_map():
        table = _table(_spinner, {"s_spinner": (0.5, 1.0)}, paint="spinner")
        expect(table.levels["playfield"].field.distance(0.5, 1.0)).to_be_greater_than(0.0)

    def it_is_a_gate_not_a_spinner_with_red_beside_it():
        image = Image.new("RGB", (ACROSS, DOWN), "white")
        draw = ImageDraw.Draw(image)
        _spinner(draw)
        draw.rectangle((180, 405, 220, 412), fill=RED)
        expect(found(image)["spinner"]).to_equal([])

    def it_makes_the_switch_placed_nearest_a_spinner_its_blade_the_way_its_painted():
        image = Image.new("RGB", (ACROSS, DOWN), "white")
        _spinner(ImageDraw.Draw(image))
        level = Level(Field.from_image(image), slope=0.0)
        level = Level(level.field, 0.0,
                      rolled=owners(found(image)["spinner"], {"s_spinner": (0.5, 1.0)}, level.size))
        made = spinning(Setup(), {"playfield": found(image)}, {"playfield": level})
        expect(made.parts.spinners).to_equal(frozenset({"s_spinner"}))
        expect(round(made.parts.blades["s_spinner"]) % 180).to_equal(90)
