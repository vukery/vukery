# vukery-os

!!! note "What works"
    [vukery-os](https://github.com/vukery/vukery-os) is a USB installer
    image, built with [mkosi](https://github.com/systemd/mkosi). Its
    [releases](https://github.com/vukery/vukery-os/releases) install and run
    [COMBAT](https://github.com/deathsave/combat) and
    [Grand Prix](https://github.com/deathsave/grand-prix). A desktop Linux
    with [`vuk up`](index.md#from-boot-vuk-up) still works too.

vukery-os is Debian with only what a game needs, and no desktop. You download
the image, flash it to a USB stick and boot the cabinet PC from it. A few
minutes later the machine boots straight into its game, full screen, and
nothing else runs:

- nothing can blank the screen, ask for a password, show a notification or
  install updates mid-game;
- every machine gets the same image;
- the system is read-only, so switching off at the wall can't break it, and an
  update only takes over once all of it is written (vukery-os 0.0.4 and later).

## Installing a machine

1. Download `vukery-os-<version>.img.xz` from its
   [releases](https://github.com/vukery/vukery-os/releases).
2. Flash it to a USB stick (4 GB or more) with balenaEtcher, Raspberry Pi
   Imager, or `dd`.
3. **Optional: put your game on the stick.** Unplug and replug it: it shows
   up as a drive named `VUKERY`. Copy your game's files into its `game`
   folder (`config/`, `modes/`, `pyproject.toml`, and `.git` to update it
   with git later), then eject it. A game on another USB drive works too.
4. In the PC's firmware settings: boot in UEFI mode, with Secure Boot off.
5. Boot from the stick. It asks for:

    ![The installer's first screen: Install, Repair or Restart](../images/vukery-os/start.png)

    - Install or Repair (below);
    - the disk to install to (16 GB or more), and asks you to type `erase`
      before wiping it. If it already has vukery-os with a game, it offers to
      keep the game's data (audits, settings, high scores): it goes back into
      the game at the first boot, once the game is in place;
    - a new password for `vukery` (Enter keeps `pinball`);
    - the network: wired or Wi-Fi, automatic or a fixed address. For Wi-Fi, pick
      a network in reach (the stick joins it, so a wrong password shows now), or
      type its name and password, and the machine joins it at its first boot. On
      some PCs the stick drops out when the Wi-Fi card starts: typing it in
      leaves the stick's Wi-Fi off, and copying over the network then needs a
      cable;
    - the game: the one it found on a drive, one to download with git, or one
      to copy over the network. For git, SSH is best (`git@github.com:you/game.git`;
      a GitHub, GitLab or Bitbucket https URL is turned into one): the machine gets
      its own key, to add to the repository as a read-only deploy key. Then a
      private game downloads, and later updates (UPDATE in the
      [maintenance menu](../modes/built-in/maintenance.md#update)), with no user name or
      password. A public game still comes over https if the key isn't added;
    - SSH keys, to log in without the password: copied over the network, or
      downloaded at the first boot (`https://github.com/you.keys`);
    - **pairing,** if anything above needs the network: the stick joins it and
      shows a code. On a computer on the same network, in the game's folder:

      ```sh
      vuk in 4821-7730-a3f9
      ```

      ![The pairing screen, with its vuk in line](../images/vukery-os/pairing.png)

      It checks it's talking to that stick (the code holds the start of its key),
      sends the game and your SSH keys, and prints the machine's deploy key to add
      on the git host. The game keeps the git address your computer cloned it
      with; the machine [updates](../modes/built-in/maintenance.md#update) a public
      one over https if it can't reach it over SSH. The installer moves on by itself. If
      `vukery-installer.local` isn't found, add the address the screen shows:
      `vuk in 4821-7730-a3f9 192.168.1.23`;
    - a name for the machine, suggested from the game (`grand-prix`): it's
      `<name>.local` on the network, so each machine needs its own;
    - the time zone;
    - which way up the screen is mounted (Grand Prix's is upside down);
    - the sound card the game plays on. Each card says what it plays to; one
      that only plays to the screen (HDMI) comes last, marked, and a test tone
      plays on the card picked: no tone, try the next.

      ![The sound question, after the test tone](../images/vukery-os/sound.png)

6. Take the stick out and restart, with the network plugged in. The first
   boot downloads what's left (a game from git, keys from a URL; then SSH takes
   keys only) and sets up the game's packages, which takes a few minutes. From
   then on, the game starts at every boot.

The installer's text is big: Terminus Bold, doubled on screens 1400 pixels
tall or more.

## Playing from the stick

The stick can run the game itself, with nothing installed on the PC's disk:
to try vukery-os on a cabinet, or for a machine with no disk to spare.

1. Flash the image to a stick of 8 GB or more, and put your game in its
   `VUKERY` drive's `game` folder (steps 1 to 3 above).
2. Boot from the stick. With a game on it, the first choice is **Play
   (your game) from this stick** (it's further down with no game on it).
3. It asks the same questions as Install, then restarts. Leave the stick in:
   it sets itself up at its first boot, as an installed machine does, and from
   then on starts the game at every boot.

No disk in the PC is changed. The stick's boot menu shows for 3 seconds: the
game starts by itself, and the installer is the other choice there, for
Repair (which lists the stick too) or Install.

What's different from a disk:

- **it starts slower,** and loads the game's pictures and sounds slower, as a
  USB stick is slower than a disk;
- **the game's data** (audits, settings, high scores) is written to the stick,
  which wears out sooner than a disk. The logs stay in memory, so they're gone
  after a restart;
- **updating** means flashing a newer release onto the stick and setting it up
  again: copy the game's `data/` off it first. `vukery-os update` says so;
- **one at a time:** a PC with vukery-os on its disk doesn't offer Play, and a
  stick that plays has to be out when an installed machine starts. Otherwise
  the machine could start with the stick's game and settings instead of its own.

## Changing it later: Repair

Boot the stick again and choose **Repair**. It erases nothing. You can change
the machine's:

- network, including **no network**: once the game is set up, nothing can
  reach the machine, SSH included, until Repair turns the network back on;
- time zone;
- screen rotation;
- sound card;
- name;
- the `vukery` password;
- SSH keys, copied over the network or downloaded at the next boot;
- game, from a drive (put it in the stick's `game` folder), by git, or copied
  over the network: the one there now is kept as `game.previous`;
- system: **Update vukery-os** to the stick's version, with no network.

Changes that need the network happen at the next boot. Over SSH, `iwctl`
(Wi-Fi) and `networkctl` work as on any Debian.

Repair works on machines installed from vukery-os 0.0.4 or later. One from an
older release moves over with a fresh install, keeping the game's data.

## Copying a game over SSH

On a machine that's already installed, a game can also come straight from your computer, over
SSH, with no stick. In the game's folder, leaving out what's only your computer's (its Python
packages, its data and logs):

```sh
COPYFILE_DISABLE=1 tar --no-mac-metadata \
  --exclude ./.venv --exclude ./data --exclude ./log --exclude __pycache__ \
  -czf - . | ssh vukery@grandprix.local 'mkdir -p ~/game && tar -C ~/game -xzf -'
```

(`COPYFILE_DISABLE=1` and `--no-mac-metadata` keep a Mac's `tar` from adding its `._` files;
on Linux, leave them out.) Then, on the machine, set up its packages and start it:

```sh
ssh vukery@grandprix.local
cd ~/game
UV_PYTHON_INSTALL_DIR=/usr/local/share/uv/python uv sync
sudo systemctl restart vukery
sudo journalctl -u vukery -f   # watch it start (or tail -f log/production.log, no sudo)
```

Copying again writes your files over the machine's, but doesn't delete the ones you've
removed. With `.git` copied along, UPDATE still works: for an SSH repo, give the machine a key
(`ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519`) and add `~/.ssh/id_ed25519.pub` to the repo
as a read-only deploy key.

**After a reinstall, SSH warns that the machine's identification has changed:** it has a new
host key, made when it was installed. `ssh-keygen -R grandprix.local` forgets the old one; check
the new one's fingerprint against `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` at the
machine if you want to be sure.

## Updating vukery-os

The system sits read-only in one of two slots on the disk, and an update goes
into the other one. Over SSH:

```sh
vukery-os                 # the version running, both slots, what boots next
sudo vukery-os update     # the latest release, into the other slot
```

The next power-on runs the new version, and the old one stays in its slot. It's
safe to switch off at any point: the new version only becomes what boots once
all of it is written. If it can't get through a boot in three tries, the
machine goes back to the old one by itself.

With no network, flash the new release to a stick, boot it and choose
**Repair**, then **Update vukery-os**.

Or from the machine itself: **UPDATE** in the
[maintenance menu](../modes/built-in/maintenance.md#update) updates the game (with git),
then vukery-os, with no password, and offers to reboot into it (press start).
vukery-os lets the game's user run `sudo vukery-os update` and `sudo systemctl reboot`
without one, and nothing else as root: updating from 0.0.6, rebooting from 0.0.7. Update
an older machine once over SSH.

Updates only happen when you ask. There's no `apt install` on a machine: what's
in the system comes with a release.

## What's on the disk

- **The ESP:** the boot menu (hidden: hold Space as it starts to see it), and a
  kernel for each version, which names its slot;
- **two system slots** of 4 GB, read-only, each labeled with its version, or
  empty;
- **the state partition,** the rest of the disk: everything the machine
  writes. It's layered over the system's `/etc`, `/var`, `/home` (the game is in
  `/home/vukery/game`) and `/root`, so the system itself never changes.

## What's on it

Packages come without anything they only recommend. Each one is there because
the game uses it:

- **X, with no desktop or window manager:** Xorg (with its built-in
  `modesetting` driver), `xinit`, `xrandr`, Mesa for OpenGL, and firmware for
  AMD and Intel GPUs, Realtek network cards and common Wi-Fi cards (Intel,
  Realtek, Atheros, MediaTek);
- **sound:** ALSA, played through OpenAL, with no sound server. The installer
  sets the card by its name, so a USB card stays the one used;
- **video and sound decoding:** the `ffmpeg` command;
- **the game:** `git`, and `uv`, with Python 3.15 already installed;
- **finding it:** the machine answers as `<name>.local` (`ssh vukery@grandprix.local`),
  by systemd-resolved's multicast DNS, with no extra daemon;
- **access:** SSH as `vukery` (password `pinball` unless you changed it; keys only, once
  yours are in), with `sudo`;
- **the network:** wired or Wi-Fi (iwd), set up by the installer.

## How it boots

- **The service:** `vukery.service` logs the `vukery` user in on the first
  console and runs X with the game as its only program (`uv run vuk us`,
  with `VUK_ENV=production`).
- **The screen:** no blanking, no power saving and no mouse cursor.
- **Restarts:** when the game stops, X stops with it, and both start again.
- **The `vukery` user** runs the game and is the login, over SSH or on the
  second console (Ctrl+Alt+F2), with `sudo`.
- **Switching it off at the wall is fine:** the system can't be written to,
  the state partition is checked and repaired at every boot
  (`fsck.repair=yes`), and vukery writes each data file whole and on the disk
  before it replaces the old one.
- **The splash:** from early in the boot, the screen shows vukery's loading
  screen (`vuk`, the blinking cursor, "brace for vukery…"), turned the way the
  screen is mounted, until the game draws the same screen.
- **The boot is quiet:** no status lines over the game's screen, and no TPM
  services (they fail with no TPM). `systemctl --failed` and `journalctl -b`
  still have it all.
- **Serial ports:** a board found by its USB ID (`port: auto` with `usb_id:`,
  see [Serial ports](../hardware/serial-ports.md)) needs nothing more. A
  config that names a udev link (like `/dev/ttyMYPB`) needs its rule in
  `/etc/udev/rules.d/` (over SSH, with `sudo`).
- **Several displays:** copy `/usr/lib/vukery-os/screens.example` to
  `/etc/vukery-os/screens`. It's a script of `xrandr` lines that places each
  monitor before the game starts.

**The system starts the game** (its service is `vukery`), so there's nothing for
[`vuk up`](index.md#from-boot-vuk-up) to set up: it says so, and so does `vuk down`.
[`vuk on` and `vuk off`](index.md#starting-restarting-and-stopping-vuk-on-and-vuk-off) start,
restart and stop it, as on any machine.

## Planned

- `rsync` on the machine, to copy a game over with what you've deleted deleted too.
- Signed updates: today, an update is checked against the release's
  `SHA256SUMS`, downloaded over HTTPS.
