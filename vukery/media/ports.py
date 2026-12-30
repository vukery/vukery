"""What to say when the media port is taken: usually by another ``vuk me`` or ``vuk us`` still
running, so it says which one, and how to go on."""

import subprocess

from vukery.core.errors import VukeryError

LOOKUP_SECS = 2.0


def taken(port: int) -> VukeryError:
    """The error for a media port something else holds, naming the process if ``lsof`` finds it."""
    holder = _holder(port)
    held = f" by {holder}" if holder else ""
    return VukeryError(
        f"the media port, {port}, is in use{held}. Another vuk me or vuk us still running is the "
        "usual reason: close it (or stop that process), or give this game another port with "
        "media: port: in config/media.yaml"
    )


def _holder(port: int) -> str | None:
    """``process 40544 in /path/to/game``, or None if it can't be found."""
    pid = _lsof("-t", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN").split("\n")[0]
    if not pid.isdigit():
        return None

    lines = _lsof("-a", "-p", pid, "-d", "cwd", "-Fn").split("\n")
    folders = [line[1:] for line in lines if line.startswith("n")]
    return f"process {pid} in {folders[0]}" if folders else f"process {pid}"


def _lsof(*arguments: str) -> str:
    """What ``lsof`` says, or nothing if it isn't there or takes too long."""
    try:
        done = subprocess.run(
            ["lsof", *arguments],
            capture_output=True,
            text=True,
            timeout=LOOKUP_SECS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.strip()
