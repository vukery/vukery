"""Events: the same ordering rules as MPF, so migrated games behave the same.

Written from MPF's event manager, as reference:
https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/core/events.py

The rules:

1. **Posting never runs handlers right away.** Events are queued and handled
   on the next turn of the event loop.
2. **Handlers run highest priority first.** Equal priorities run in the
   order they were added.
3. **Nested events go first.** Events posted by a handler are handled before
   the rest of the events that were already queued.
4. **Four kinds of event:**
   - normal (``post``): every handler runs;
   - boolean (``post_boolean``): a handler returning ``False`` stops the rest;
   - relay (``post_relay``): a handler returning a dict changes the
     arguments later handlers get;
   - queue (``post_queue``): handlers run one at a time, and any of them can
     ``queue.wait()`` to pause the rest until it calls ``queue.clear()``.
5. **Callbacks run after the queue empties, newest first** (MPF pops them
   off a stack).
6. **Blocking (MPF's ``|block`` and "blocking facilities"):** a handler
   can be added with a ``facility`` name. A handler that returns
   ``Block(name)`` stops lower-priority handlers of the same event in that
   facility; ``BLOCK`` (``Block("all")``) stops lower-priority handlers in
   every facility. Handlers without a facility always run.
"""

import asyncio
import inspect
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import count
from typing import Any

from vukery.core.log import get_logger

log = get_logger("events")


@dataclass(frozen=True)
class Block:
    """Returned by a handler: stop lower-priority handlers of this event in ``facility``."""

    facility: str = "all"

    def __repr__(self) -> str:
        return "BLOCK" if self.facility == "all" else f"Block({self.facility!r})"


BLOCK = Block()  # stops lower-priority handlers in every facility


type Done = Callable[..., Any] | None     # called once a posted event is handled


class EventHandlerError(Exception):
    """A handler raised an exception. Says which handler and event."""


def parameters(callback: Callable[..., Any]) -> frozenset[str] | None:
    """The arguments ``callback`` names. None: it takes whatever it's given (``**kwargs``)."""
    function = getattr(callback, "__func__", callback)
    code = getattr(function, "__code__", None)
    if code is None:
        return _signature_names(callback)
    if code.co_flags & inspect.CO_VARKEYWORDS:
        return None
    return frozenset(code.co_varnames[:code.co_argcount + code.co_kwonlyargcount])


def _signature_names(callback: Callable[..., Any]) -> frozenset[str] | None:
    """What a callable without code of its own (a partial, a class) names, by its signature."""
    try:
        named = inspect.signature(callback).parameters
    except (TypeError, ValueError):   # some of Python's own don't say
        return None
    if any(each.kind is inspect.Parameter.VAR_KEYWORD for each in named.values()):
        return None
    return frozenset(named)


def told(callback: Callable[..., Any], kwargs: dict[str, Any]) -> dict[str, Any]:
    """The part of ``kwargs`` that ``callback`` names: a handler gets only what it asks for."""
    names = parameters(callback)
    if names is None:
        return kwargs
    return {name: value for name, value in kwargs.items() if name in names}


@dataclass
class Handler:
    event: str
    callback: Callable[..., Any]
    priority: int
    facility: str | None  # blocking facility; None: never blocked
    kwargs: dict[str, Any]
    key: int

    def run(self, kwargs: dict[str, Any]) -> Any:
        """Call it with what it names of the event's arguments and its own."""
        return self.callback(**told(self.callback, {**kwargs, **self.kwargs}))

    def __repr__(self) -> str:
        name = getattr(self.callback, "__qualname__", repr(self.callback))
        return f"<{name} on {self.event!r} priority {self.priority}>"


class QueuedEvent:
    """Passed as ``queue=`` to the handlers of a queue event.

    Call ``wait()`` to hold the event until you call ``clear()``.
    """

    def __init__(self) -> None:
        self.is_waiting = False
        self._released: asyncio.Event | None = None

    def wait(self) -> None:
        self.is_waiting = True

    def clear(self) -> None:
        self.is_waiting = False
        if self._released:
            self._released.set()

    async def until_cleared(self) -> None:
        """Wait until ``clear()`` if ``wait()`` was called; otherwise return right away."""
        if self.is_waiting:
            self._released = asyncio.Event()
            await self._released.wait()


@dataclass
class _Posted:
    event: str
    kind: str  # "normal", "boolean", "relay" or "queue"
    callback: Callable[..., Any] | None
    kwargs: dict[str, Any] = field(default_factory=dict[str, Any])


class _Handlers:
    """Who handles each event, and running them in turn, as MPF does (its rule 6: blocking)."""

    def __init__(self) -> None:
        self.handlers: dict[str, list[Handler]] = {}
        self._keys = count(1)

    def add_handler(self, event: str, callback: Callable[..., Any], /, priority: int = 1,
                    facility: str | None = None, **kwargs: Any) -> Handler:
        """Run ``callback`` when ``event`` is posted, with the event's arguments that it names (all
        of them, if it takes ``**kwargs``). Returns a handle for removal.

        ``facility``: the blocking facility this handler belongs to (see rule 6).
        """
        handler = Handler(event, callback, priority, facility, kwargs, next(self._keys))
        handlers = self.handlers.setdefault(event, [])
        handlers.append(handler)
        handlers.sort(key=lambda h: h.priority, reverse=True)  # stable: ties keep insertion order
        return handler

    def remove_handler(self, handler: Handler) -> None:
        handlers = self.handlers.get(handler.event, [])
        if handler in handlers:
            handlers.remove(handler)
        if not handlers:
            self.handlers.pop(handler.event, None)

    def remove_handlers(self, handlers: list[Handler]) -> None:
        for handler in handlers:
            self.remove_handler(handler)

    def has_handlers(self, event: str) -> bool:
        return bool(self.handlers.get(event))

    def _run_handlers(self, posted: _Posted) -> Any:
        # blocked: facility -> priority below which handlers are skipped
        blocked, result = dict[str, int](), None
        for handler in list(self.handlers.get(posted.event, [])):
            if _is_blocked(handler, blocked):
                continue
            outcome = _run(handler, posted, posted.kwargs)
            if posted.kind == "boolean" and outcome is False:
                return False
            if _took(posted, outcome, handler, blocked):
                result = posted.kwargs
        return True if posted.kind == "boolean" else result

    async def _run_queue(self, posted: _Posted) -> None:
        for handler in list(self.handlers.get(posted.event, [])):
            queue = QueuedEvent()
            _run(handler, posted, {**posted.kwargs, "queue": queue})
            await queue.until_cleared()
        if posted.callback:
            posted.callback(**posted.kwargs)


def _is_blocked(handler: Handler, blocked: dict[str, int]) -> bool:
    """Whether a handler with a higher priority blocked this one's facility (or all of them)."""
    if handler.facility is None:
        return False
    return (
        handler.priority < blocked.get("all", handler.priority)
        or handler.priority < blocked.get(handler.facility, handler.priority)
    )


def _run(handler: Handler, posted: _Posted, kwargs: dict[str, Any]) -> Any:
    try:
        return handler.run(kwargs)
    except Exception as e:
        raise EventHandlerError(f"{handler} failed on event {posted.event!r}: {e}") from e


def _took(posted: _Posted, outcome: Any, handler: Handler, blocked: dict[str, int]) -> bool:
    """What a handler returned, taken: a relay's changes (True), or a block on its facility."""
    match posted.kind, outcome:
        case "relay", dict():
            changes: dict[str, Any] = outcome  # type: ignore[assignment]
            posted.kwargs.update(changes)
            return True
        case _, Block(facility=facility):
            blocked[facility] = max(blocked.get(facility, handler.priority), handler.priority)
            return False
        case _:
            return False


class EventManager(_Handlers):
    """Posts events and runs their handlers."""

    def __init__(self, loop: asyncio.AbstractEventLoop):
        super().__init__()
        self.loop = loop
        self._queue: deque[_Posted] = deque()
        self._callbacks: list[tuple[Callable[..., Any], dict[str, Any]]] = []
        self._queue_tasks: set[asyncio.Task[None]] = set()
        self.monitors: list[Callable[[str, dict[str, Any]], None]] = []
        self.is_stopped = False

    # --- posting

    def post(self, event: str, callback: Done = None, **kwargs: Any) -> None:
        self._post(_Posted(event, "normal", callback, kwargs))

    def post_boolean(self, event: str, callback: Done = None, **kwargs: Any) -> None:
        self._post(_Posted(event, "boolean", callback, kwargs))

    def post_relay(self, event: str, callback: Done = None, **kwargs: Any) -> None:
        self._post(_Posted(event, "relay", callback, kwargs))

    def post_queue(self, event: str, callback: Done = None, **kwargs: Any) -> None:
        self._post(_Posted(event, "queue", callback, kwargs))

    async def post_async(self, event: str, **kwargs: Any) -> dict[str, Any]:
        """Post and wait until it's been handled."""
        return await self._post_and_wait(event, "normal", kwargs)

    async def post_queue_async(self, event: str, **kwargs: Any) -> dict[str, Any]:
        """Post a queue event and wait until every handler has released it."""
        return await self._post_and_wait(event, "queue", kwargs)

    async def post_relay_async(self, event: str, **kwargs: Any) -> dict[str, Any]:
        """Post a relay event and wait. Returns the arguments as the handlers left them."""
        return await self._post_and_wait(event, "relay", kwargs)

    async def _post_and_wait(self, event: str, kind: str, kwargs: dict[str, Any]) -> dict[str, Any]:
        future: asyncio.Future[dict[str, Any]] = self.loop.create_future()

        def done(**result: Any) -> None:
            if not future.done():
                future.set_result(result)

        self._post(_Posted(event, kind, done, kwargs))
        return await future

    def _post(self, posted: _Posted) -> None:
        if self.is_stopped:
            log.warning("Event posted after stop: %s", posted.event)
            return
        log.debug("Event: %s %s", posted.event, posted.kwargs or "")
        self._tell_monitors(posted)
        if not posted.callback and posted.event not in self.handlers:
            return
        if not self._queue:
            self.loop.call_soon(self._process)
        self._queue.append(posted)

    def _tell_monitors(self, posted: _Posted) -> None:
        for monitor in self.monitors:
            monitor(posted.event, dict(posted.kwargs))

    def stop(self) -> None:
        self.is_stopped = True
        for task in self._queue_tasks:
            task.cancel()

    # --- processing (MPF's process_event_queue, rule 3 and 5)

    def _process(self) -> None:
        inner: deque[deque[_Posted]] = deque()
        while self._queue or self._callbacks:
            if self._queue:
                self._handle_queued(inner)
            if self._callbacks:
                callback, kwargs = self._callbacks.pop()  # newest first
                callback(**kwargs)

    def _handle_queued(self, inner: deque[deque[_Posted]]) -> None:
        """What's queued, in order, but what its handlers post goes first."""
        current, self._queue = self._queue, deque()
        while current:
            posted = current.popleft()
            if not current and inner:
                current = inner.popleft()
            self._handle(posted)
            if self._queue:  # handlers posted more: those go first
                inner.appendleft(current)
                current, self._queue = self._queue, deque()

    def _handle(self, posted: _Posted) -> None:
        if posted.kind == "queue":
            self._handle_queue_event(posted)
            return
        result = self._run_handlers(posted)
        if posted.callback:
            if result is not None and posted.kind != "normal":
                posted.kwargs["ev_result"] = result
            self._callbacks.append((posted.callback, posted.kwargs))

    def _handle_queue_event(self, posted: _Posted) -> None:
        """Its handlers, in a task, one at a time: each may hold it (``queue.wait()``)."""
        if posted.event in self.handlers:
            task = self.loop.create_task(self._run_queue(posted))
            self._queue_tasks.add(task)
            task.add_done_callback(self._queue_task_done)
        elif posted.callback:
            self._callbacks.append((posted.callback, posted.kwargs))

    def _queue_task_done(self, task: asyncio.Task[None]) -> None:
        self._queue_tasks.discard(task)
        if not task.cancelled() and task.exception():
            raise task.exception()  # type: ignore[misc]
