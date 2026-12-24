# Security

vukery runs real machines: it fires coils on 48 V, and vukery-os updates a machine over the
network and lets you in over SSH. A problem with any of that is worth hearing about privately
first.

## Reporting a problem

**Please don't open a public issue.** Report it privately instead, from the repository's
**Security** tab: **Report a vulnerability**
([GitHub's private reporting](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)).
Say what it is, how to make it happen, and what it could do. It's read, and answered there.

That's the place for [vukery](https://github.com/vukery/vukery),
[vukery-os](https://github.com/vukery/vukery-os) and
[vukery-hw](https://github.com/vukery/vukery-hw) alike, in the repository it's about.

What counts:

- anything that lets someone reach or change a machine they shouldn't: its updates, its SSH,
  `vuk in`'s pairing, the media protocol;
- anything that can hold a coil on past its limits, or fire one nobody asked for, whatever
  the game's code does.

## Versions

vukery is before 1.0: fixes go into the newest version only. See
[Versions and upgrades](https://vukery.com/reference/versions/) for moving a game to it.
