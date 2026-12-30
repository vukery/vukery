"""The System 11 A/C relay overlay (``vukery/platforms/system11.py``), on virtual time."""

import asyncio
from types import SimpleNamespace

import pytest

from vukery.core.clock import VirtualClock
from vukery.core.errors import CoilLimitError, ConfigError
from vukery.core.events import EventManager
from vukery.core.switches import SwitchConfig as CoreSwitchConfig
from vukery.core.switches import SwitchController
from vukery.devices.coil import Coil, CoilConfig
from vukery.platforms.interfaces import DriverConfig, PulseSettings
from vukery.platforms.simulated import SimulatedPlatform
from vukery.platforms.system11 import (
    System11Config,
    System11Driver,
    System11OverlayPlatform,
)
from vukery.testing import expect


def describe_system11_config():
    def it_takes_mpfs_defaults():
        cfg = System11Config.from_yaml({"ac_relay_driver": "c_ac_relay"})
        expect(cfg.ac_relay_delay_ms).to_equal(75)
        expect(cfg.ac_relay_debounce_ms).to_equal(0)
        expect(cfg.ac_relay_switch).to_be_none()
        expect(cfg.prefer_a_side_event).to_equal("game_ended")
        expect(cfg.prefer_c_side_event).to_equal("game_will_start")
        expect(cfg.will_queue_c_side_while_preferred).to_be_true()
        expect(cfg.is_debugging).to_be_false()

    def it_reads_all_settings_and_times():
        cfg = System11Config.from_yaml(
            {
                "ac_relay_driver": "c_ac_relay",
                "ac_relay_delay_ms": "0.4s",
                "ac_relay_debounce_ms": "40ms",
                "ac_relay_switch": "s_ac_relay",
                "prefer_a_side_event": "prefer_a",
                "prefer_c_side_event": "prefer_c",
                "will_queue_c_side_while_preferred": False,
                "platform": "fast",
                "is_debugging": True,
            }
        )
        expect(cfg.ac_relay_delay_ms).to_equal(400)
        expect(cfg.ac_relay_debounce_ms).to_equal(40)
        expect(cfg.ac_relay_switch).to_equal("s_ac_relay")
        expect(cfg.prefer_a_side_event).to_equal("prefer_a")
        expect(cfg.prefer_c_side_event).to_equal("prefer_c")
        expect(cfg.will_queue_c_side_while_preferred).to_be_false()
        expect(cfg.is_debugging).to_be_true()

    @pytest.mark.parametrize(
        ("data", "match"),
        [
            ({}, "ac_relay_driver"),
            ({"ac_relay_driver": ""}, "ac_relay_driver"),
            ({"ac_relay_driver": 7}, "ac_relay_driver"),
            ({"ac_relay_driver": "c1", "colour": "red"}, "colour"),
            ({"ac_relay_driver": "c1", "queue_c_side_while_preferred": True}, "will_queue_c_side"),
            ({"ac_relay_driver": "c1", "debug": True}, "is_debugging"),
            ({"ac_relay_driver": "c1", "platform": "cobrapin"}, "platform"),
            ({"ac_relay_driver": "c1", "ac_relay_switch": 5}, "ac_relay_switch"),
            ({"ac_relay_driver": "c1", "ac_relay_delay_ms": -1}, "negative"),
            ({"ac_relay_driver": "c1", "ac_relay_debounce_ms": -5}, "negative"),
            ({"ac_relay_driver": "c1", "will_queue_c_side_while_preferred": 1}, "true or false"),
            ({"ac_relay_driver": "c1", "is_debugging": "yes"}, "true or false"),
        ],
    )
    def it_refuses_bad_settings(data, match):
        with pytest.raises(ConfigError, match=match):
            System11Config.from_yaml(data)


class FakeHwDriver:
    """Records every call made on a driver, in order."""

    def __init__(self, number, config):
        self.number = number
        self.config = config
        self.calls: list[tuple] = []
        self.pulse_return = None
        self.timed_return = None

    def names(self) -> list[str]:
        return [c[0] for c in self.calls]

    def pulse(self, pulse_settings):
        self.calls.append(("pulse", pulse_settings))
        return self.pulse_return

    def timed_enable(self, pulse_settings, hold_settings):
        self.calls.append(("timed_enable", pulse_settings, hold_settings))
        return self.timed_return

    def enable(self, pulse_settings, hold_settings):
        self.calls.append(("enable", pulse_settings, hold_settings))

    def disable(self):
        self.calls.append(("disable",))

    def get_board_name(self):
        return "Fake board"


class FakeRelayHwDriver(FakeHwDriver):
    """A FAST-like driver that can set a virtual relay switch (mode 25)."""

    def __init__(self, number, config):
        super().__init__(number, config)
        self.relays: list[tuple] = []

    def set_relay(self, relay_switch, closed_ms, open_ms):
        self.relays.append((relay_switch, closed_ms, open_ms))


class FakeUnderlying:
    """Stands in for FastHardwarePlatform under the overlay."""

    def __init__(self, with_relay_method=False):
        self.with_relay_method = with_relay_method
        self.configured: list[tuple] = []
        self.by_number: dict[str, FakeHwDriver] = {}
        self.rules: list[tuple] = []

    def configure_driver(self, config, number, platform_settings=None):
        self.configured.append((config, number, platform_settings))
        cls = FakeRelayHwDriver if self.with_relay_method else FakeHwDriver
        driver = cls(number, config)
        self.by_number[str(number)] = driver
        return driver

    def configure_switch(self, number, config, platform_settings=None):
        return SimpleNamespace(number=int(number), hw_number=str(number), config=config)

    async def get_hw_switch_states(self):
        return {1: 1}

    def _rule(self, name, *args):
        self.rules.append((name, args))

    def set_pulse_on_hit_rule(self, *args):
        self._rule("pulse_on_hit", *args)

    def set_pulse_on_hit_and_release_rule(self, *args):
        self._rule("pulse_on_hit_and_release", *args)

    def set_pulse_on_hit_and_enable_and_release_rule(self, *args):
        self._rule("pulse_hold_release", *args)

    def set_pulse_on_hit_and_release_and_disable_rule(self, *args):
        self._rule("pulse_disable", *args)

    def set_pulse_on_hit_and_enable_and_release_and_disable_rule(self, *args):
        self._rule("pulse_hold_disable", *args)

    def clear_hw_rule(self, *args):
        self._rule("clear", *args)


class _Interval:
    """A repeating timer on VirtualClock, cancellable like host.schedule_interval's."""

    def __init__(self, clock, seconds, callback):
        self.clock, self.seconds, self.callback = clock, seconds, callback
        self.cancelled = False
        self.timer = clock.call_later(seconds, self._fire)

    def _fire(self):
        if self.cancelled:
            return
        self.callback()
        if not self.cancelled:
            self.timer = self.clock.call_later(self.seconds, self._fire)

    def cancel(self):
        self.cancelled = True
        self.timer.cancel()


class ClockHost:
    """The PlatformHost services the overlay uses, backed by VirtualClock."""

    def __init__(self, clock):
        self.clock = clock
        self.calls: dict[str, object] = {}

    def now(self) -> float:
        return self.clock.now()

    def call_later(self, name, ms, callback) -> None:
        self.cancel_call(name)
        self.calls[name] = self.clock.call_later(ms / 1000.0, callback)

    def cancel_call(self, name) -> None:
        timer = self.calls.pop(name, None)
        if timer is not None:
            timer.cancel()

    def schedule_interval(self, callback, seconds):
        return _Interval(self.clock, seconds, callback)


def _coil(platform, name: str, number: str, hold: float = 0.0) -> Coil:
    entry = {"number": number, "default_pulse_ms": 50}
    if hold:
        entry["default_hold_power"] = hold
    return Coil(CoilConfig.from_yaml(name, entry), platform, 25500)


class Rig:
    """An overlay, its underlying platform, real Coils and a SwitchController on VirtualClock."""

    def __init__(
        self,
        overlay_cfg: dict | None = None,
        relay_cfg: dict | None = None,
        with_switch: bool = False,
        with_relay_method: bool = False,
    ):
        self.loop = asyncio.new_event_loop()
        self.clock = VirtualClock(self.loop)
        self.host = ClockHost(self.clock)
        self.events = EventManager(self.loop)
        self.underlying = FakeUnderlying(with_relay_method=with_relay_method)
        self.sim = SimulatedPlatform(self.host, simulate_balls=False)
        self.switches = SwitchController(self.events, self.clock)
        self.switches.add(CoreSwitchConfig(name="s_ac_relay", number="51"), self.sim)

        full = {
            "ac_relay_driver": "c_ac_relay",
            "ac_relay_switch": "s_ac_relay" if with_switch else None,
            **(overlay_cfg or {}),
        }
        self.cfg = System11Config.from_yaml(full)
        self.overlay = System11OverlayPlatform(self.host, self.cfg, self.underlying)

        base_relay = {"number": "c20", "default_hold_power": 1.0, "max_hold_power": 1.0}
        relay_coil_cfg = CoilConfig.from_yaml("c_ac_relay", {**base_relay, **(relay_cfg or {})})
        self.relay_coil = Coil(relay_coil_cfg, self.underlying, 25500)
        self.coils = {"c_ac_relay": self.relay_coil}
        self.coils.update(self._named("c_outhole", "c01a"))
        self.coils.update(self._named("c_trough", "c02a"))
        self.coils.update(self._named("f_loop", "c09c"))
        self.coils.update(self._named("f_saucer", "c10c", hold=0.5))
        self.coils.update(self._named("c_pop", "c26", hold=0.5))

        self.overlay.start(self.events, self.coils, self.switches)
        self.clock.advance(0)

    def _named(self, name: str, number: str, hold: float = 0.0) -> dict[str, Coil]:
        return {name: _coil(self.overlay, name, number, hold)}

    def advance(self, seconds: float) -> None:
        self.clock.advance(seconds)
        self.clock.advance(0)

    def post(self, event: str) -> None:
        self.events.post(event)
        self.advance(0)

    def set_switch(self, name: str, state: int) -> None:
        self.switches.set_state(name, state)
        self.advance(0)

    def drv(self, base: str) -> FakeHwDriver:
        return self.underlying.by_number[base]

    def relay_names(self) -> list[str]:
        return self.relay_coil.hw_driver.names()

    def stop(self) -> None:
        self.overlay.stop()
        self.events.stop()
        pending = [t for t in asyncio.all_tasks(self.loop) if not t.done()]
        for task in pending:
            task.cancel()
        if pending:
            self.loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        self.loop.close()


@pytest.fixture
def make():
    rigs = []

    def build(*args, **kwargs):
        rig = Rig(*args, **kwargs)
        rigs.append(rig)
        return rig

    yield build
    for rig in rigs:
        rig.stop()


def describe_overlay_setup_and_drivers():
    def it_wraps_a_and_c_numbers_and_shares_one_driver_per_base(make):
        rig = make()
        over = rig.overlay
        d_a = over.configure_driver(DriverConfig(name="x"), "c11a", {"pwm2_ms": 100})
        d_c = over.configure_driver(DriverConfig(name="x"), "c11C", {"pwm2_ms": 999})
        expect(isinstance(d_a, System11Driver)).to_be_true()
        expect(d_a.side).to_equal("A")
        expect(d_c.side).to_equal("C")
        expect(d_a.platform_driver).to_be(d_c.platform_driver)
        expect(len([c for c in rig.underlying.configured if c[1] == "c11"])).to_equal(1)
        expect(rig.underlying.configured[-1][2]).to_equal({"pwm2_ms": 100})
        expect(repr(d_a)).to_equal("System11Driver.c11a")
        expect(d_a.get_board_name()).to_equal("Fake board")
        expect(d_a.config.name).to_equal("x")

        direct = over.configure_driver(DriverConfig(name="y"), "c20", None)
        expect(isinstance(direct, System11Driver)).to_be_false()
        empty_num = over.configure_driver(DriverConfig(name="z"), "", None)
        expect(isinstance(empty_num, System11Driver)).to_be_false()
        expect(over.drivers.get("")).to_be_none()

    def it_forwards_switch_configuration_and_initial_states(make):
        rig = make()
        sw = rig.overlay.configure_switch("51", CoreSwitchConfig(name="s", number="51"), None)
        expect(sw.number).to_equal(51)
        expect(rig.loop.run_until_complete(rig.overlay.get_hw_switch_states())).to_equal({1: 1})

    def it_sets_up_fast_virtual_relay_switch_and_switch_handlers(make):
        rig = make({"ac_relay_switch": "s_ac_relay"}, with_switch=True, with_relay_method=True)
        drv = rig.relay_coil.hw_driver
        expect(isinstance(drv, FakeRelayHwDriver)).to_be_true()
        expect(drv.relays).to_equal([(rig.switches["s_ac_relay"].hw, 20, 20)])
        expect(rig.overlay.relay_switch).to_be(rig.switches["s_ac_relay"])

    def it_skips_set_relay_when_underlying_driver_has_none(make):
        rig = make({"ac_relay_switch": "s_ac_relay"}, with_switch=True, with_relay_method=False)
        expect(rig.overlay.relay_switch is not None).to_be_true()

    def it_refuses_missing_relay_coil_bad_hold_power_and_bad_switch(make):
        rig = make()
        with pytest.raises(ConfigError, match="no coil named 'c_missing'"):
            bad_cfg = System11Config.from_yaml({"ac_relay_driver": "c_missing"})
            System11OverlayPlatform(rig.host, bad_cfg, rig.underlying).start(
                rig.events, rig.coils, rig.switches
            )

        weak = _coil(rig.underlying, "c_weak", "c21", hold=0.5)
        with pytest.raises(CoilLimitError):
            cfg2 = System11Config.from_yaml({"ac_relay_driver": "c_weak"})
            System11OverlayPlatform(rig.host, cfg2, rig.underlying).start(
                rig.events, {"c_weak": weak}, rig.switches
            )

        with pytest.raises(ConfigError, match="s_nope"):
            bad_cfg3 = System11Config.from_yaml(
                {"ac_relay_driver": "c_ac_relay", "ac_relay_switch": "s_nope"}
            )
            System11OverlayPlatform(rig.host, bad_cfg3, rig.underlying).start(
                rig.events, rig.coils, rig.switches
            )

    def it_refuses_invalid_side(make):
        rig = make()
        action = SimpleNamespace()
        with pytest.raises(ConfigError, match="Invalid side X"):
            rig.overlay.driver_action(rig.drv("c01"), action, "X")

    def it_checks_side_properties_directly(make):
        over = make().overlay
        now = over.host.now()
        over.relay_switch = SimpleNamespace(state=0)
        expect(over.a_side_enabled).to_be_true()
        expect(over.c_side_enabled).to_be_false()
        over.relay_switch = SimpleNamespace(state=1)
        expect(over.a_side_enabled).to_be_false()
        expect(bool(over.c_side_enabled)).to_be_true()

        over.ac_relay_in_transition = True
        expect(over.a_side_enabled).to_be_false()
        expect(over.c_side_enabled).to_be_false()
        over.ac_relay_in_transition = False

        over.relay_switch = None
        over.a_side_done_time = now + 1.0
        expect(over.a_side_active).to_be_true()
        expect(over.a_side_busy).to_be_true()
        over.a_side_done_time = now - 1.0
        over.a_side_queue = {(1, 2)}
        expect(over.a_side_active).to_be_false()
        expect(bool(over.a_side_busy)).to_be_true()

        over.c_side_done_time = now + 1.0
        expect(over.c_side_active).to_be_true()
        expect(over.c_side_busy).to_be_true()
        over.c_side_done_time = now - 1.0
        over.c_side_queue = {(1, 2)}
        expect(over.c_side_active).to_be_false()
        expect(bool(over.c_side_busy)).to_be_true()


RULE_CASES = [
    ("set_pulse_on_hit_rule", 2, "pulse_on_hit"),
    ("set_pulse_on_hit_and_release_rule", 2, "pulse_on_hit_and_release"),
    ("set_pulse_on_hit_and_enable_and_release_rule", 2, "pulse_hold_release"),
    ("set_pulse_on_hit_and_release_and_disable_rule", 3, "pulse_disable"),
    ("set_pulse_on_hit_and_enable_and_release_and_disable_rule", 3, "pulse_hold_disable"),
    ("clear_hw_rule", 2, "clear"),
]


def describe_rules_through_the_overlay():
    @pytest.mark.parametrize(("method", "n"), [(m, n) for m, n, _ in RULE_CASES])
    def it_refuses_rules_on_a_c_switched_drivers(make, method, n):
        rig = make()
        drv = SimpleNamespace(hw_driver=rig.coils["c_outhole"].hw_driver)
        args = [1, 2, 3][: n - 1] + [drv]
        with pytest.raises(ConfigError, match="A/C-switched coils"):
            getattr(rig.overlay, method)(*args)

    @pytest.mark.parametrize(("method", "n", "recorded"), RULE_CASES)
    def it_passes_rules_on_plain_drivers_to_fast(make, method, n, recorded):
        rig = make()
        drv = SimpleNamespace(hw_driver=rig.coils["c_pop"].hw_driver)
        args = [1, 2, 3][: n - 1] + [drv]
        getattr(rig.overlay, method)(*args)
        expected_args = args + [None] if n == 3 else args
        expect(rig.underlying.rules).to_equal([(recorded, tuple(expected_args))])


def describe_ac_relay_switching_on_time():
    def it_prefers_a_at_rest_and_switches_to_c_for_a_c_pulse_then_back(make):
        rig = make({"ac_relay_delay_ms": 75, "ac_relay_debounce_ms": 20})
        over = rig.overlay
        expect(over.a_side_enabled).to_be_true()

        rig.coils["c_outhole"].pulse()  # A side: runs right away
        expect(rig.drv("c01").names()).to_equal(["pulse"])

        rig.coils["f_loop"].pulse()  # C side: queued while A is busy
        expect(rig.drv("c09").names()).to_equal([])
        expect(rig.relay_names()).to_equal([])

        rig.advance(0.075)  # past A's 50 ms pulse, into C relay enable
        expect(rig.relay_names()).to_equal(["enable"])
        expect(over.ac_relay_in_transition).to_be_true()
        expect(over.a_side_enabled).to_be_false()
        expect(over.c_side_enabled).to_be_false()
        expect(rig.drv("c09").names()).to_equal([])  # not pulsed until relay settles

        rig.advance(0.08)  # past the 75 ms relay delay
        expect(over.ac_relay_in_transition).to_be_false()
        expect(over.c_side_enabled).to_be_true()
        expect(rig.drv("c09").names()).to_equal(["pulse"])

        rig.advance(0.3)  # past C pulse + debounce and relay back to A
        expect(over.c_side_enabled).to_be_false()
        expect(over.a_side_enabled).to_be_true()
        expect(rig.relay_names()).to_equal(["enable", "disable"])

    def it_uses_pulse_return_value_in_a_side_busy_time(make):
        rig = make({"ac_relay_debounce_ms": 0})
        rig.drv("c01").pulse_return = 20  # extra 20 ms from the driver
        rig.coils["c_outhole"].pulse()
        expect(rig.overlay.a_side_done_time).to_be_greater_than(0.06)

    def it_a_coil_hits_while_c_is_active_drops_c_holds_and_switches_to_a(make):
        rig = make({"ac_relay_delay_ms": 40, "ac_relay_debounce_ms": 0})
        rig.coils["f_saucer"].enable()  # C side, held on
        rig.advance(0.2)
        expect(rig.overlay.c_side_enabled).to_be_true()
        f_c_drv = rig.drv("c10")
        expect(f_c_drv.names()).to_contain("enable")
        expect(len(rig.overlay.drivers_holding_c_side)).to_equal(1)

        rig.coils["c_outhole"].pulse()  # A side wanted: C's hold is cut and relay flips
        expect(rig.overlay.drivers_holding_c_side).to_equal(set())
        expect(f_c_drv.names()[-1]).to_equal("disable")
        rig.advance(0.1)
        expect(rig.overlay.a_side_enabled).to_be_true()
        expect(rig.drv("c01").names()).to_equal(["pulse"])

    def it_c_side_requests_drop_held_a_drivers_when_enabling_c_directly(make):
        rig = make({"ac_relay_delay_ms": 40})
        over = rig.overlay
        rig.drv("c01").enable(PulseSettings(1.0, 50), SimpleNamespace(power=0.5))
        over.drivers_holding_a_side.add(rig.drv("c01"))
        expect(over.a_side_active).to_be_true()
        over._enable_c_side()  # C not enabled, prefer A, a_side_active → cuts A holds
        expect(over.drivers_holding_a_side).to_equal(set())
        expect(over.ac_relay_in_transition).to_be_true()

    def it_handles_holds_releases_and_timed_enables_on_both_sides(make):
        rig = make({"ac_relay_delay_ms": 30, "ac_relay_debounce_ms": 0})
        over = rig.overlay

        rig.coils["c_pop"].pulse()  # plain driver on A? c_pop is c26 (non-switched)
        expect(rig.drv("c26").names()).to_equal(["pulse"])

        # Enable a C coil to hold it (covers hold+enable branch on C)
        rig.coils["f_saucer"].enable()
        rig.advance(0.2)
        expect(len(over.drivers_holding_c_side)).to_equal(1)

        # While held on C, tick prefers A but cannot switch away (c_side_active)
        over.tick()
        expect(over.c_side_enabled).to_be_true()

        # Timed enable on C and on A
        rig.coils["f_saucer"].timed_enable(120, hold_power=0.5, pulse_ms=30)
        rig.drv("c10").timed_return = 10
        rig.coils["f_saucer"].timed_enable(120, hold_power=0.5, pulse_ms=30)
        rig.advance(0.05)
        expect("timed_enable" in rig.drv("c10").names()).to_be_true()

        # Disable C coil (removes from holding); disable twice (discard of missing key)
        rig.coils["f_saucer"].disable()
        rig.coils["f_saucer"].disable()
        expect(over.drivers_holding_c_side).to_equal(set())
        expect(rig.drv("c10").names().count("disable")).to_be_greater_than(1)

        # A-side timed enable, hold and release on A via a new A coil with hold power
        a_hold = _coil(rig.overlay, "c_a_hold", "c03a", hold=0.6)
        rig.coils["c_a_hold"] = a_hold
        a_hold.enable()
        rig.advance(0.05)  # let the relay finish switching from C to A
        expect(len(over.drivers_holding_a_side)).to_equal(1)
        a_hold.timed_enable(80, hold_power=0.5, pulse_ms=20)
        expect("timed_enable" in rig.drv("c03").names()).to_be_true()
        a_hold.disable()
        expect(over.drivers_holding_a_side).to_equal(set())


def describe_relay_switch_feedback():
    def it_waits_for_the_relay_switch_instead_of_a_timer_when_switch_configured(make):
        rig = make(
            {"ac_relay_switch": "s_ac_relay", "ac_relay_delay_ms": 75},
            with_switch=True,
            with_relay_method=True,
        )
        over = rig.overlay
        expect(over.a_side_enabled).to_be_true()

        rig.coils["f_loop"].pulse()  # wants C: energizes relay, waits on switch s_ac_relay
        expect(rig.relay_names()).to_equal(["enable"])
        expect(over.ac_relay_in_transition).to_be_true()
        rig.advance(0.5)  # way past 75 ms: still in transition because switch hasn't reported
        expect(over.ac_relay_in_transition).to_be_true()
        expect(rig.drv("c09").names()).to_equal([])

        rig.set_switch("s_ac_relay", 1)  # relay reports closed (C side live)
        expect(over.ac_relay_in_transition).to_be_false()
        expect(bool(over.c_side_enabled)).to_be_true()
        expect(rig.drv("c09").names()).to_equal(["pulse"])

        rig.post("prefer_a_side")  # prefer A side again
        rig.advance(0.2)
        expect(rig.relay_names()).to_equal(["enable", "disable"])
        expect(over.ac_relay_in_transition).to_be_true()
        rig.set_switch("s_ac_relay", 0)  # relay reports open (A side live)
        expect(over.ac_relay_in_transition).to_be_false()
        expect(over.a_side_enabled).to_be_true()

    def it_returns_to_preferred_side_when_relay_reports_with_empty_queue(make):
        # Prefer C, no relay switch: after switching to C with nothing queued it stays on C;
        # with prefer A and empty queue at relay-on callback it goes straight back to A.
        rig = make(
            {"prefer_a_side_event": "pa", "prefer_c_side_event": "pc", "ac_relay_delay_ms": 20}
        )
        over = rig.overlay
        rig.post("pc")
        expect(over.prefer_a_side).to_be_false()
        rig.advance(0.1)
        expect(over.c_side_enabled).to_be_true()

        # Prefer A with nothing on A: relay disables to A, and its callback sees prefer A
        rig.post("pa")
        expect(over.prefer_a_side).to_be_true()
        rig.advance(0.1)
        expect(over.a_side_enabled).to_be_true()

        # Force _on_c_side_enabled with prefer_a_side True and empty c_side_queue → _enable_a_side
        over.ac_relay_in_transition = True
        over._a_side_enabled = True
        over.c_side_queue.clear()
        over._on_c_side_enabled()
        expect(over.prefer_a_side).to_be_true()


def describe_prefer_c_policies_and_queues():
    def it_prefers_c_in_game_and_drops_c_flashers_when_a_is_queued_and_queue_c_is_false(make):
        rig = make({"will_queue_c_side_while_preferred": False, "ac_relay_delay_ms": 30})
        over = rig.overlay
        over.prefer_a_side = False  # C side preferred

        # C side is not enabled yet: a C flasher request is dropped because not c_side_enabled
        over.driver_action(rig.drv("c09"), _action(), "C")
        expect(over.c_side_queue).to_equal(set())
        expect(over.a_side_queue).to_equal(set())

        # Queue an A request (held in transition); a C flasher while A is queued is dropped
        over.ac_relay_in_transition = True
        over.driver_action(rig.drv("c01"), _action(), "A")
        expect(len(over.a_side_queue)).to_equal(1)
        over.driver_action(rig.drv("c09"), _action(), "C")
        expect(over.c_side_queue).to_equal(set())

    def it_queues_c_when_queue_c_true_and_keeps_c_queue_on_a_request(make):
        rig = make({"will_queue_c_side_while_preferred": True, "ac_relay_delay_ms": 30})
        over = rig.overlay
        over.prefer_a_side = False
        # Put C into transition so a C action queues without servicing immediately
        over.ac_relay_in_transition = True
        over._c_side_enabled = True
        over.driver_action(rig.drv("c09"), _action(), "C")
        expect(len(over.c_side_queue)).to_equal(1)

        # An A action when C is preferred, with will_queue=True, keeps the C queue
        over.driver_action(rig.drv("c01"), _action(), "A")
        expect(len(over.c_side_queue)).to_equal(1)
        expect(len(over.a_side_queue)).to_equal(1)

        # Now will_queue=False: an A action clears the C queue
        over.config = System11Config.from_yaml(
            {"ac_relay_driver": "c_ac_relay", "will_queue_c_side_while_preferred": False}
        )
        over.driver_action(rig.drv("c01"), _action(), "A")
        expect(over.c_side_queue).to_equal(set())

    def it_drops_c_flasher_when_c_not_enabled_and_c_side_is_busy_blocks_a(make):
        rig = make({"will_queue_c_side_while_preferred": True, "ac_relay_delay_ms": 30})
        over = rig.overlay
        over.prefer_a_side = False
        over.ac_relay_in_transition = True  # in transition → C queues without immediate service
        over.driver_action(rig.drv("c09"), _action(), "C")
        expect(len(over.c_side_queue)).to_equal(1)

        # A queued while in transition: not serviced until transition ends
        over.driver_action(rig.drv("c01"), _action(), "A")
        expect(len(over.a_side_queue)).to_equal(1)

        # C side is busy (holding): A does not service immediately once out of transition
        over.ac_relay_in_transition = False
        over._c_side_enabled = True
        over.drivers_holding_c_side.add(rig.drv("c09"))
        before = len(rig.drv("c01").calls)
        over.driver_action(rig.drv("c02"), _action(), "A")
        expect(len(rig.drv("c01").calls)).to_equal(before)

    def it_services_queued_a_and_c_in_tick_priority_order(make):
        over = make().overlay
        calls = []
        over._service_a_side = lambda: calls.append("a")
        over._service_c_side = lambda: calls.append("c")
        over._enable_a_side = lambda: calls.append("en_a")
        over._enable_c_side = lambda: calls.append("en_c")

        over.prefer_a_side = True
        over.a_side_queue = {(1, 2)}
        over.tick()
        expect(calls).to_equal(["a"])

        calls.clear()
        over.a_side_queue = set()
        over.c_side_queue = {(3, 4)}
        over.tick()
        expect(calls).to_equal(["c"])

        calls.clear()
        over.c_side_queue = set()
        over.relay_switch = None
        over._c_side_enabled = True
        over.c_side_done_time = 0
        over.tick()
        expect(calls).to_equal(["en_a"])

        # Both queues empty and C not enabled → nothing
        calls.clear()
        over._c_side_enabled = False
        over.tick()
        expect(calls).to_equal([])

        # Now prefer C (prefer_a_side = False)
        over.prefer_a_side = False
        over.c_side_queue = {(5, 6)}
        over.tick()
        expect(calls).to_equal(["c"])

        calls.clear()
        over.c_side_queue = set()
        over.a_side_queue = {(7, 8)}
        over.tick()
        expect(calls).to_equal(["a"])

        calls.clear()
        over.a_side_queue = set()
        over._a_side_enabled = True
        over.a_side_done_time = 0
        over.tick()
        expect(calls).to_equal(["en_c"])

        calls.clear()
        over._a_side_enabled = False
        over.tick()
        expect(calls).to_equal([])

    def it_services_a_when_a_side_is_enabled_and_has_queue_on_a_call(make):
        over = make().overlay
        over.prefer_a_side = False
        over._a_side_enabled = True
        over.a_side_queue = {(1, 2)}
        called = []
        over._service_a_side = lambda: called.append(1)
        over._enable_a_side()
        expect(called).to_equal([1])


def _action():
    from vukery.platforms.system11 import DriverAction

    return DriverAction(PulseSettings(1.0, 30), None)


def describe_on_callbacks_and_teardown():
    def it_on_a_side_enabled_with_prefer_c_and_empty_queue_returns_to_c(make):
        over = make({"ac_relay_delay_ms": 20}).overlay
        over.prefer_a_side = False
        over._a_side_enabled = False
        over.ac_relay_in_transition = True
        over.a_side_queue.clear()
        over._on_a_side_enabled()
        # Since C isn't enabled and C has no queue, it switches back toward C (enable_ac_relay)
        expect(over.ac_relay_in_transition).to_be_true()

    def it_on_a_side_enabled_with_prefer_c_and_a_queue_stays_on_a_and_services(make):
        rig = make({"ac_relay_delay_ms": 20})
        over = rig.overlay
        over.prefer_a_side = False
        rig.coils["c_outhole"].pulse()  # queues/runs on A
        # put something directly in queue to be serviced on callback
        over.a_side_queue = {(rig.drv("c01"), _action())}
        over._on_a_side_enabled()
        expect(over.a_side_enabled).to_be_true()

    def it_enable_c_side_when_c_preferred_with_c_queue_services_it(make):
        over = make().overlay
        over.prefer_a_side = False
        over._c_side_enabled = True
        called = []
        over._service_c_side = lambda: called.append(1)
        over.c_side_queue = {(1, 2)}
        over._enable_c_side()
        expect(called).to_equal([1])

    def it_stop_cancels_ticks_and_handlers_and_double_stop_is_safe(make):
        rig = make(
            {
                "ac_relay_switch": None,
                "prefer_c_side_event": "prefer_c_side",
                "prefer_a_side_event": "prefer_a_side",
            }
        )
        over = rig.overlay
        rig.post("prefer_c_side")
        expect(over.prefer_a_side).to_be_false()

        over.stop()
        over.stop()  # second stop is a no-op (tick_timer and events already None)
        rig.post("prefer_a_side")
        expect(over.prefer_a_side).to_be_false()  # handler removed

        # Direct callback kwargs (MPF handlers accept **kwargs)
        over._prefer_a_side(extra=1)
        expect(over.prefer_a_side).to_be_true()
        over._prefer_c_side(extra=1)
        expect(over.prefer_a_side).to_be_false()

    def it_uses_game_will_start_and_game_ended_by_default_like_mpf(make):
        over = make({"ac_relay_delay_ms": 20}).overlay
        over.prefer_a_side = True
        over.events.post("game_will_start")
        over.host.clock.advance(0)
        expect(over.prefer_a_side).to_be_false()
        over.events.post("game_ended")
        over.host.clock.advance(0)
        expect(over.prefer_a_side).to_be_true()

    def it_system11_driver_methods_delegate_with_correct_settings(make):
        rig = make()
        d = rig.coils["c_outhole"].hw_driver
        expect(isinstance(d, System11Driver)).to_be_true()
        # Disabling without prior enable runs the disable branch cleanly
        d.disable()
        expect(rig.drv("c01").names()).to_contain("disable")
        p = PulseSettings(1.0, 40)
        d.pulse(p)
        expect(rig.drv("c01").names()[-1]).to_equal("pulse")

    def it_covers_remaining_guard_branches_of_side_switching(make):
        over = make({"will_queue_c_side_while_preferred": True}).overlay

        # prefer A, side A queued while relay in transition: no immediate service
        over.ac_relay_in_transition = True
        over.a_side_queue.clear()
        over.driver_action(rig_d(over, "c01"), _action(), "A")
        expect(len(over.a_side_queue)).to_equal(1)

        # prefer C, queue_c True, out of transition, C enabled: services C right away
        over.ac_relay_in_transition = False
        over.prefer_a_side = False
        over._c_side_enabled = True
        serviced = []
        over._service_c_side = lambda: serviced.append(1)
        over.driver_action(rig_d(over, "c09"), _action(), "C")
        expect(serviced).to_equal([1])

        # _disable_ac_relay with will_queue=False clears C queue
        over.config = System11Config.from_yaml(
            {"ac_relay_driver": "c_ac_relay", "will_queue_c_side_while_preferred": False}
        )
        over.c_side_queue = {(1, 2)}
        over._disable_ac_relay()
        expect(over.c_side_queue).to_equal(set())

        # prefer A, both sides off and inactive: _enable_a_side calls _on_a_side_enabled
        over.prefer_a_side = True
        over.ac_relay_in_transition = False
        over._a_side_enabled = False
        over._c_side_enabled = False
        over.a_side_queue.clear()
        over.c_side_done_time = 0
        over.debounce_secs = 0
        over.a_side_done_time = 0
        over.host.clock.advance(0)
        called = []
        over._on_a_side_enabled = lambda: called.append("a_on")
        over._enable_a_side()
        expect(called).to_equal(["a_on"])

        # prefer C, A enabled but no A queue and C busy: _enable_a_side's elif is False
        over.prefer_a_side = False
        over.ac_relay_in_transition = False
        over._a_side_enabled = True
        over._c_side_enabled = True
        over.c_side_queue = {(1, 2)}
        over.a_side_queue.clear()
        over._enable_a_side()

        # prefer A, relay in transition: _enable_c_side_when_a_preferred early return
        over.prefer_a_side = True
        over.ac_relay_in_transition = True
        over._c_side_enabled = False
        over._enable_c_side()

        # prefer A, neither side enabled, C queue non-empty: _enable_c_side else branch
        over.ac_relay_in_transition = False
        over._c_side_enabled = False
        over._a_side_enabled = False
        over.c_side_done_time = 0
        over.a_side_done_time = 0
        over.c_side_queue = {(rig_d(over, "c09"), _action())}
        over._enable_c_side()
        expect(over._c_side_enabled).to_be_true()

        # _disable_all_* when not active is a no-op (False branch)
        over.drivers_holding_c_side = set()
        over.drivers_holding_a_side = set()
        over.c_side_done_time = 0
        over.a_side_done_time = 0
        over.debounce_secs = 0
        over.host.clock.advance(0)
        over._disable_all_c_side_drivers()
        over._disable_all_a_side_drivers()

        # prefer C, A not enabled and C not busy: _enable_a_side switches relay off
        over.prefer_a_side = False
        over.ac_relay_in_transition = False
        over._a_side_enabled = False
        over.c_side_queue = set()
        over.c_side_done_time = 0
        over._enable_a_side()
        expect(over.ac_relay_in_transition).to_be_true()

def rig_d(over, base):
    return over.drivers.get(base) or next(iter(over.platform.by_number.values()))
