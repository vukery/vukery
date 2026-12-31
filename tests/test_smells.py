"""``vuk what smells``: each smell in a small game that has it, and the same game without it."""

import pytest

from tests.helpers import basic_machine
from vukery.cli import main
from vukery.sizes import CLASS_LINES, FUNCTION_STEPS
from vukery.smells import report, smells
from vukery.testing import expect

MODE = """
from vukery import Mode, on


class Hunt(Mode):
    start_on = "ball_started"
{body}
"""


@pytest.fixture
def sniff(tmp_path):
    """What smells in examples/basic with these files in it, as "where: says" lines."""
    def check(files=None, edit=None):
        folder = basic_machine(tmp_path, edit=edit, files=files)
        return [f"{smell.where}: {smell.says}" for smell in smells(folder)]

    return check


def _hunt(body):
    """The hunt mode with this code in its class."""
    lines = "\n".join(f"    {line}" if line else "" for line in body.strip("\n").splitlines())
    return {"modes/hunt/mode.py": MODE.replace("{body}", lines)}


def _class(code):
    return next(line for line in code.splitlines() if line.startswith("class "))


def _about(found, word):
    return [line for line in found if word in line]


def describe_a_clean_game():
    def it_has_nothing_to_say(sniff):
        expect(sniff()).to_equal([])
        expect(report([])).to_equal("Nothing smells.")


def describe_names():
    def it_finds_one_a_letter_off(sniff):
        def edit(config):
            for name in ("l_veda_1", "l_veda_2", "l_vdea_3"):
                config["lights"][name] = {"number": name}
            config["light_groups"] = {"all": ["l_veda_1", "l_veda_2", "l_vdea_3"]}

        found = _about(sniff(edit=edit), "meant to be")
        expect(len(found)).to_equal(1)
        expect(found[0]).to_contain("l_vdea_3: is 'vdea' meant to be 'veda'?")

    def it_finds_events_nobody_posts(sniff):
        found = sniff(_hunt("""
@on.event("ball_startd", "hunt_over", "mode_base_started", "s_target_active")
def note(self):
    self.post("hunt_over")
"""))
        expect(found).to_equal([
            "modes/hunt/mode.py:7: 'ball_startd': nothing in the game or in vukery posts it",
        ])


    def it_takes_the_events_of_a_part_given_a_name(sniff):
        files = _hunt("""
shot = SkillShot("s_target", name="sharp")      # posts sharp_hit and sharp_missed

@on.event("sharp_missed")
def note(self):
    pass
""")
        mode = files["modes/hunt/mode.py"]
        files["modes/hunt/mode.py"] = mode.replace("Mode, on", "Mode, SkillShot, on")
        expect(_about(sniff(files), "sharp_missed")).to_equal([])


def _parts_in_hunt(body, *imported):
    files = _hunt(body)
    mode = files["modes/hunt/mode.py"]
    files["modes/hunt/mode.py"] = mode.replace("Mode, on", ", ".join((*imported, "Mode, on")))
    return files


def describe_events_two_things_post():
    def it_finds_two_parts_with_one_name(sniff):
        files = _parts_in_hunt("""
lanes = Bank("s_target", "l_target")
targets = Counter(steps=3, name="lanes")
""", "Bank", "Counter")
        found = _about(sniff(files), "posts it too")
        expect(found).to_equal([
            (
                "modes/hunt/mode.py:7: 'lanes_complete': the counter lanes (modes/hunt/mode.py:8)"
                " posts it too, so what waits for it can't tell which. Give one another name"
            ),
        ])

    def it_finds_a_part_that_posts_one_of_vukerys_own(sniff):
        fate = 'fate = Mystery(Prize("x", event="x"), name="extra_ball")'
        files = _parts_in_hunt(fate, "Mystery", "Prize")
        found = _about(sniff(files), "vukery posts it itself")
        expect(len(found)).to_equal(1)
        expect(found[0]).to_contain("'extra_ball_awarded'")

    def it_takes_a_ball_saves_name_from_its_mode(sniff):
        files = _parts_in_hunt("save = BallSave()", "BallSave")
        war = _parts_in_hunt('save = BallSave(name="hunt")', "BallSave")["modes/hunt/mode.py"]
        files["modes/war/mode.py"] = war.replace("class Hunt", "class War")
        found = _about(sniff(files), "posts it too")
        expect(len(found)).to_equal(1)
        expect(found[0]).to_contain("'ball_save_hunt_enabled'")

    def it_leaves_names_that_differ_alone(sniff):
        files = _parts_in_hunt("""
lanes = Bank("s_target", "l_target")
targets = Counter(steps=3)
""", "Bank", "Counter")
        expect(_about(sniff(files), "posts it")).to_equal([])

def describe_what_nothing_uses():
    def it_finds_devices(sniff):
        def edit(config):
            config["switches"]["s_old"] = {"number": 90}
            config["coils"]["c_old"] = {"number": 91}
            config["lights"]["l_old"] = {"number": 92}

        found = _about(sniff(edit=edit), "_old")
        expect(len(found)).to_equal(3)
        expect(found[0]).to_contain("s_old: no mode, device or group uses this switch")

    def it_takes_a_name_the_code_builds(sniff):
        def edit(config):
            config["lights"]["l_old_1"] = {"number": 92}

        files = _hunt("""
def mode_start(self):
    self.light(f"l_old_{self.player.ball}", "red")
""")
        expect(sniff(files, edit)).to_equal([])

    def it_finds_player_variables_that_are_only_set(sniff):
        found = sniff(_hunt("""
player_vars = {"hunted": 0, "hunts": 0}

def mode_start(self):
    self.player.hunted = 1
    if self.player.hunts:
        self.stop()
"""))
        expect(found).to_equal(["modes/hunt/mode.py:7: player variable hunted: nothing reads it"])

    def it_finds_scenes(sniff):
        files = _hunt("scenes = (won, lost)\n\ndef mode_start(self):\n    self.show_scene(won)")
        files["modes/hunt/scenes.py"] = """
        from vukery.media.scenes import Scene, Text, scene


        @scene
        def won():
            return Scene(Text("WON"))


        @scene
        def lost():
            return Scene(Text("LOST"))
        """
        expect(sniff(files)).to_equal(["modes/hunt/scenes.py:11: lost: this scene is never shown"])

    def it_counts_every_scene_when_the_code_picks_one_by_name(sniff):
        body = "scenes = (won, lost)\n\ndef mode_start(self):\n    self.show_scene(self.scenes[0])"
        files = _hunt(body)
        files["modes/hunt/scenes.py"] = """
        from vukery.media.scenes import Scene, Text, scene


        @scene
        def won():
            return Scene(Text("WON"))


        @scene
        def lost():
            return Scene(Text("LOST"))
        """
        expect(sniff(files)).to_equal([])

    def it_finds_sounds(sniff):
        found = sniff({"assets/sounds/old_horn.wav": ""})
        expect(len(_about(found, "old_horn"))).to_equal(1)


def describe_what_drifts():
    def it_finds_display_text_in_player_variables(sniff):
        found = sniff(_hunt("""
player_vars = {"goal": "SHOOT THE RAMP"}

def mode_start(self):
    self.log(self.player.goal)
"""))
        expect(len(found)).to_equal(1)
        expect(found[0]).to_contain("self.publish(goal=…)")

    def it_finds_a_color_typed_all_over(sniff):
        light = 'def mode_start(self):\n    self.light("l_frenzy", "{color}")'

        def files(color):
            code = _hunt(light.replace("{color}", color))["modes/hunt/mode.py"]
            return {f"modes/{name}/mode.py": code.replace("Hunt", name) for name in "abc"}

        expect(_about(sniff(files("ff0000")), "typed")[0]).to_contain('3 files: write "red"')

    def it_finds_the_same_steps_twice(sniff):
        steps = """
def mode_start(self):
    self.post("{name}_one")
    self.post("{name}_two")
    self.post("{name}_three")
"""
        one = _hunt(steps.replace("{name}", "dam"))["modes/hunt/mode.py"]
        two = _hunt(steps.replace("{name}", "war"))["modes/hunt/mode.py"]
        found = sniff({"modes/dam/mode.py": one, "modes/war/mode.py": two})
        expect(len(found)).to_equal(1)
        expect(found[0]).to_contain("mode_start does the same as modes/war/mode.py:7")

    def it_finds_a_mode_that_imports_from_another(sniff):
        code = _hunt("def mode_start(self):\n    self.log(LIMIT)")["modes/hunt/mode.py"]
        files = {"modes/hunt/mode.py": "from ..base.mode import LIMIT\n" + code}
        expect(len(_about(sniff(files), "imports from the base mode"))).to_equal(1)

    def it_finds_a_mode_that_names_many_others(sniff):
        names = ("base", "frenzy", "lanes", "pops", "ramps")
        asks = "\n".join(f"    self.is_running({name!r})" for name in names[:2])
        looks = "\n".join(f"    self.machine.modes[{name!r}]" for name in names[2:])
        files = _hunt(f"def mode_start(self):\n{asks}\n{looks}")
        for name in names[2:]:
            mode = MODE.replace("Hunt", name.capitalize()).replace("{body}", "")
            files[f"modes/{name}/mode.py"] = mode

        found = _about(sniff(files), "other modes (base, frenzy, lanes, pops, ramps)")
        expect(len(found)).to_equal(1)

    def it_finds_chance_specs_cant_fix(sniff):
        files = _hunt("def mode_start(self):\n    self.log(random.random())")
        files["modes/hunt/mode.py"] = "import random\n" + files["modes/hunt/mode.py"]
        expect(len(_about(sniff(files), "game.random"))).to_equal(1)

    def it_finds_one_imported_from_random_too(sniff):
        files = _hunt("def mode_start(self):\n    self.log(random())")
        files["modes/hunt/mode.py"] = "from random import random\n" + files["modes/hunt/mode.py"]
        expect(len(_about(sniff(files), "game.random"))).to_equal(1)

    def it_finds_a_class_that_says_mode(sniff):
        files = _hunt("pass")
        files["modes/hunt/mode.py"] += "\n\nclass HuntMode(Mode):\n    pass\n"
        expect(_about(sniff(files), "HuntMode")).to_equal([(
            "modes/hunt/mode.py:10: HuntMode: name it for what it is, without Mode (an overridden"
            " built-in for the game: CombatTilt)"
        )])



def _steps(count):
    return "\n".join(f'    self.post("step_{n}")' for n in range(count))


def describe_sandi_metzs_rules():
    def it_finds_a_class_past_100_lines(sniff):
        methods = "\n\n".join(
            f"def step_{n}(self):\n    self.post('step_{n}')" for n in range(CLASS_LINES // 2)
        )
        found = _about(sniff(_hunt(methods)), "lines of code")
        expect(len(found)).to_equal(1)
        expect(found[0]).to_contain("Hunt: 1")

    def it_points_at_the_class_so_it_can_be_left_alone(sniff):
        methods = "\n\n".join(
            f"def step_{n}(self):\n    self.post('step_{n}')" for n in range(CLASS_LINES // 2)
        )
        files = _hunt(methods)
        code = files["modes/hunt/mode.py"]
        expect(_about(sniff(files), "lines of code")[0]).to_contain(
            f"modes/hunt/mode.py:{code.splitlines().index(_class(code)) + 1}"
        )

    def it_leaves_a_big_class_alone_that_says_so(sniff):
        methods = "\n\n".join(
            f"def step_{n}(self):\n    self.post('step_{n}')" for n in range(CLASS_LINES // 2)
        )
        files = _hunt(methods)
        code = files["modes/hunt/mode.py"]
        files["modes/hunt/mode.py"] = code.replace(_class(code), f"{_class(code)}   # smells fine")
        expect(_about(sniff(files), "lines of code")).to_equal([])

    def it_finds_a_function_past_10_steps(sniff):
        found = sniff(_hunt(f"def mode_start(self):\n{_steps(FUNCTION_STEPS + 1)}"))
        says = "mode_start: 11 steps (10 at most): name some of them, as functions of their own"
        expect(_about(found, "steps")).to_equal([f"modes/hunt/mode.py:7: {says}"])

    def it_leaves_10_alone(sniff):
        found = sniff(_hunt(f"def mode_start(self):\n{_steps(FUNCTION_STEPS)}"))
        expect(_about(found, "steps")).to_equal([])

    def it_finds_more_than_4_parameters(sniff):
        found = sniff(_hunt("def mode_start(self, a, b, c, d, e, **kwargs):\n    self.post(a)"))
        says = "mode_start takes 5 (4 at most): some may belong together, as an object"
        expect(_about(found, "takes")).to_equal([f"modes/hunt/mode.py:7: {says}"])


def describe_modes_vuk_me_cant_cue():
    ELEVATED = """
from vukery import Mode


class Hurry(Mode):
    start_on = "frenzy_lit"
{cue}
"""

    def _hurry(cue=""):
        return {"modes/hurry/mode.py": ELEVATED.replace("{cue}", cue)}

    def it_finds_an_elevated_mode_with_no_cue(sniff):
        found = _about(sniff(_hurry()), "def cue")
        says = "hurry starts on frenzy_lit: a cue (def cue) says how a player gets there"
        expect(found).to_equal([f"modes/hurry/mode.py:5: {says}"])

    def it_leaves_one_with_a_cue(sniff):
        cue = "\n    def cue(self, cue):\n        cue.switch(\"s_target\", times=3)\n"
        expect(_about(sniff(_hurry(cue)), "def cue")).to_equal([])

    def it_leaves_a_mode_that_comes_with_the_ball(sniff):
        expect(_about(sniff(_hunt("pass")), "def cue")).to_equal([])

    def it_leaves_one_built_on_a_cued_class_however_far_down(sniff):
        shared = """
from vukery import Mode


class Quest(Mode):
    def cue(self, cue):
        cue.post("quest_picked")


class Hurried(Quest):
    pass
"""
        files = {
            "modes/shared/quest.py": shared,
            "modes/hurry/mode.py": ELEVATED.replace("(Mode)", "(Hurried)").replace("{cue}", ""),
        }
        expect(_about(sniff(files), "def cue")).to_equal([])


def describe_on_purpose():
    def it_leaves_out_a_line_that_says_so(sniff):
        files = _hunt("""
player_vars = {"hunted": 0}   # smells fine: the next version shows it

def mode_start(self):
    self.player.hunted = 1
""")
        expect(sniff(files)).to_equal([])


def describe_vuk_what_smells():
    def it_prints_them(tmp_path, capsys):
        folder = basic_machine(tmp_path, files=_hunt('player_vars = {"hunted": 0}'))
        expect(main(["-C", str(folder), "what", "smells"])).to_equal(0)
        printed = capsys.readouterr().out
        expect(printed).to_contain("Nothing uses:")
        expect(printed).to_contain("1 thing to look at.")

    def it_says_when_there_isnt_a_game(tmp_path, capsys):
        expect(main(["-C", str(tmp_path), "what", "smells"])).to_equal(1)
        expect(capsys.readouterr().err).to_contain("no config/ folder")

    def it_fails_strictly_on_what_is_past_sandi_metzs_rules(tmp_path, capsys):
        steps = "\n".join(f"    self.player.hunted = {i}" for i in range(FUNCTION_STEPS + 1))
        folder = basic_machine(tmp_path, files=_hunt(
            'player_vars = {"hunted": 0}\n\n@on.switch("s_left")\ndef hunt(self):\n' + steps
        ))
        expect(main(["-C", str(folder), "what", "smells", "--strict"])).to_equal(1)
        expect(capsys.readouterr().err).to_contain("1 thing is past Sandi Metz's rules")

    def it_passes_strictly_on_any_other_smell(tmp_path):
        folder = basic_machine(tmp_path, files=_hunt('player_vars = {"hunted": 0}'))
        expect(main(["-C", str(folder), "what", "smells", "--strict"])).to_equal(0)

    def it_passes_strictly_on_what_says_why(tmp_path):
        steps = "\n".join(f"    self.player.hunted = {i}" for i in range(FUNCTION_STEPS + 1))
        folder = basic_machine(tmp_path, files=_hunt(
            'player_vars = {"hunted": 0}\n\n@on.switch("s_left")\n'
            'def hunt(self):  # smells fine: a test\n' + steps
        ))
        expect(main(["-C", str(folder), "what", "smells", "--strict"])).to_equal(0)

    def it_reads_it_where_ruff_format_moves_it(tmp_path):          # to the header's last line
        steps = "\n".join(f"    self.player.hunted = {i}" for i in range(FUNCTION_STEPS + 1))
        folder = basic_machine(tmp_path, files=_hunt(
            'player_vars = {"hunted": 0}\n\n@on.switch("s_left")\n'
            'def hunt(\n    self,\n):  # smells fine: a test\n' + steps
        ))
        expect(main(["-C", str(folder), "what", "smells", "--strict"])).to_equal(0)

    def it_still_counts_what_is_after_the_header(tmp_path):
        steps = "\n".join(f"    self.player.hunted = {i}" for i in range(FUNCTION_STEPS + 1))
        folder = basic_machine(tmp_path, files=_hunt(
            'player_vars = {"hunted": 0}\n\n@on.switch("s_left")\n'
            'def hunt(self):\n    self.player.hunted = 0  # smells fine: not the header\n' + steps
        ))
        expect(main(["-C", str(folder), "what", "smells", "--strict"])).not_to_equal(0)


def describe_mpfs_yaml_for_what_is_python():
    def it_names_a_yaml_show_in_a_mode(sniff):
        files = {
            **_hunt("pass"),
            "modes/hunt/flash.yaml": "- time: 0\n  lights:\n    l_shoot_again: red\n",
        }

        found = _about(sniff(files=files), "YAML show")

        expect(found).to_equal(
            ["modes/hunt/flash.yaml:1: a YAML show: write it as a @show in this mode's shows.py"]
        )

    def it_names_ball_saves_and_multiballs_kept_in_the_config(sniff):
        def edit(config):
            config["ball_saves"] = {"save": {"active_time": "5s"}}
            config["multiballs"] = {"mb": {"ball_count": 2}}

        found = _about(sniff(edit=edit), "declare each")

        expect([line.split(": ", 1)[1] for line in found]).to_equal(
            [
                "ball_saves: declare each on the mode it belongs to, BallSave(...)",
                "multiballs: declare each on the mode it belongs to, Multiball(...)",
            ]
        )


def describe_a_part_vukery_has():
    def it_names_a_class_called_for_one_of_vukerys_parts(sniff):
        files = {"modes/shared/parts.py": "class Shot:\n    pass\n\n\nclass Timer:\n    pass\n"}

        found = _about(sniff(files=files), "parts.py")

        expect(found).to_equal(
            [
                (
                    "modes/shared/parts.py:1: vukery has a Shot: use it (and its options) rather "
                    "than your own"
                ),
                (
                    "modes/shared/parts.py:5: MPF's Timer is a few lines of a mode: see Rules from "
                    "parts"
                ),
            ]
        )
