"""vuk in: a game onto a machine vukery-os is installing, paired by the code on its screen. The
installer's side is played here by shell commands in a folder (its install login's home)."""

import base64
import hashlib
import io
import subprocess
from pathlib import Path

import pytest

from vukery import cli, pairing
from vukery.pairing import Code, PairingError, Stick
from vukery.testing import expect

KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIEeEXu1Gf0ry6y2sLZKY7bZ6sLz0Hq7pXHbcW0Fqk3vb"


def _fingerprint_of(key):
    return hashlib.sha256(base64.b64decode(key.split()[1])).hexdigest()[:4]


class StickHere(Stick):
    """The installer, as shell commands run in ``home`` (its login's home): what it wants is in
    the wants file, as on the stick."""

    def __init__(self, home, wants):
        super().__init__("vukery-installer.local", Code("4821-7730", "a3f9"), home)
        self.home = home
        (home / "wants").write_text(wants)

    def trust(self):
        pass

    def run(self, command, stdin=None):
        return subprocess.run(
            ["sh", "-c", command],
            cwd=self.home,
            input=stdin,
            capture_output=True,
            check=True,
        ).stdout

    def send(self, command):
        return subprocess.Popen(["sh", "-c", command], cwd=self.home, stdin=subprocess.PIPE)


def _game(folder):
    (folder / "config").mkdir(parents=True)
    (folder / "config" / "game.yaml").write_text("game:\n  balls_per_game: 3\n")
    (folder / "modes").mkdir()
    (folder / "modes" / "base.py").write_text("# the base mode\n")
    return folder


def _computer(tmp_path):
    home = tmp_path / "me"
    (home / ".ssh").mkdir(parents=True)
    (home / ".ssh" / "id_ed25519.pub").write_text(f"{KEY} me@laptop\n")
    return home


def describe_the_code():
    def it_takes_the_password_and_the_fingerprint():
        expect(pairing.parse_code("4821-7730-a3f9")).to_equal(Code("4821-7730", "a3f9"))

    def it_takes_it_without_dashes_and_in_capitals():
        expect(pairing.parse_code(" 48217730A3F9 ")).to_equal(Code("4821-7730", "a3f9"))

    def it_refuses_what_isnt_one():
        with pytest.raises(PairingError, match="isn't a pairing code"):
            pairing.parse_code("4821-7730")

    def it_names_a_host_key_by_the_start_of_its_sha256():
        expect(pairing.fingerprint(KEY)).to_equal(_fingerprint_of(KEY))
        expect(len(pairing.fingerprint(KEY))).to_equal(4)


def describe_trusting_the_stick():
    def _scanned(monkeypatch, output):
        def run(command, **_options):
            return subprocess.CompletedProcess(command, 0, stdout=output, stderr="")

        monkeypatch.setattr(pairing.subprocess, "run", run)

    def it_trusts_the_key_the_code_names(tmp_path, monkeypatch):
        _scanned(monkeypatch, f"vukery-installer.local {KEY}\n")
        stick = Stick("vukery-installer.local", Code("4821-7730", _fingerprint_of(KEY)), tmp_path)
        stick.trust()
        expect((tmp_path / "known_hosts").read_text()).to_equal(f"vukery-installer {KEY}\n")

    def it_skips_the_comment_newer_ssh_keyscans_print_first(tmp_path, monkeypatch):
        banner = "# vukery-installer.local:22 SSH-2.0-OpenSSH_10.0p2 Debian-7\n"
        _scanned(monkeypatch, f"{banner}vukery-installer.local {KEY}\n")
        stick = Stick("vukery-installer.local", Code("4821-7730", _fingerprint_of(KEY)), tmp_path)

        stick.trust()

        expect((tmp_path / "known_hosts").read_text()).to_equal(f"vukery-installer {KEY}\n")

    def it_refuses_a_machine_with_another_key(tmp_path, monkeypatch):
        _scanned(monkeypatch, f"vukery-installer.local {KEY}\n")
        stick = Stick("vukery-installer.local", Code("4821-7730", "0000"), tmp_path)
        with pytest.raises(PairingError, match="isn't the one on the screen"):
            stick.trust()
        expect((tmp_path / "known_hosts").exists()).to_be_false()

    def it_says_how_to_reach_it_when_nothing_answers(tmp_path, monkeypatch):
        _scanned(monkeypatch, "")
        stick = Stick("vukery-installer.local", Code("4821-7730", "a3f9"), tmp_path)
        with pytest.raises(PairingError, match="vuk in CODE ADDRESS"):
            stick.trust()


def describe_what_of_the_game_is_sent():
    def it_sends_what_git_has_and_doesnt_ignore(tmp_path):
        game = _game(tmp_path / "game")
        (game / ".gitignore").write_text("log/\n")
        (game / "log").mkdir()
        (game / "log" / "production.log").write_text("noise\n")
        subprocess.run(["git", "init", "-q", str(game)], check=True)
        subprocess.run(["git", "-C", str(game), "add", "config"], check=True)
        names = [str(path) for path in pairing.game_files(game)]
        expect("config/game.yaml" in names).to_be_true()
        expect("modes/base.py" in names).to_be_true()                # not added yet: still sent
        expect("log/production.log" in names).to_be_false()          # ignored
        expect(any(name.startswith(".git/") for name in names)).to_be_true()

    def it_leaves_out_the_venv_logs_and_data_without_git(tmp_path):
        game = _game(tmp_path / "game")
        for folder in (".venv", "data", "log"):
            (game / folder).mkdir()
            (game / folder / "file").write_text("x\n")
        names = [str(path) for path in pairing.game_files(game)]
        expect(names).to_equal(["config/game.yaml", "modes/base.py"])

    def it_refuses_a_folder_that_isnt_a_game(tmp_path):
        with pytest.raises(PairingError, match="isn't a game"):
            pairing.game_files(tmp_path)


def describe_pairing():
    def it_sends_the_game_and_keys_and_brings_back_the_deploy_key(tmp_path):
        game = _game(tmp_path / "grand-prix")
        stick_home = tmp_path / "stick"
        stick_home.mkdir()
        (stick_home / "deploy-key.pub").write_text("ssh-ed25519 AAAAdeploy vukery-os\n")
        (stick_home / "deploy-for").write_text("git@github.com:deathsave/grand-prix.git\n")
        stick = StickHere(stick_home, "game keys deploy\n")
        said = pairing.pair(game, stick, _computer(tmp_path))
        copied = stick_home / "game" / "config" / "game.yaml"
        expect(copied.read_text()).to_equal("game:\n  balls_per_game: 3\n")
        expect((stick_home / "keys").read_text()).to_equal(f"{KEY} me@laptop\n")
        expect((stick_home / "done").exists()).to_be_true()
        expect("  ssh-ed25519 AAAAdeploy vukery-os" in said).to_be_true()
        expect(said[-1]).to_equal("Done: the installer carries on.")

    def it_tells_the_installer_the_games_size_first(tmp_path):
        game = _game(tmp_path / "grand-prix")
        stick_home = tmp_path / "stick"
        stick_home.mkdir()
        size = len("game:\n  balls_per_game: 3\n") + len("# the base mode\n")

        said = pairing.pair(game, StickHere(stick_home, "game\n"), _computer(tmp_path))

        expect((stick_home / "game-size").read_text()).to_equal(f"{size}\n")
        expect(said[0]).to_equal("The game: 2 files (0 MB) from grand-prix")

    def it_sends_only_what_the_installer_wants(tmp_path):
        game = _game(tmp_path / "grand-prix")
        stick_home = tmp_path / "stick"
        stick_home.mkdir()
        stick = StickHere(stick_home, "keys\n")
        pairing.pair(game, stick, _computer(tmp_path))
        expect((stick_home / "game").exists()).to_be_false()
        expect((stick_home / "keys").exists()).to_be_true()

    def it_says_so_when_there_are_no_keys_to_send(tmp_path):
        stick_home = tmp_path / "stick"
        stick_home.mkdir()
        home = tmp_path / "me"
        (home / ".ssh").mkdir(parents=True)
        said = pairing.pair(tmp_path, StickHere(stick_home, "keys\n"), home)
        expect(said[0]).to_start_with("No SSH keys")
        expect((stick_home / "keys").exists()).to_be_false()


class Terminal(io.StringIO):
    def isatty(self):
        return True


def describe_showing_how_much_has_gone():
    def it_says_how_much_of_how_much_in_mb_or_gb():
        expect(pairing.progress_line(412_000_000, 1_900_000_000)).to_equal(
            "Sending the game: 412 MB of 1.9 GB (21%)",
        )

    def it_is_all_of_it_for_a_game_of_nothing():
        expect(pairing.progress_line(0, 0)).to_equal("Sending the game: 0 MB of 0 MB (100%)")

    def it_updates_one_line_on_a_terminal_and_ends_it():
        out = Terminal()
        progress = pairing.Progress(2_000_000, out)

        progress.add(1_000_000)
        progress.finish()

        expect(out.getvalue()).to_equal(
            "\rSending the game: 1 MB of 2 MB (50%)\rSending the game: 2 MB of 2 MB (100%)\n",
        )

    def it_says_nothing_when_its_not_a_terminal():
        out = io.StringIO()
        progress = pairing.Progress(2_000_000, out)

        progress.add(1_000_000)
        progress.finish()

        expect(out.getvalue()).to_equal("")
        expect(progress.sent).to_equal(1_000_000)

    def it_counts_what_is_read_of_the_games_files(tmp_path):
        game = _game(tmp_path / "grand-prix")
        files = pairing.game_files(game)
        progress = pairing.Progress(pairing.game_size(game, files), io.StringIO())

        pairing.write_game(game, files, io.BytesIO(), progress)

        expect(progress.sent).to_equal(progress.total)


def describe_reaching_the_stick():
    def _stick(tmp_path, monkeypatch, returncode=0, stderr=b""):
        calls = []

        def run(command, **options):
            calls.append((command, options))
            return subprocess.CompletedProcess(command, returncode, b"game keys\n", stderr)

        def popen(command, **options):
            calls.append((command, options))
            return "a process"

        monkeypatch.setattr(pairing.subprocess, "run", run)
        monkeypatch.setattr(pairing.subprocess, "Popen", popen)
        return Stick("vukery-installer.local", Code("48217730", "a3f9"), tmp_path), calls

    def it_logs_in_as_install_with_the_code_and_only_the_key_it_trusts(tmp_path, monkeypatch):
        stick, calls = _stick(tmp_path, monkeypatch)

        expect(stick.run("cat wants")).to_equal(b"game keys\n")

        command, options = calls[0]
        expect(command[-2:]).to_equal(["install@vukery-installer.local", "cat wants"])
        expect(command).to_contain("StrictHostKeyChecking=yes")
        expect(options["env"]["VUK_IN_PASSWORD"]).to_equal("48217730")
        expect(" ".join(command)).not_to_contain("48217730")      # never on the command line

    def it_sends_through_a_process_it_writes_to(tmp_path, monkeypatch):
        stick, calls = _stick(tmp_path, monkeypatch)

        expect(stick.send("tar -xz -C game")).to_equal("a process")
        expect(calls[0][1]["stdin"]).to_equal(subprocess.PIPE)

    def it_says_what_the_installer_refused(tmp_path, monkeypatch):
        stick, _ = _stick(tmp_path, monkeypatch, returncode=1, stderr=b"Permission denied\n")

        with pytest.raises(PairingError, match="The installer refused: Permission denied"):
            stick.run("cat wants")

    def it_says_when_the_game_wont_unpack(tmp_path):
        game = _game(tmp_path / "grand-prix")
        stick_home = tmp_path / "stick"
        stick_home.mkdir()
        stick = StickHere(stick_home, "game\n")

        def fails(command):
            return subprocess.Popen(
                ["sh", "-c", "cat > /dev/null; exit 1"],
                stdin=subprocess.PIPE,
            )

        stick.send = fails

        with pytest.raises(PairingError, match="couldn't unpack the game"):
            pairing.pair(game, stick, _computer(tmp_path))


def describe_vuk_in():
    def it_says_what_went_wrong_and_exits_1(capsys):
        expect(pairing.main(Path("."), "nope", None)).to_equal(1)
        expect(capsys.readouterr().err).to_start_with("vuk in: nope isn't a pairing code")

    def it_is_a_vuk_command(capsys):
        expect(cli.main(["in", "nope"])).to_equal(1)
        expect(capsys.readouterr().err).to_start_with("vuk in: nope isn't a pairing code")
