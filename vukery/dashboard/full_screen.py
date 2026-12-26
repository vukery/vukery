"""vuk me's window full screen, or not.

On a Mac it's the green button's full screen, a desktop (Space) of its own you can swipe away
from; pyglet's own covers every desktop, so it's for the rest.
"""

from typing import Any

FULL_SCREEN = 1 << 14         # NSWindowStyleMaskFullScreen: in a Mac window's style while it's full


def is_full(window: Any) -> bool:
    """Whether ``window`` is full screen, however it got there (F11, or the green button)."""
    mac = getattr(window, "_nswindow", None)
    return bool(mac.styleMask() & FULL_SCREEN) if mac is not None else bool(window.fullscreen)


def make_full(window: Any, is_full_screen: bool) -> None:
    """Make ``window`` full screen, or not; nothing if it already is (or isn't)."""
    if is_full(window) == is_full_screen:
        return
    mac = getattr(window, "_nswindow", None)
    if mac is not None:
        mac.toggleFullScreen_(None)
    else:
        window.set_fullscreen(is_full_screen)
