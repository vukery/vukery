# Running a machine

!!! note "0.2.x"
    [COMBAT](https://github.com/deathsave/combat) (a FAST Nano) and
    [Grand Prix](https://github.com/deathsave/grand-prix) (legacy OPP boards
    and a CobraPin) run on [vukery-os](vukery-os.md).

**A machine runs [vukery-os](vukery-os.md):** flash it to a USB stick, boot the
cabinet PC from it, and it installs itself and boots straight into the game. A
desktop Linux can run a game from boot too, with [`vuk on`](#from-boot-vuk-on).

This section is about the machine itself: its environments, getting it ready for
people who aren't you, the [settings and audits](settings-and-audits.md) it keeps,
and its [logs](logging.md). Its boards are [Hardware](../hardware/fast.md), and
working on it from its own buttons is the
[maintenance mode](../modes/built-in/maintenance.md).

## Environments

`VUK_ENV` picks one (`development` by default; see
[the vuk command](../tools/cli.md#environment-variables)):

- **development** uses simulated hardware unless you pass `--hardware`. The
  troughs start full, and an ejected ball leaves the trough by itself.
- **test** is what `vuk you` always uses. It never touches hardware, and
  writes no log files.
- **production** runs the real machine. It needs a `hardware: platform:`
  (`fast` or `cobrapin`), and won't start without one.

**Each environment has its own config on top of the shared one:** every
`config/*.yaml` is merged, then `config/environments/<env>.yaml` (or every
file in a `config/environments/<env>/` folder) over it. A new machine's
`production.yaml` is where its hardware goes: the `fast:` or `cobrapin:`
section, ports and boards. Game code never asks which environment it's in.

## Putting a machine on route

A machine on location, played by people who aren't you, runs the same game.
A few things are worth changing before it goes out:

- **Log less.** The log keeps everything by default (`debug`), so a problem
  seen at home can be read about afterwards. On route, what happened is enough,
  not how: set `info`, or `warning` for only what went wrong, in the
  production config (`config/environments/production.yaml`):

  ```yaml
  logging:
    level: info
  ```

  The log still has every game, ball and final score, and every switch hit.
  See [Logging](logging.md).
- **Free play off:** **Adjustments** in the
  [maintenance menu](../modes/built-in/maintenance.md#adjustments).
- **Nothing to do for the coils:** their pulse and hold limits are enforced
  in the engine everywhere, and FAST's watchdog turns them off if the computer
  stops ([CobraPin](../hardware/cobrapin.md) boards have none).

## From boot: `vuk on`

On a desktop Linux (Xubuntu, Ubuntu), `vuk on` sets the machine up. A machine
that runs [vukery-os](vukery-os.md) needs none of this: it's built in.

On the machine (Linux), once, in the game's folder:

```console
vuk on               # set the machine up and start the game (asks for your password: sudo)
```

That's all: a game needs no setup files of its own. `vuk on`:

- installs `vukery-<folder>.service`, which runs `uv run vuk us` with
  `VUK_ENV=production` in the game folder, as you, once the display is up. It
  keeps the screen from blanking, and starts the game again three seconds
  after it stops;
- installs udev rules (`99-vukery.rules`) so ModemManager doesn't probe the
  FAST or CobraPin boards' serial ports at boot;
- with [legacy OPP boards](../hardware/cobrapin.md#legacy-opp-boards-is_opp-true),
  keeps the kernel's thermometer driver off them;
- adds you to the `dialout` group for the serial ports, if you aren't in it
  (it counts from the next login);
- logs you in to the desktop at boot, on Xorg, with no screen blanking:
  - **Xubuntu (lightdm):** with no mouse cursor either
    (`/etc/lightdm/lightdm.conf.d/50-vukery.conf`);
  - **Ubuntu (GDM):** sets auto-login and turns Wayland off in
    `/etc/gdm3/custom.conf`, keeping your file as `custom.conf.vukery-backup`
    (`vuk off --remove` puts it back). The service also turns off GNOME's
    idle blanking and lock screen;
  - with another login manager, it says to turn on auto-login in its
    settings;
- keeps password prompts away:
  - **the lock screen:** Xubuntu's (`xfce4-screensaver`, or `light-locker` on
    older ones) no longer starts with the desktop;
  - **"Authentication is required" windows:** neither the desktop's updater
    nor the program that shows those windows starts. Update the machine from
    a terminal (`sudo apt update && sudo apt upgrade`);
  - **the sign-in screen:** a login manager logs in by itself once, so if the
    display is slow to start, its sign-in screen stays up. When the game
    starts and finds it there for 10 seconds, it starts the login manager
    again, which logs in again. It tries up to three times a boot, and the
    game's journal says so ("At the sign-in screen: …").

  A window asking for the **Wi-Fi** password or to unlock the **keyring** is
  one to fix on the machine: the desktop logged in without a password, so it
  can't read a Wi-Fi password saved for your user only. In the network's
  settings (Wi-Fi Security), choose to store the password for all users.

Then reboot once to see it all come up by itself.

```console
vuk on --status      # is it running?
journalctl -u vukery-combat -f   # follow its output
vuk off              # stop it; it starts again at the next boot
vuk off --remove     # take it all away (your group membership stays)
vuk on --print       # show the files vuk on writes, install nothing
```

Run `vuk on` again after changing the game: it rewrites the files and
restarts the service. **RESTART**, in the machine's own
[maintenance menu](../modes/built-in/maintenance.md#restart), restarts the game without a
terminal, and **UPDATE** brings a game from git up to its newest release and restarts into it. `vuk us` stops cleanly on SIGTERM, which is how systemd
stops it. Only one `vuk us` can run the hardware at a time: a second one says
which process has it.
