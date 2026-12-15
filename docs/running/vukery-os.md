# vukery-os

!!! warning "Planned: not booted on a machine yet"
    [vukery-os](https://github.com/vukery/vukery-os) is a USB installer
    image, built with [mkosi](https://github.com/systemd/mkosi). There's no
    release to download yet, and it hasn't been booted on a machine. Until
    then, machines run on a desktop Linux with
    [`vuk on`](index.md#from-boot-vuk-on).

vukery-os is Debian with only what a game needs, and no desktop. You download
the image, flash it to a USB stick and boot the cabinet PC from it. A few
minutes later the machine boots straight into its game, full screen, and
nothing else runs:

- nothing can blank the screen, ask for a password, show a notification or
  install updates mid-game;
- every machine gets the same image.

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
    - Install or Repair (below);
    - the disk to install to (8 GB or more), and asks you to type `erase`
      before wiping it;
    - a name for the machine, suggested from the game (`grand-prix`): it's
     `<name>.local` on the network, so each machine needs its own;
    - a new password for `vukery` (Enter keeps `pinball`);
    - the network: wired or Wi-Fi, automatic or a fixed address;
    - the time zone;
    - which way up the screen is mounted (Grand Prix's is upside down);
    - the sound card the game plays on;
    - optionally, where your SSH keys are (`https://github.com/you.keys`);
    - the game: the one it found on a drive, or its git URL. SSH is best
      (`git@github.com:you/game.git`; a GitHub, GitLab or Bitbucket https URL is turned
      into one): the installer makes the machine its own key and shows it, for you to add
      to the repository as a read-only deploy key. Then a private game downloads, and
      later pulls, with no user name or password. A public game still comes over https
      if the key isn't added.

    It doesn't need the network.
6. Take the stick out and restart, with the network plugged in. The first
   boot fetches your keys (then SSH takes keys only) and the game, and sets up
   the game's packages. From then on, the game starts at every boot.

## Changing it later: Repair

Boot the stick again and choose **Repair**. It erases nothing. You can change
the machine's:

- network, including **no network**: once the game is set up, nothing can
  reach the machine, SSH included, until Repair turns the network back on;
- time zone;
- screen rotation;
- sound card;
- name;
- your password;
- SSH keys;
- game, from a drive (put it in the stick's `game` folder) or by git: the
  one there now is kept as `game.previous`.

Changes that need the network happen at the next boot. Over SSH, `iwctl`
(Wi-Fi) and `networkctl` work as on any Debian.

## What's on it

Packages come without anything they only recommend. Each one is there because
the game uses it:

- **X, with no desktop or window manager:** Xorg (with its built-in
  `modesetting` driver), `xinit`, `xrandr`, Mesa for OpenGL, and firmware for
  AMD and Intel GPUs and Realtek network cards;
- **sound:** ALSA, played through OpenAL, with no sound server;
- **video and sound decoding:** the `ffmpeg` command;
- **the game:** `git`, and `uv`, with Python 3.15 already installed;
- **finding it:** the machine answers as `<name>.local` (`ssh you@grand-prix.local`),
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
- **The `vukery` user** has no password and no sudo. You log in over SSH
  as yourself, or on the second console (Ctrl+Alt+F2).
- **Several displays:** copy `/usr/lib/vukery-os/screens.example` to
  `/etc/vukery-os/screens`. It's a script of `xrandr` lines that places each
  monitor before the game starts.

**Don't run `vuk on` on vukery-os:** the system already starts the game.

## Planned

- Releases to download, once the image has booted on a machine.
- A boot splash: vukery's logo, the same screen the game shows while it
  loads.
- Scanning for Wi-Fi networks in the installer, and updating a game without
  the stick or SSH.
- `vuk on` noticing vukery-os.
