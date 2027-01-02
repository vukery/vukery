"""The events vukery posts, and those each named thing in a game posts.

``posted()`` reads them from vukery's own code: ``"ball_started"``, and ``"multiball_{}_started"``
where a name goes, following what a name is set to in its function (``"active" if state else
"inactive"``) and the values a function is called with (``self._post_tags("started")``).

``POSTS`` says which of them each kind of named thing posts, for ``vuk what smells`` to find two
things in a game that post the same event (a bank and a counter both named ``lanes`` both post
``lanes_complete``). Its specs check that it has every one ``posted()`` finds.
"""

import ast
from collections.abc import Iterator
from functools import cache
from itertools import product
from pathlib import Path

CODE = Path(__file__).parent

BALL_HOLD = ("ball_hold_{}_held_ball", "ball_hold_{}_full", "ball_hold_{}_balls_released")
COUNTER = ("{}_advanced", "{}_complete")
SHOT = ("{}_lit", "{}_hit", "{}_missed")

# each kind of named thing, and the events it posts: {} is its name
POSTS = {
    "switch": ("{}_active", "{}_inactive"),
    "switch tag": ("sw_{}", "sw_{}_active", "sw_{}_inactive"),
    "mode": (
        "mode_{}_will_start",
        "mode_{}_starting",
        "mode_{}_started",
        "mode_{}_will_stop",
        "mode_{}_stopping",
        "mode_{}_stopped",
    ),
    "mode tag": ("mode_{}_started", "mode_{}_stopped"),
    "ball device": (
        "balldevice_{}_ball_enter",
        "balldevice_{}_ball_entered",
        "balldevice_{}_ball_eject_attempt",
        "balldevice_{}_ejecting_ball",
        "balldevice_{}_ball_eject_success",
        "balldevice_{}_ball_eject_failed",
        "balldevice_{}_broken",
        "balldevice_{}_ball_missing",
    ),
    "drop target": ("drop_target_{}_down", "drop_target_{}_up"),
    "drop target bank": (
        "drop_target_bank_{}_down",
        "drop_target_bank_{}_up",
        "drop_target_bank_{}_mixed",
    ),
    "Bank": ("{}_hit", "{}_lit", "{}_complete"),
    "Counter": COUNTER,
    "Ladder": COUNTER,
    "Shot": SHOT,
    "SkillShot": SHOT,
    "Mystery": ("{}_spinning", "{}_awarded"),
    "ExtraBall": (
        "extra_ball_{}_lit",
        "extra_ball_{}_awarded",
        "extra_ball_{}_award_disabled",
        "{}_missed",
    ),
    "Carousel": ("carousel_{}_showing", "carousel_{}_selected"),
    "Multiball": (
        "multiball_{}_started",
        "multiball_{}_ball_added",
        "multiball_{}_shoot_again",
        "multiball_{}_hurry_up",
        "multiball_{}_grace_period",
        "multiball_{}_shoot_again_ended",
        "multiball_{}_ball_lost",
        "multiball_{}_ended",
        "ball_save_{}_timer_start",
        "ball_save_{}_add_a_ball_timer_start",
    ),
    "BallSave": (
        "ball_save_{}_enabled",
        "ball_save_{}_disabled",
        "ball_save_{}_timer_start",
        "ball_save_{}_hurry_up",
        "ball_save_{}_grace_period",
        "ball_save_{}_saving_ball",
    ),
    "BallHold": BALL_HOLD,
    "MultiballLock": (*BALL_HOLD, "multiball_lock_{}_full", "multiball_lock_{}_locked_ball"),
}

# what goes in these is a number or a variable's name, not a thing's
NUMBERED = ("ball_search_phase_{}", "tilt_warning_{}", "machine_var_{}", "player_{}")

# parts whose name is their mode's unless they're given one; the rest take their attribute's
NAMED_FOR_THE_MODE = ("Multiball", "BallSave", "BallHold", "MultiballLock", "Carousel")

POSTING = {
    "post",
    "post_boolean",
    "post_relay",
    "post_queue",
    "post_async",
    "post_queue_async",
    "post_relay_async",
}

# how an event's posted says what its handlers can do (the rest are normal events)
KINDS = {
    "post_boolean": "boolean",
    "post_relay": "relay",
    "post_relay_async": "relay",
    "post_queue": "queue",
    "post_queue_async": "queue",
}

Known = dict[str, set[str]]
Function = ast.FunctionDef | ast.AsyncFunctionDef


def strings(node: ast.expr, known: Known) -> set[str] | None:
    """The names an expression can be, ``{}`` for what's only known as it runs; ``None`` for a
    name that's the game's own (an entry's event, a prize's)."""
    match node:
        case ast.Constant(value=str(value)):
            return {value}
        case ast.Name(id=name) if name in known:
            return known[name]
        case ast.FormattedValue(value=value):
            return strings(value, known)
        case _:
            return combined(node, known)


def combined(node: ast.expr, known: Known) -> set[str] | None:
    """One of two (``a if b else c``), or parts put together (an f-string, ``a + b``)."""
    match node:
        case ast.IfExp(body=body, orelse=orelse):
            first, second = strings(body, known), strings(orelse, known)
            return first | second if first is not None and second is not None else None
        case ast.JoinedStr(values=values):
            return joined([strings(value, known) for value in values])
        case ast.BinOp(op=ast.Add(), left=left, right=right):
            return joined([strings(left, known), strings(right, known)])
        case _:
            return None


def joined(parts: list[set[str] | None]) -> set[str]:
    return {"".join(choice) for choice in product(*(part or {"{}"} for part in parts))}


def calls(tree: ast.Module) -> dict[str, list[ast.Call]]:
    """Each method or function a file calls by name (``self._post_tags("started")``)."""
    found: dict[str, list[ast.Call]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
            if name:
                found.setdefault(name, []).append(node)
    return found


def given(function: Function, called: list[ast.Call]) -> Known:
    """What a function's parameters are given where it's called, when that's always a string."""
    known: Known = {}
    names = [arg.arg for arg in function.args.args if arg.arg not in ("self", "cls")]
    for index, name in enumerate(names):
        values = [strings(call.args[index], {}) if len(call.args) > index else None
                  for call in called]
        if values and all(value is not None for value in values):
            known[name] = set().union(*(value for value in values if value is not None))
    return known


def assigned(function: Function, known: Known) -> Known:
    """Its local names set to a string, or to one of two (``"active" if state else …``)."""
    for node in ast.walk(function):
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name) and (found := strings(node.value, known)):
                known = known | {target.id: found}
    return known


def is_posting(node: ast.AST) -> bool:
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr in POSTING and bool(node.args))


def posted_in(path: Path) -> Iterator[tuple[str, str]]:
    """Each event a file posts, and the method that posts it (``post_queue``…)."""
    tree = ast.parse(path.read_text())
    called = calls(tree)
    for function in ast.walk(tree):
        if isinstance(function, Function):
            known = assigned(function, given(function, called.get(function.name, [])))
            for node in ast.walk(function):
                if is_posting(node):
                    how = node.func.attr                                 # type: ignore[attr-defined]
                    events = strings(node.args[0], known) or ()          # type: ignore[attr-defined]
                    yield from ((event, how) for event in events)


@cache
def kinds() -> dict[str, str]:
    """Every event vukery posts, ``{}`` where a name goes (``multiball_{}_started``), and its
    kind: ``normal``, ``boolean``, ``relay`` or ``queue``."""
    found: dict[str, str] = {}
    for path in CODE.rglob("*.py"):
        for event, how in posted_in(path):
            if found.get(event, "normal") == "normal":
                found[event] = KINDS.get(how, "normal")
    return found


def posted() -> frozenset[str]:
    """Every event vukery posts, ``{}`` where a name goes (``multiball_{}_started``)."""
    return frozenset(kinds())


def vukerys_own() -> frozenset[str]:
    """The events vukery posts whole, with no name in them (``extra_ball_awarded``)."""
    return frozenset(event for event in posted() if "{" not in event)
