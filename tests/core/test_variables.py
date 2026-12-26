"""Machine variables, operator settings and the auditor: what a machine remembers, in data/."""

import os

import pytest
import yaml

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.core.variables import write_yaml
from vukery.testing import GameRig, expect

FREE_PLAY = {
    "label": "Free play",
    "sort": 100,
    "values": {0: "No", 1: "Yes"},
    "key_type": "int",
    "default": 1,
}


def _config(config):
    config["machine_vars"] = {
        "games_since_service": {"initial_value": 0},
        "nickname": {"value_type": "str", "is_persistent": False},
    }
    config["settings"] = {
        "free_play": FREE_PLAY,
        "balls": {
            "label": "Balls",
            "sort": 10,
            "values": {"3": "3 balls", "5": "5 balls"},
            "default": "3",
            "machine_var": "balls_per_game",
        },
    }
    config["auditor"] = {
        "events": ["ball_started"],
        "player": ["score"],
        "num_player_top_records": 2,
    }
    # a coin door switch would be one
    config["switches"]["s_start"]["tags"] = "start, no_audit_free"


@pytest.fixture
def folder(tmp_path):
    return basic_machine(tmp_path, edit=_config)


@pytest.fixture
def game(folder, tmp_path):
    rig = GameRig(folder, data_dir=tmp_path / "data")
    yield rig
    rig.stop()


def _again(folder, game):
    """The machine restarts, keeping its data folder."""
    data = game.machine.data_dir
    game.stop()
    return GameRig(folder, data_dir=data)


def _play(game, thousands):
    game.start_game()
    game.switch("s_target", times=thousands)
    for _ in range(3):
        game.drain()


def describe_machine_variables():
    def it_reads_the_values_mpf_saved(folder, tmp_path):
        # COMBAT's data/machine_vars.yaml, as MPF left it
        data = tmp_path / "data"
        data.mkdir()
        (data / "machine_vars.yaml").write_text(
            "master_volume:\n"
            "  expire: null\n"
            "  expire_secs: null\n"
            "  value: 0.9\n"
            "free_play: 1\n"
        )
        game = GameRig(folder, data_dir=data)
        try:
            expect(game.machine.variables.get("master_volume")).to_equal(0.9)
            expect(game.machine.variables.get("free_play")).to_equal(1)
            expect(game.machine.settings.get("volume")).to_equal(0.9)
        finally:
            game.stop()

    def it_starts_them_at_their_initial_values(game):
        expect(game.machine.variables.get("games_since_service")).to_equal(0)
        expect(game.machine.variables.get("nickname")).to_equal("")
        expect(game.machine.variables.get("nope", "none")).to_equal("none")

    def it_posts_mpfs_event_when_one_changes(game):
        game.machine.variables.set("games_since_service", 3)
        expect(game.posted).to_contain(
            ("machine_var_games_since_service", {"value": 3, "prev_value": 0, "change": 3})
        )

    def it_keeps_the_persisted_ones_across_a_restart(folder, game):
        game.machine.variables.set("games_since_service", 7)
        game.machine.variables.set("nickname", "BOB")              # persist: false
        # not configured, kept on purpose
        game.machine.variables.set("last_winner", "AAA", is_persistent=True)
        game.machine.variables.set("scratch", 1)                     # not configured: not kept
        again = _again(folder, game)
        try:
            expect(again.machine.variables.vars).to_equal(
                {"games_since_service": 7, "nickname": "", "last_winner": "AAA"}
            )
        finally:
            again.stop()

    def it_writes_soon_after_a_change(game):
        game.machine.variables.set("games_since_service", 1)
        file = game.machine.data_dir / "machine_vars.yaml"
        expect(file.is_file()).to_be_false()
        game.advance(1)
        expect(yaml.safe_load(file.read_text())).to_equal({"games_since_service": 1})


def describe_settings():
    def it_reads_the_default_until_an_operator_changes_it(game):
        expect(game.machine.settings.get("free_play")).to_equal(1)
        expect(game.machine.settings.label("free_play")).to_equal("Yes")

    def it_keeps_a_change_in_its_machine_variable(folder, game):
        game.machine.settings.set("balls", "5")
        expect(game.machine.variables.get("balls_per_game")).to_equal("5")
        again = _again(folder, game)
        try:
            expect(again.machine.settings.label("balls")).to_equal("5 balls")
        finally:
            again.stop()

    def it_refuses_a_value_it_doesnt_have(game):
        with pytest.raises(ConfigError, match="7 isn't one of its values"):
            game.machine.settings.set("free_play", 7)
        with pytest.raises(ConfigError, match="No setting named 'tilt_warnings'"):
            game.machine.settings.get("tilt_warnings")

    def it_falls_back_to_the_default_for_a_value_that_isnt_one(game):
        game.machine.variables.set("free_play", 9)   # an old value, say
        expect(game.machine.settings.get("free_play")).to_equal(1)
        game.machine.variables.set("free_play", {"on": True})   # not even a value
        expect(game.machine.settings.get("free_play")).to_equal(1)

    def it_lists_them_in_their_sort_order(game):
        expect([s.name for s in game.machine.settings.entries()]).to_equal(
            ["balls", "volume", "balls_per_game", "free_play"],
        )

    @pytest.mark.parametrize(
        ("setting", "message"),
        [
            ({**FREE_PLAY, "colour": 1}, "unknown setting"),
            ({"label": "x", "values": {0: "No"}, "default": 0}, "needs sort"),
            ({**FREE_PLAY, "default": 2}, "default 2 isn't one of its values"),
            ({**FREE_PLAY, "key_type": "bool"}, "key_type is int, float or str"),
            ({**FREE_PLAY, "values": {"yes": "Yes"}, "default": "yes"}, "'yes' isn't a int"),
        ],
    )
    def it_explains_a_mistake(tmp_path, setting, message):
        def edit(config):
            config["settings"] = {"free_play": setting}

        with pytest.raises(ConfigError, match=message):
            GameRig(basic_machine(tmp_path, edit=edit))


def describe_the_auditor():
    def _audits(game):
        game.machine.auditor.save()
        return yaml.safe_load((game.machine.data_dir / "audits.yaml").read_text())

    def it_counts_switches_events_and_players_during_games(game):
        game.switch("s_target")                 # between games: not counted
        _play(game, 3)
        audits = _audits(game)
        expect(audits["switches"]["s_target"]).to_equal(3)
        expect(audits["events"]["ball_started"]).to_equal(3)
        expect(audits["player"]["score"]).to_equal({"top": [3000], "average": 3000, "total": 1})

    def it_keeps_the_best_and_the_average_across_games_and_restarts(folder, game):
        _play(game, 3)
        again = _again(folder, game)
        try:
            _play(again, 1)
            _play(again, 2)
            expect(_audits(again)["player"]["score"]).to_equal(
                {"top": [3000, 2000], "average": 2000, "total": 3}
            )
        finally:
            again.stop()

    def it_finds_switches_that_havent_closed_in_a_while(game):
        for _ in range(3):
            _play(game, 1)
        missing = dict(game.machine.auditor.missing_switches(min_games=3))
        expect(missing).not_to_contain("s_target")   # it was hit every game
        expect(missing["s_left_sling"]).to_equal(3)

    def it_skips_free_play_only_switches_on_free_play(game):
        _play(game, 1)
        expect(_audits(game)["switches"]).not_to_contain("s_start")

    def it_counts_what_a_mode_audits(game):
        game.start_game()
        game.machine.auditor.audit("events", "jackpot")
        expect(game.machine.auditor.get("events", "jackpot")).to_equal(1)

    def it_starts_over_on_a_reset_event(game):
        _play(game, 2)
        game.post("auditor_reset")
        expect(_audits(game)["player"]["score"]["total"]).to_equal(0)

    def it_audits_with_mpfs_defaults_without_an_auditor_section(tmp_path):
        game = GameRig(basic_machine(tmp_path))
        try:
            game.start_game()
            game.advance(60)
            for _ in range(3):
                game.drain()
            game.machine.stop()
            saved = yaml.safe_load((game.machine.data_dir / "audits.yaml").read_text())
            expect(saved["totals"]["games"]).to_equal(1)
            expect(saved["totals"]["balls"]).to_equal(3)
            expect(saved["totals"]["seconds"]).to_be_greater_than(60)
            expect(saved["events"]).to_equal({"game_started": 1, "game_ended": 1})
            expect(saved["player"]["score"]["total"]).to_equal(1)
            expect(saved["switches"]).to_contain("s_left_flipper")
        finally:
            game.stop()

    def it_keeps_only_the_totals_when_turned_off(tmp_path):
        def edit(config):
            config["auditor"] = {"is_enabled": False}

        game = GameRig(basic_machine(tmp_path, edit=edit))
        try:
            game.start_game()
            for _ in range(3):
                game.drain()
            game.machine.stop()
            saved = yaml.safe_load((game.machine.data_dir / "audits.yaml").read_text())
            expect(list(saved)).to_equal(["totals"])
        finally:
            game.stop()

    def it_reads_the_audits_mpf_saved(folder, tmp_path):
        data = tmp_path / "data"
        data.mkdir()
        (data / "audits.yaml").write_text(
            "events:\n  game_started: 1210\n"
            "missing_switches:\n  s_left_sling: 223\n"
            "shots:\n  gun_shot: 2974\n"
        )
        game = GameRig(folder, data_dir=data)
        try:
            expect(game.machine.auditor.get("events", "game_started")).to_equal(1210)
            expect(game.machine.auditor.missing_switches()).to_equal([("s_left_sling", 223)])
            expect(game.machine.auditor.get("shots", "gun_shot")).to_equal(2974)   # kept
            expect(game.machine.auditor.get("totals", "games")).to_equal(0)   # no game_ended
        finally:
            game.stop()

    def it_starts_the_games_from_mpfs_count(folder, tmp_path):
        data = tmp_path / "data"
        data.mkdir()
        (data / "audits.yaml").write_text("events:\n  game_started: 1210\n  game_ended: 1080\n")
        game = GameRig(folder, data_dir=data)
        try:
            game.start_game()
            game.advance(100)
            for _ in range(3):
                game.drain()
            totals = game.machine.auditor.audits["totals"]
            expect(totals["games"]).to_equal(1081)
            expect(totals["untimed"]).to_equal(1080)       # the average leaves them out
            expect(totals["balls"]).to_equal(3)
        finally:
            game.stop()

    @pytest.mark.parametrize(
        ("auditor", "message"),
        [
            ({"audit": "shots"}, "vukery has no shots yet"),
            ({"audit_shots": True}, "audit_shots isn't supported yet"),
            ({"colour": 1}, "unknown setting"),
        ],
    )
    def it_explains_a_mistake(tmp_path, auditor, message):
        def edit(config):
            config["auditor"] = auditor

        with pytest.raises(ConfigError, match=message):
            GameRig(basic_machine(tmp_path, edit=edit))


def describe_vuk_what_audits():
    def it_prints_the_counts_and_the_switches_that_seem_broken(folder, game, capsys):
        from vukery.cli import main

        for _ in range(10):
            _play(game, 1)
        game.machine.auditor.save()
        (folder / "data").mkdir()
        (folder / "data" / "audits.yaml").write_text(
            (game.machine.data_dir / "audits.yaml").read_text()
        )
        expect(main(["-C", str(folder), "what", "audits"])).to_equal(0)
        out = capsys.readouterr().out
        expect(out).to_contain("      30  ball_started")   # 10 games of 3 balls
        expect(out).to_contain("score: best 1,000, 1,000, average 1,000, over 10 players")
        expect(out).to_contain("haven't gone active in 10 games or more")
        expect(out).to_contain("      10  s_left_sling")

    def it_says_when_there_are_none(tmp_path, capsys):
        from vukery.cli import main

        expect(main(["-C", str(tmp_path), "what", "audits"])).to_equal(0)
        expect(capsys.readouterr().out).to_contain("No audits yet")


def describe_writing_a_data_file():
    def it_puts_it_on_the_disk_before_it_replaces_the_old_one(tmp_path, monkeypatch):
        synced = []
        real_fsync = os.fsync

        def fsync(descriptor):
            synced.append(descriptor)
            real_fsync(descriptor)

        monkeypatch.setattr(os, "fsync", fsync)
        path = tmp_path / "data" / "audits.yaml"
        write_yaml(path, "audits", {"games": 3})
        expect(yaml.safe_load(path.read_text())).to_equal({"games": 3})
        expect([p.name for p in path.parent.iterdir()]).to_equal(["audits.yaml"])
        # the file, then its folder
        expect(len(synced)).to_equal(2)

    def it_leaves_the_old_file_when_writing_the_new_one_fails(tmp_path):
        path = tmp_path / "audits.yaml"
        write_yaml(path, "audits", {"games": 3})
        with pytest.raises(yaml.representer.RepresenterError):
            write_yaml(path, "audits", {"games": object()})
        expect(yaml.safe_load(path.read_text())).to_equal({"games": 3})
