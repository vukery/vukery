# vukery-os

!!! warning "Early: one machine so far"
    [vukery-os](https://github.com/vukery/vukery-os) is a USB installer
    image, built with [mkosi](https://github.com/systemd/mkosi). Its
    [releases](https://github.com/vukery/vukery-os/releases) install and run
    Grand Prix (an Intel PC with a USB sound card); other machines haven't
    tried it yet. A desktop Linux with [`vuk on`](index.md#from-boot-vuk-on)
    still works too.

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
    - a new password for `vukery` (Enter keeps `pinball`);
    - the network: wired or Wi-Fi, automatic or a fixed address;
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

      It checks it's talking to that stick (the code holds the start of its key),
      sends the game and your SSH keys, and prints the machine's deploy key to add
      on the git host. The installer moves on by itself. If
      `vukery-installer.local` isn't found, add the address the screen shows:
      `vuk in 4821-7730-a3f9 192.168.1.23`;
    - a name for the machine, suggested from the game (`grand-prix`): it's
      `<name>.local` on the network, so each machine needs its own;
    - the time zone;
    - which way up the screen is mounted (Grand Prix's is upside down);
    - the sound card the game plays on.

6. Take the stick out and restart, with the network plugged in. The first
   boot downloads what's left (a game from git, keys from a URL; then SSH takes
   keys only) and sets up the game's packages, which takes a few minutes. From
   then on, the game starts at every boot.

The installer's text is big: Terminus Bold, doubled on screens 1400 pixels
tall or more.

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
  over the network: the one there now is kept as `game.previous`.

Changes that need the network happen at the next boot. Over SSH, `iwctl`
(Wi-Fi) and `networkctl` work as on any Debian.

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
- **Switching it off at the wall is fine:** the disk is checked and repaired
  at every boot (`fsck.repair=yes`), and vukery writes each data file whole
  and on the disk before it replaces the old one.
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

**Don't run `vuk on` on vukery-os:** the system already starts the game.

## Planned

- Releases to download, once the image has booted on a machine.
- A boot splash: vukery's logo, the same screen the game shows while it
  loads.
- Scanning for Wi-Fi networks in the installer, and updating a game without
  the stick or SSH.
- `vuk on` noticing vukery-os.
