"""Updating a game from git: its newest release, or main's tip with no releases."""

import asyncio
import os
import subprocess

import pytest

from vukery.core import update as updating
from vukery.core.update import https_address, update, uv_sync
from vukery.testing import expect

SYNCED = ["true"]          # stands in for uv sync --locked
SYNC_FAILS = ["false"]


def _git(folder, *args):
    environment = {
        **os.environ,
        "GIT_AUTHOR_NAME": "spec",
        "GIT_AUTHOR_EMAIL": "spec@example.com",
        "GIT_COMMITTER_NAME": "spec",
        "GIT_COMMITTER_EMAIL": "spec@example.com",
    }
    result = subprocess.run(
        ["git", "-C", str(folder), *args],
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def _commit(folder, text):
    (folder / "game.txt").write_text(text)
    _git(folder, "add", "game.txt")
    _git(folder, "commit", "--quiet", "-m", text)
    return _git(folder, "rev-parse", "HEAD")


class Repos:
    """The game's repo (``origin``, where releases are made) and the machine's clone of it."""

    def __init__(self, tmp_path):
        self.origin = tmp_path / "origin"
        self.machine = tmp_path / "machine"
        self.origin.mkdir()
        _git(self.origin, "init", "--quiet", "--initial-branch=main")
        (self.origin / ".gitignore").write_text("data/\n")
        _git(self.origin, "add", ".gitignore")
        self.first = _commit(self.origin, "first")

    def clone(self):
        _git(self.origin.parent, "clone", "--quiet", str(self.origin), str(self.machine))

    def release(self, tag, text=None):
        commit = _commit(self.origin, text or tag)
        _git(self.origin, "tag", tag)
        return commit

    def head(self):
        return _git(self.machine, "rev-parse", "HEAD")

    def update(self, sync=SYNCED):
        return asyncio.run(update(self.machine, sync=sync))


@pytest.fixture
def repos(tmp_path):
    return Repos(tmp_path)


def describe_a_game_with_releases():
    def it_moves_to_the_newest(repos):
        repos.release("v0.1.0")
        repos.clone()
        repos.release("v0.1.9")
        newest = repos.release("v0.1.10")

        result = repos.update()

        expect(result.message).to_equal("v0.1.10")
        expect(result.changed).to_be_true()
        expect(repos.head()).to_equal(newest)

    def it_leaves_out_whats_on_main_after_it(repos):
        repos.clone()
        release = repos.release("v0.1.0")
        _commit(repos.origin, "not released yet")

        repos.update()

        expect(repos.head()).to_equal(release)

    def it_leaves_out_tags_that_arent_releases(repos):
        repos.clone()
        release = repos.release("v0.1.0")
        repos.release("v0.2.0-rc1")

        repos.update()

        expect(repos.head()).to_equal(release)

    def it_says_when_its_up_to_date(repos):
        repos.release("v0.1.0")
        repos.clone()
        _git(repos.machine, "checkout", "--quiet", "v0.1.0")

        result = repos.update()

        expect(result.message).to_equal("UP TO DATE: v0.1.0")
        expect(result.changed).to_be_false()

    def it_never_goes_back(repos):
        repos.release("v0.1.0")
        ahead = _commit(repos.origin, "past the release")
        repos.clone()

        result = repos.update()

        expect(result.message).to_equal("AHEAD OF v0.1.0")
        expect(repos.head()).to_equal(ahead)


def describe_a_game_with_no_releases():
    def it_follows_main(repos):
        repos.clone()
        tip = _commit(repos.origin, "second")

        result = repos.update()

        expect(result.message).to_equal(f"main {tip[:7]}")
        expect(repos.head()).to_equal(tip)


def describe_what_stops_it():
    def it_needs_releases_or_main(repos):
        _git(repos.origin, "branch", "--quiet", "--move", "main", "trunk")
        repos.clone()

        result = repos.update()

        expect(result.message).to_equal("NO RELEASES")

    def it_needs_a_game_from_git(tmp_path):
        result = asyncio.run(update(tmp_path, sync=SYNCED))

        expect(result.message).to_equal("NOT FROM GIT")

    def it_keeps_the_machines_own_changes(repos):
        repos.clone()
        repos.release("v0.1.0")
        (repos.machine / "game.txt").write_text("changed on the machine")

        result = repos.update()

        expect(result.message).to_equal("LOCAL CHANGES")
        expect(repos.head()).to_equal(repos.first)

    def it_doesnt_mind_the_machines_data(repos):
        repos.clone()
        repos.release("v0.1.0")
        (repos.machine / "data").mkdir()
        (repos.machine / "data" / "audits.yaml").write_text("games_played: 12\n")

        result = repos.update()

        expect(result.message).to_equal("v0.1.0")
        expect((repos.machine / "data" / "audits.yaml").read_text()).to_contain("12")

    def it_says_when_it_cant_reach_the_repo(repos, tmp_path):
        repos.clone()
        repos.origin.rename(tmp_path / "gone")

        result = repos.update()

        expect(result.message).to_equal("CAN'T REACH GIT")
        expect(repos.head()).to_equal(repos.first)

    def it_trusts_a_git_host_the_machine_hasnt_seen_yet(repos, tmp_path, monkeypatch):
        # a stand-in ssh, which says how it was run
        tools = tmp_path / "tools"
        tools.mkdir()
        (tools / "ssh").write_text(f'#!/bin/sh\necho "$@" > {tmp_path / "ssh.txt"}\nexit 255\n')
        (tools / "ssh").chmod(0o755)
        monkeypatch.setenv("PATH", f"{tools}{os.pathsep}{os.environ['PATH']}")
        monkeypatch.delenv("GIT_SSH_COMMAND", raising=False)
        repos.clone()
        _git(repos.machine, "remote", "set-url", "origin", "git@git.example:game.git")

        result = repos.update()

        ran = (tmp_path / "ssh.txt").read_text()
        expect(result.message).to_equal("CAN'T REACH GIT")
        expect(ran).to_contain("BatchMode=yes")                       # nobody to answer
        expect(ran).to_contain("StrictHostKeyChecking=accept-new")    # GitHub's key, the first time


def describe_a_game_sent_with_an_ssh_address():
    # what a computer that clones over SSH sends with vuk in: the machine has no key for it
    def _no_ssh(tmp_path, monkeypatch):
        tools = tmp_path / "tools"
        tools.mkdir()
        denied = "#!/bin/sh\necho 'Permission denied (publickey).' >&2\nexit 255\n"
        (tools / "ssh").write_text(denied)
        (tools / "ssh").chmod(0o755)
        monkeypatch.setenv("PATH", f"{tools}{os.pathsep}{os.environ['PATH']}")
        monkeypatch.delenv("GIT_SSH_COMMAND", raising=False)

    def it_updates_over_https(repos, tmp_path, monkeypatch):
        _no_ssh(tmp_path, monkeypatch)
        repos.clone()
        _git(repos.machine, "remote", "set-url", "origin", "git@github.com:deathsave/game.git")
        # the repo's https address, here: the stand-in origin
        https = "https://github.com/deathsave/game.git"
        _git(repos.machine, "config", f"url.{repos.origin}.insteadOf", https)
        release = repos.release("v0.1.0")

        result = repos.update()

        expect(result.message).to_equal("v0.1.0")
        expect(repos.head()).to_equal(release)
        expect(_git(repos.machine, "remote", "get-url", "origin")).to_contain("git@github.com")

    def it_says_when_neither_reaches_it(repos, tmp_path, monkeypatch):
        _no_ssh(tmp_path, monkeypatch)
        repos.clone()
        _git(repos.machine, "remote", "set-url", "origin", "git@github.com:deathsave/game.git")
        _git(repos.machine, "config", "url.file:///nowhere/.insteadOf", "https://github.com/")

        result = repos.update()

        expect(result.message).to_equal("CAN'T REACH GIT")

    def it_knows_the_https_address_of_each_big_host():
        addresses = [
            https_address("git@github.com:deathsave/grand-prix.git"),
            https_address("git@gitlab.com:you/game"),
            https_address("ssh://git@bitbucket.org/you/game.git"),
            https_address("git@git.example:game.git"),
            https_address("https://github.com/deathsave/combat.git"),
        ]

        expect(addresses).to_equal([
            "https://github.com/deathsave/grand-prix.git",
            "https://gitlab.com/you/game.git",
            "https://bitbucket.org/you/game.git",
            None,
            None,
        ])


def describe_installing_its_packages():
    def it_installs_them_in_the_game_folder(repos):
        repos.clone()
        repos.release("v0.1.0")

        repos.update(sync=["touch", "synced"])

        expect((repos.machine / "synced").exists()).to_be_true()

    def it_puts_them_on_the_disk_before_it_says_its_done(repos, monkeypatch):
        synced = []
        monkeypatch.setattr(updating.os, "sync", lambda: synced.append(True))
        repos.clone()
        repos.release("v0.1.0")

        repos.update(sync=SYNCED)

        expect(synced).to_equal([True])

    def it_puts_them_back_on_the_disk_when_they_dont_install(repos, monkeypatch):
        synced = []
        monkeypatch.setattr(updating.os, "sync", lambda: synced.append(True))
        repos.clone()
        repos.release("v0.1.0")

        repos.update(sync=SYNC_FAILS)

        expect(synced).to_equal([True])

    def it_uses_the_uv_running_the_game(monkeypatch):
        monkeypatch.setenv("UV", "/opt/uv/bin/uv")
        expect(uv_sync()).to_equal(["/opt/uv/bin/uv", "sync", "--locked", "--compile-bytecode"])

    def it_goes_back_without_uv(repos):
        repos.clone()
        repos.release("v0.1.0")

        result = repos.update(sync=["/nowhere/uv", "sync"])

        expect(result.message).to_equal("UPDATE FAILED")
        expect(repos.head()).to_equal(repos.first)

    def it_goes_back_when_they_take_too_long(repos, monkeypatch):
        monkeypatch.setattr(updating, "SYNC_SECONDS", 0.2)
        repos.clone()
        repos.release("v0.1.0")

        result = repos.update(sync=["sleep", "5"])

        expect(result.message).to_equal("UPDATE FAILED")
        expect(repos.head()).to_equal(repos.first)

    def it_goes_back_when_they_dont_install(repos):
        repos.clone()
        repos.release("v0.1.0")

        result = repos.update(sync=SYNC_FAILS)

        expect(result.message).to_equal("UPDATE FAILED")
        expect(result.changed).to_be_false()
        expect(repos.head()).to_equal(repos.first)


def describe_updating_vukery_os():
    def _vukery_os(tmp_path, says, code=0):
        """A stand-in for /usr/bin/vukery-os: says what it's told, and how it went."""
        program = tmp_path / "vukery-os"
        program.write_text(f"#!/bin/sh\necho '{says}'\nexit {code}\n")
        program.chmod(0o755)
        return program

    def _update(program):
        return asyncio.run(updating.update_os(program, sudo=()))

    def it_downloads_a_new_one_for_the_next_power_on(tmp_path):
        program = _vukery_os(tmp_path, "vukery-os 0.0.6 is ready. The next power-on runs it")
        result = _update(program)
        expect(result.message).to_equal("OS 0.0.6 AT POWER-ON")
        expect(result.changed).to_be_true()

    def it_says_when_its_up_to_date(tmp_path):
        result = _update(_vukery_os(tmp_path, "Nothing newer: 0.0.5 is the latest."))
        expect((result.message, result.changed)).to_equal(("OS UP TO DATE", False))

    def it_says_so_when_this_vukery_os_doesnt_let_the_game_update_it(tmp_path):
        program = _vukery_os(tmp_path, "sudo: a password is required", code=1)
        expect(_update(program).message).to_equal("OS NEEDS SSH")

    def it_says_when_it_fails(tmp_path):
        expect(_update(_vukery_os(tmp_path, "can't reach", code=1)).message).to_equal(
            "OS UPDATE FAILED"
        )

    def it_leaves_a_machine_without_vukery_os_alone(tmp_path):
        expect(_update(tmp_path / "vukery-os")).to_be_none()

    def it_never_waits_for_a_password():
        expect(updating.SUDO).to_equal(("sudo", "--non-interactive"))


def describe_rebooting():
    def it_reboots_with_systemctl(tmp_path):
        said = tmp_path / "said"
        systemctl = tmp_path / "systemctl"
        systemctl.write_text(f"#!/bin/sh\necho \"$@\" >{said}\n")
        systemctl.chmod(0o755)
        expect(asyncio.run(updating.reboot(sudo=(), systemctl=str(systemctl)))).to_be_true()
        expect(said.read_text().strip()).to_equal("reboot")

    def it_says_when_it_cant():
        expect(asyncio.run(updating.reboot(sudo=(), systemctl="false"))).to_be_false()
