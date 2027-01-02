"""The media protocol: what a media controller knows, and the engine's socket server."""

import asyncio
from pathlib import Path

import pytest

from vukery.core.clock import RealClock
from vukery.core.errors import ConfigError
from vukery.core.machine import Machine
from vukery.mc.app import Wire, connect
from vukery.mc.state import MediaState
from vukery.media import protocol
from vukery.media.scenes import Image, Scene, Text, build, scene
from vukery.testing import expect

EXAMPLE = Path(__file__).parents[2] / "examples" / "display"


MAINTENANCE_SCENES = {
    "maintenance_menu",
    "maintenance_switches",
    "maintenance_coils",
    "maintenance_lights",
    "maintenance_adjustments",
    "maintenance_audits",
}


def welcome(scene=None, **overrides):
    shown = scene or Scene(
        Text("{player.score:,}"),
        Text("BALL {player.ball}"),
        Text("{player.missing}"),
    )
    message = {
        "type": "welcome",
        "displays": {"main": {"width": 800, "height": 480}},
        "scenes": {"score": shown.to_data()},
        "showing": {"main": "score"},
        "player": 1,
        "players": {"1": {"score": 12340, "ball": 2}},
    }
    return {**message, **overrides}


class Clock:  # a media controller's clock, moved by hand
    def __init__(self):
        self.time = 0.0

    def __call__(self):
        return self.time


def _texts(state, display="main"):
    return [(t.text, round(t.x, 3), round(t.y, 3)) for t in state.texts(display)]


def describe_media_state():
    def it_fills_in_live_values():
        state = MediaState()
        state.apply(welcome())
        expect([t.text for t in state.texts("main")]).to_equal(["12,340", "BALL 2", ""])

    def it_fills_in_any_players_values():
        state = MediaState()
        state.apply(welcome(Scene(Text("{players[1].score:,}"), Text("{players[2].score:02,}"))))
        expect([t.text for t in state.texts("main")]).to_equal(["12,340", ""])   # no player 2 yet
        state.apply({"type": "player", "number": 2, "vars": {"score": 0}})
        expect([t.text for t in state.texts("main")]).to_equal(["12,340", "00"])

    def it_scales_clipping_to_the_framebuffer():  # pyglet may already count window units in pixels
        from vukery.mc.app import pixel_ratio

        class Window:
            def __init__(self, width, framebuffer):
                self.width, self.framebuffer = width, framebuffer

            def get_framebuffer_size(self):
                return self.framebuffer, 0

        expect(pixel_ratio(Window(1280, 2560))).to_equal(2.0)
        expect(pixel_ratio(Window(2560, 2560))).to_equal(1.0)

    def it_follows_player_changes_and_turns():
        state = MediaState()
        state.apply(welcome())
        state.apply({"type": "player", "number": 2, "vars": {"score": 50, "ball": 1}})
        state.apply({"type": "turn", "number": 2})
        expect([t.text for t in state.texts("main")][:2]).to_equal(["50", "BALL 1"])

    def it_keeps_the_last_games_scores_until_the_next_game():
        state = MediaState()
        state.apply(welcome(Scene(Text("{players[1].score:,}"), Text("{players[2].score:,}"))))
        state.apply({"type": "player", "number": 2, "vars": {"score": 500}})
        state.apply({"type": "turn", "number": None})               # game over: attract
        expect([t.text for t in state.texts("main")]).to_equal(["12,340", "500"])

        state.apply({"type": "player", "number": 1, "vars": {"score": 0}})   # a new game
        expect([t.text for t in state.texts("main")]).to_equal(["0", ""])

    def it_shows_nothing_for_an_unknown_or_empty_scene():
        state = MediaState()
        state.apply(welcome())
        state.apply({"type": "show", "display": "main", "scene": None})
        expect(state.texts("main")).to_equal([])

    def it_ignores_messages_it_doesnt_know():  # so the protocol can grow
        state = MediaState()
        state.apply(welcome())
        state.apply({"type": "something_new", "x": 1})
        expect(state.connected).to_be_true()

    def it_notices_the_engine_stopping():
        state = MediaState()
        state.apply({"type": "bye"})
        expect(state.engine_stopped).to_be_true()


def describe_scenes():
    def it_places_a_nested_scene_inside_its_parent():
        inner = Scene(Text("in", x=0.0, y=1.0, size=0.5), background="202060")
        state = MediaState()
        state.apply(welcome(Scene(inner.placed(x=0.75, y=0.25, width=0.5, height=0.5))))
        rect, text = state.draws("main")
        expect((rect.x, rect.y, rect.width, rect.height, rect.color)).to_equal(
            (0.5, 0.0, 0.5, 0.5, "202060")
        )
        # the inner scene's top-left corner
        expect((text.x, text.y, text.size)).to_equal((0.5, 0.5, 0.25))

    def it_slides_an_actor_in_when_the_scene_appears():
        clock = Clock()
        state = MediaState(now=clock)
        state.apply(welcome(Scene(Text("A"))))
        state.scenes["jackpot"] = Scene(Text("JACKPOT").enters("left", seconds=1)).to_data()
        state.apply({"type": "show", "display": "main", "scene": "jackpot"})
        expect(_texts(state)).to_equal([("JACKPOT", -0.5, 0.5)])   # a display to the left
        clock.time = 0.5
        expect(_texts(state)).to_equal([("JACKPOT", 0.25, 0.5)])   # eased: most of the way already
        clock.time = 1.0
        expect(_texts(state)).to_equal([("JACKPOT", 0.5, 0.5)])

    def it_slides_an_actor_out_over_the_next_scene_when_its_scene_goes():
        clock = Clock()
        state = MediaState(now=clock)
        state.apply(welcome(Scene(Text("BYE").exits("top", seconds=1), Text("STAYS"))))
        state.scenes["next"] = Scene(Text("NEXT")).to_data()
        state.apply({"type": "show", "display": "main", "scene": "next"})
        # "STAYS" has no exit: gone
        expect(_texts(state)).to_equal([("NEXT", 0.5, 0.5), ("BYE", 0.5, 0.5)])
        clock.time = 0.5
        expect(_texts(state)).to_equal([("NEXT", 0.5, 0.5), ("BYE", 0.5, 0.75)])
        clock.time = 1.0
        expect(_texts(state)).to_equal([("NEXT", 0.5, 0.5)])
        expect(state.leaving).to_equal({})

    def it_fades_an_actor_in_where_it_stands():  # MPF: a fade transition
        clock = Clock()
        state = MediaState(now=clock)
        state.apply(welcome(Scene(Text("A"))))
        state.scenes["card"] = Scene(Text("CARD").enters("fade", seconds=2)).to_data()
        state.apply({"type": "show", "display": "main", "scene": "card"})
        expect(state.draws("main")).to_equal([])                     # not seen at all yet
        clock.time = 1.0
        text = state.draws("main")[0]
        expect((text.x, text.y)).to_equal((0.5, 0.5))
        expect(text.opacity).to_be_close_to(0.5)
        clock.time = 2.0
        expect(state.draws("main")[0].opacity).to_equal(1.0)

    def it_fades_an_actor_out_over_the_next_scene():
        clock = Clock()
        state = MediaState(now=clock)
        state.apply(welcome(Scene(Text("BYE").exits("fade", seconds=1))))
        state.scenes["next"] = Scene().to_data()
        state.apply({"type": "show", "display": "main", "scene": "next"})
        clock.time = 0.25
        expect(state.draws("main")[0].opacity).to_be_close_to(0.75)
        clock.time = 1.0
        expect(state.draws("main")).to_equal([])

    def it_moves_a_whole_nested_scene_with_its_exit():
        clock = Clock()
        state = MediaState(now=clock)
        group = Scene(Text("IN A GROUP")).placed(width=0.5, height=0.5).exits("right", seconds=1)
        state.apply(welcome(Scene(group)))
        state.scenes["next"] = Scene().to_data()
        state.apply({"type": "show", "display": "main", "scene": "next"})
        clock.time = 0.5
        expect(_texts(state)).to_equal([("IN A GROUP", 0.75, 0.5)])

    def it_doesnt_replay_an_entrance_for_a_scene_already_showing_when_it_connects():
        state = MediaState()
        state.apply(welcome(Scene(Text("HERE").enters("left"))))
        expect(_texts(state)).to_equal([("HERE", 0.5, 0.5)])


def _enter(state, scene, side):
    enter = {"side": side, "seconds": 1}
    state.apply({"type": "show", "display": "main", "scene": scene, "enter": enter})


def describe_a_scene_that_pushes_another_out():
    @pytest.fixture
    def clock():
        return Clock()

    @pytest.fixture
    def state(clock):
        state = MediaState(now=clock)
        state.apply(welcome(Scene(Text("{tips.title}")), values={"tips": {"title": "ONE"}}))
        state.scenes["next"] = Scene(Text("NEXT"), background="ff0000").to_data()
        return state

    @pytest.mark.parametrize(
        ("side", "old", "new"),
        [
            ("right", (-0.25, 0.5), (0.75, 0.5)),
            ("left", (1.25, 0.5), (0.25, 0.5)),
            ("top", (0.5, -0.25), (0.5, 0.75)),
            ("bottom", (0.5, 1.25), (0.5, 0.25)),
        ],
    )
    def it_slides_both_the_same_way(state, clock, side, old, new):
        _enter(state, "next", side)
        clock.time = 0.5   # eased: three quarters of the way already
        expect(_texts(state)).to_equal([("ONE", *old), ("NEXT", *new)])
        clock.time = 1.0
        expect(_texts(state)).to_equal([("NEXT", 0.5, 0.5)])
        expect(state.pushes).to_equal({})

    def it_takes_the_backgrounds_along(state, clock):
        _enter(state, "next", "right")
        clock.time = 0.5
        pages = [(page.background, page.dx) for page in state.pages("main")]
        expect(pages).to_equal([("000000", -0.75), ("ff0000", 0.25)])

    def it_can_push_itself_out_with_its_old_values(state, clock):
        _enter(state, "score", "right")
        state.apply({"type": "values", "mode": "tips", "values": {"title": "TWO"}})
        clock.time = 0.5
        expect(_texts(state)).to_equal([("ONE", -0.25, 0.5), ("TWO", 0.75, 0.5)])

    def it_carries_on_from_where_it_was_when_another_comes(state, clock):
        _enter(state, "next", "right")
        clock.time = 0.5
        _enter(state, "score", "right")
        # nothing jumps: they move on from here
        places = [("ONE", -0.25, 0.5), ("NEXT", 0.75, 0.5), ("ONE", 1.5, 0.5)]
        expect(_texts(state)).to_equal(places)
        clock.time = 1.5
        expect(_texts(state)).to_equal([("ONE", 0.5, 0.5)])

    def it_makes_way_at_once_for_a_scene_that_doesnt_slide(state, clock):
        _enter(state, "next", "right")
        clock.time = 0.5
        state.apply({"type": "show", "display": "main", "scene": "score"})
        expect(_texts(state)).to_equal([("ONE", 0.5, 0.5)])

    def it_takes_actors_with_exits_along(state, clock):
        state.scenes["bye"] = Scene(Text("BYE").exits("top", seconds=1)).to_data()
        state.apply({"type": "show", "display": "main", "scene": "bye"})
        _enter(state, "next", "right")
        clock.time = 0.5
        expect(_texts(state)).to_equal([("BYE", -0.25, 0.5), ("NEXT", 0.75, 0.5)])


def _at(state, clock, seconds):
    clock.time = seconds
    return _texts(state)


def _angles(state):
    return [picture.angle for picture in state.pictures("main")]


def _showing(actor):
    """A media controller that has just shown a scene with ``actor`` in it."""
    clock = Clock()
    state = MediaState(now=clock)
    state.apply(welcome(Scene()))
    state.scenes["animated"] = Scene(actor).to_data()
    state.apply({"type": "show", "display": "main", "scene": "animated"})
    return state, clock


def describe_animations():
    def describe_moves():
        def it_moves_from_where_its_placed_to_a_point_and_stays():
            state, clock = _showing(Text("A", x=0.0).moves(x=1.0, seconds=2))
            expect(_at(state, clock, 0)).to_equal([("A", 0.0, 0.5)])
            expect(_at(state, clock, 1)).to_equal([("A", 0.5, 0.5)])
            expect(_at(state, clock, 3)).to_equal([("A", 1.0, 0.5)])

        def it_repeats_by_jumping_back_to_the_start():  # MPF: repeat: true, as in a scroll
            state, clock = _showing(Text("A", x=1.5).moves(x=-0.5, seconds=4, will_repeat=True))
            expect(_at(state, clock, 5)).to_equal([("A", 1.0, 0.5)])

        def it_goes_there_and_back():
            state, clock = _showing(Text("A", x=0.0).moves(x=1.0, seconds=2, will_return=True))
            expect(_at(state, clock, 3)).to_equal([("A", 0.5, 0.5)])   # on the way back
            expect(_at(state, clock, 9)).to_equal([("A", 0.0, 0.5)])   # back where it started

        def it_goes_there_and_back_forever():
            state, clock = _showing(
                Text("A", y=0.0).moves(y=1.0, seconds=1, will_repeat=True, will_return=True)
            )
            expect(_at(state, clock, 2.25)).to_equal([("A", 0.5, 0.25)])
            expect(_at(state, clock, 3.75)).to_equal([("A", 0.5, 0.25)])

        def it_arches_over_the_straight_line():
            state, clock = _showing(Text("A", x=0.0, y=0.2).moves(x=1.0, seconds=4, arch=0.4))
            expect(_at(state, clock, 0)).to_equal([("A", 0.0, 0.2)])
            expect(_at(state, clock, 1)).to_equal([("A", 0.25, pytest.approx(0.5))])
            expect(_at(state, clock, 2)).to_equal([("A", 0.5, pytest.approx(0.6))])   # the top
            expect(_at(state, clock, 5)).to_equal([("A", 1.0, pytest.approx(0.2))])

        def it_points_an_image_the_way_its_going():
            # 800x480: 0.6 of the height is 288, as far as it goes sideways (0.36 of the width)
            rising = Image("rocket", x=0.0, y=0.0).moves(x=0.36, y=0.6, seconds=2, will_turn=True)
            state, clock = _showing(rising)
            clock.time = 1
            expect(_angles(state)).to_equal([pytest.approx(45)])

        def it_turns_an_image_over_the_top_of_its_arch():
            flight = Image("rocket", x=0.0).moves(x=1.0, seconds=2, arch=0.5, will_turn=True)
            state, clock = _showing(flight)
            angles = []
            for seconds in (0, 1, 2):
                clock.time = seconds
                angles += _angles(state)
            steepest = pytest.approx(50.19, abs=0.01)
            expect([angles[0], angles[1], -angles[2]]).to_equal([steepest, 0, steepest])

        def it_turns_an_image_around_to_come_back():
            rocket = Image("rocket", x=0.0)
            there_and_back = rocket.moves(x=1.0, seconds=1, will_return=True, will_turn=True)
            state, clock = _showing(there_and_back)
            clock.time = 1.5
            expect([abs(angle) for angle in _angles(state)]).to_equal([180])

        def it_leaves_an_image_that_doesnt_turn_upright():
            state, _ = _showing(Image("rocket", x=0.0).moves(x=1.0, seconds=2, arch=0.5))
            expect(_angles(state)).to_equal([0])

        def it_starts_once_the_actor_has_entered():
            state, clock = _showing(
                Text("A", x=0.0).enters("left", seconds=1).moves(x=1.0, seconds=1)
            )
            expect(_at(state, clock, 1)).to_equal([("A", 0.0, 0.5)])
            expect(_at(state, clock, 1.5)).to_equal([("A", 0.5, 0.5)])

        def it_moves_a_whole_nested_scene():
            group = Scene(Text("IN")).placed(x=0.0, width=0.5, height=0.5).moves(x=1.0, seconds=1)
            state, clock = _showing(group)
            expect(_at(state, clock, 0.5)).to_equal([("IN", 0.5, 0.5)])

        def it_keeps_moving_while_it_exits():
            state, clock = _showing(
                Text("A", x=0.0).moves(x=1.0, seconds=2).exits("top", seconds=2)
            )
            clock.time = 1
            state.apply({"type": "show", "display": "main", "scene": "score"})
            # moved all the way, a quarter exited
            expect(_at(state, clock, 2)).to_equal([("A", 1.0, 0.75)])

    def describe_blinks():
        def it_is_on_then_off():
            state, clock = _showing(Text("A").blinks(every=0.5))
            expect(_at(state, clock, 0.25)).to_equal([("A", 0.5, 0.5)])
            expect(_at(state, clock, 0.75)).to_equal([])
            expect(_at(state, clock, 1.25)).to_equal([("A", 0.5, 0.5)])

        def it_stays_on_after_blinking_so_many_times():
            state, clock = _showing(Text("A").blinks(every=0.5, times=2))
            expect(_at(state, clock, 1.75)).to_equal([])
            expect(_at(state, clock, 2.25)).to_equal([("A", 0.5, 0.5)])
            expect(_at(state, clock, 2.75)).to_equal([("A", 0.5, 0.5)])

        def it_fades_out_and_in():  # MPF: pulsate, on opacity
            state, clock = _showing(Text("A").blinks(every=0.25, will_fade=True))
            clock.time = 0.125
            expect(state.draws("main")[0].opacity).to_be_close_to(0.5)
            clock.time = 0.375
            expect(state.draws("main")[0].opacity).to_be_close_to(0.5)
            expect(_at(state, clock, 0.25)).to_equal([])   # faded all the way out

        def it_blinks_everything_in_a_nested_scene():
            group = Scene(Text("B").blinks(every=1, will_fade=True), background="202060").placed(
                width=0.5,
                height=0.5,
            )
            state, clock = _showing(group.blinks(every=1, will_fade=True))
            clock.time = 0.5
            rect, text = state.draws("main")
            expect(rect.opacity).to_be_close_to(0.5)
            expect(text.opacity).to_be_close_to(0.25)        # its own fade, times its scene's
            # pyglet draws it at 0.5 * 0.5
            expect(_at(state, clock, 1.5)).to_equal([("B", 0.5, 0.5)])

    def it_animates_a_scene_already_showing_when_it_connects():
        clock = Clock()
        state = MediaState(now=clock)
        clock.time = 10
        state.apply(welcome(Scene(Text("A", x=0.0).enters("left").moves(x=1.0, seconds=2))))
        # from when it connected, no entrance
        expect(_at(state, clock, 11)).to_equal([("A", 0.5, 0.5)])

    @pytest.mark.parametrize(
        ("make", "message"),
        [
            (lambda: Text("A").moves(seconds=1), "needs an x or a y"),
            (lambda: Text("A").moves(x=1, seconds=0), "A move takes some time"),
            (lambda: Text("A").blinks(every=0), "A blink takes some time"),
            (lambda: Text("A").blinks(times=0), "1 or more"),
        ],
    )
    def it_explains_a_mistake(make, message):
        with pytest.raises(ConfigError, match=message):
            make()


def describe_scene_functions():
    def it_names_a_scene_after_its_function():
        @scene
        def jackpot():
            return Scene(Text("JACKPOT"))

        expect(jackpot.scene_name).to_equal("jackpot")
        expect(build(jackpot).actors[0].text).to_equal("JACKPOT")

    def it_needs_a_scene_function_to_return_a_scene():
        @scene
        def broken():
            return Text("not a scene")

        with pytest.raises(ConfigError, match="returned .*, not a Scene"):
            build(broken)

    def it_only_holds_actors():
        with pytest.raises(ConfigError, match="holds actors"):
            Scene("JACKPOT")

    @pytest.mark.parametrize(
        ("make", "message"),
        [
            (lambda: Text("A").enters("up"), "not 'up'"),
            (lambda: Text("A").exits("left", seconds=0), "takes some time"),
            (lambda: Text("A", anchor="middle"), "left, center or right"),
            (lambda: Scene(background="purplish"), "Not a color"),
            (lambda: Scene().placed(width=0), "width must be above 0"),
        ],
    )
    def it_explains_a_mistake(make, message):
        with pytest.raises(ConfigError, match=message):
            make()


def describe_media_controller_connection():
    def it_reads_a_welcome_longer_than_64_kib():   # a game's welcome holds all its scenes
        scenes = {f"scene_{i}": {"actors": [], "padding": "x" * 1000} for i in range(100)}
        welcome = {"type": "welcome", "displays": {"main": {}}, "scenes": scenes}

        async def engine(reader, writer):
            await reader.readline()                    # the hello
            writer.write(protocol.encode(welcome))
            writer.write(protocol.encode({"type": "bye"}))
            await writer.drain()
            writer.close()

        async def scenario():
            state = MediaState()
            server = await asyncio.start_server(engine, "127.0.0.1", 0)
            port = server.sockets[0].getsockname()[1]

            await asyncio.wait_for(connect(state, port, Wire(["main"])), timeout=5)
            server.close()
            return state

        state = asyncio.run(scenario())

        expect(len(protocol.encode(welcome))).to_be_greater_than(64 * 1024)
        expect(len(state.scenes)).to_equal(100)
        expect(state.engine_stopped).to_be(True)


def describe_media_server():
    def it_welcomes_a_media_controller_over_the_socket():
        loop = asyncio.new_event_loop()
        machine = Machine.from_folder(EXAMPLE, env="development", clock=RealClock(loop))

        async def scenario():
            # a free port, so the test doesn't collide with a running game
            machine.media.port = 0
            await machine.start()
            port = machine.media._server.sockets[0].getsockname()[1]
            limit = protocol.LINE_LIMIT
            reader, writer = await asyncio.open_connection("127.0.0.1", port, limit=limit)
            writer.write(
                protocol.encode(
                    {
                        "type": "hello",
                        "version": protocol.VERSION,
                        "displays": ["main"],
                        "audio": False,
                    }
                )
            )
            first = protocol.decode(await reader.readline())
            writer.close()
            return first

        try:
            message = loop.run_until_complete(scenario())
            expect(message["type"]).to_equal("welcome")
            expect(message["showing"]).to_equal({"main": "start_screen"})
            scenes = set(message["scenes"]) - MAINTENANCE_SCENES
            expect(scenes).to_equal({"start_screen", "score", "hurry_up", "lightning"})
            expect(message["displays"]).to_equal(
                {"main": {"width": 800, "height": 480, "is_letterboxed": False}},
            )
        finally:
            machine.stop("test")
            pending = [t for t in asyncio.all_tasks(loop) if not t.done()]
            for task in pending:
                task.cancel()
            loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            loop.run_until_complete(asyncio.sleep(0))
            loop.close()


def describe_showing_a_scene_that_slides_in():
    @pytest.fixture
    def rig():
        from vukery.testing import GameRig

        rig = GameRig(EXAMPLE)
        rig.messages = []
        rig.machine.media.attach(rig.messages.append)
        rig.messages.clear()
        yield rig
        rig.stop()

    def _shows(rig):
        return [message for message in rig.messages if message["type"] == "show"]

    def it_says_so_even_for_the_scene_thats_there(rig):
        mode = rig.mode("start_screen")
        mode.show_scene("start_screen")
        expect(_shows(rig)).to_equal([])

        mode.show_scene("start_screen", enters="left", enter_seconds=0.5)
        enter = {"side": "left", "seconds": 0.5}
        shown = {"type": "show", "display": "main", "scene": "start_screen", "enter": enter}
        expect(_shows(rig)).to_equal([shown])

    def it_goes_back_the_way_it_came(rig):
        mode = rig.mode("start_screen")
        mode.show_scene("score", enters="right", priority=1)
        rig.messages.clear()

        mode.remove_scene("score", exits="right")     # what's under it follows it out
        enter = {"side": "left", "seconds": 0.3}
        shown = {"type": "show", "display": "main", "scene": "start_screen", "enter": enter}
        expect(_shows(rig)).to_equal([shown])

    def it_slides_out_to_an_empty_display(rig):
        rig.mode("start_screen").remove_scene("start_screen", exits="top", exit_seconds=1)
        enter = {"side": "bottom", "seconds": 1}
        shown = {"type": "show", "display": "main", "scene": None, "enter": enter}
        expect(_shows(rig)).to_equal([shown])

    def it_moves_nothing_when_the_scene_that_goes_is_covered(rig):
        mode = rig.mode("start_screen")
        mode.show_scene("score", priority=1)
        rig.messages.clear()
        mode.remove_scene("start_screen", exits="right")
        expect(_shows(rig)).to_equal([])

    def it_waits_under_a_higher_scene(rig):
        rig.mode("start_screen").show_scene("score", enters="left", priority=-1)
        expect(_shows(rig)).to_equal([])

    def it_refuses_a_side_there_isnt(rig):
        with pytest.raises(ConfigError, match="not 'sideways'"):
            rig.mode("start_screen").show_scene("start_screen", enters="sideways")


def describe_scene_mistakes():
    def _display_machine(tmp_path, base_mode):
        from tests.helpers import basic_machine

        return basic_machine(tmp_path, example="display", files={"modes/base/mode.py": base_mode})

    def it_refuses_a_scene_defined_twice(tmp_path):
        from vukery.testing import GameRig

        folder = _display_machine(
            tmp_path,
            """
            from vukery import Mode
            from vukery.media.scenes import Scene, scene


            @scene
            def start_screen():   # the start_screen mode already has one
                return Scene()


            class Base(Mode):
                start_on = "ball_started"
                scenes = (start_screen,)
        """,
        )
        with pytest.raises(ConfigError, match="'start_screen' is defined twice"):
            GameRig(folder)

    def it_explains_showing_a_scene_that_doesnt_exist_or_on_a_display_that_doesnt(tmp_path):
        from vukery.testing import GameRig

        folder = _display_machine(
            tmp_path,
            """
            from vukery import Mode


            class Base(Mode):
                start_on = "ball_started"
        """,
        )
        rig = GameRig(folder)
        try:
            base = rig.mode("base")
            with pytest.raises(ConfigError, match="'missing', which isn't defined"):
                base.show_scene("missing")
            with pytest.raises(ConfigError, match="on display 'apron', which isn't in displays"):
                base.show_scene("start_screen", display="apron")
            with pytest.raises(ConfigError, match="Not a scene"):
                base.show_scene(42)
        finally:
            rig.stop()

    def it_refuses_a_media_controller_speaking_another_protocol_version():
        loop = asyncio.new_event_loop()
        machine = Machine.from_folder(EXAMPLE, env="development", clock=RealClock(loop))

        async def scenario():
            machine.media.port = 0
            await machine.start()
            port = machine.media._server.sockets[0].getsockname()[1]
            limit = protocol.LINE_LIMIT
            reader, writer = await asyncio.open_connection("127.0.0.1", port, limit=limit)
            writer.write(
                protocol.encode(
                    {"type": "hello", "version": 99, "displays": ["main"], "audio": False}
                )
            )
            answer = await reader.readline()
            writer.close()
            return answer

        try:
            expect(loop.run_until_complete(scenario())).to_equal(b"")  # the engine hung up
        finally:
            machine.stop()
            loop.run_until_complete(asyncio.sleep(0.05))
            loop.close()
