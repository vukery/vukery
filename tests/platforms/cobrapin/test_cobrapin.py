"""The CobraPin platform, against mock boards that answer as Grand Prix's do.

The coil, rule and light messages are the ones MPF's own tests expect
(tests/mpf_ported/cobrapin/test_OPP.py), moved to these boards' addresses.
"""

import logging

import pytest

from tests.platforms.cobrapin.rig import COBRAPIN, GRAND_PRIX, CobraPinRig
from vukery.core.errors import ConfigError, HardwareError
from vukery.platforms.cobrapin import cobrapin
from vukery.platforms.interfaces import SerialPortInfo
from vukery.testing import expect

ALL_OFF = "20 07 00 00 00 ff"     # the CobraPin's eight coils


@pytest.fixture
def rigs():
    """Makes rigs, and stops them after the spec."""
    made: list[CobraPinRig] = []

    def make(*args, start=True, **kwargs) -> CobraPinRig:
        rig = CobraPinRig(*args, **kwargs)
        made.append(rig)
        if start:
            rig.start()
        return rig

    yield make
    for rig in made:
        rig.stop()


def describe_connecting():
    def it_finds_every_board_and_what_it_has(rigs):
        info = rigs(GRAND_PRIX).platform.get_info_string()
        expect(info).to_contain("Chain 0: legacy (legacy OPP)")
        expect(info).to_contain("Board 3: firmware 0.3.0.1")
        expect(info).to_contain("Chain 1: cobra\n  Board 0: firmware 3.0.0.0")
        expect(info).to_contain("coils: 0, 1, 2, 3, 4, 5, 6, 7\n    lamps: none\n    LEDs: yes")

    def it_asks_again_after_a_garbled_answer(rigs):
        rig = rigs(start=False)
        rig.cobra.garble = 1
        rig.start()
        expect(rig.platform.get_info_string()).to_contain("firmware 3.0.0.0")

    def it_says_when_nothing_answers(rigs, monkeypatch):
        monkeypatch.setattr("vukery.platforms.cobrapin.chain.REPLY_SECONDS", 0.01)
        rig = rigs(start=False)
        rig.cobra.silent = True
        with pytest.raises(HardwareError, match="no answer"):
            rig.start()

    def it_takes_in_every_kind_of_wing(rigs, caplog):
        rig = rigs(start=False)
        rig.cobra.wings = [bytes.fromhex("0d020306")]       # coils, inputs, lamps, LEDs

        with caplog.at_level(logging.WARNING):
            rig.start()

        info = rig.platform.get_info_string()
        expect(info).to_contain("LEDs: yes")
        expect(info).not_to_contain("lamps: none")

    def it_says_which_wings_it_cant_use(rigs, caplog):
        rig = rigs(start=False)
        rig.cobra.wings = [bytes.fromhex("01040b00")]       # a switch matrix, a lamp matrix

        with caplog.at_level(logging.WARNING):
            rig.start()

        expect(caplog.text).to_contain("has a switch matrix, which isn't supported")
        expect(caplog.text).to_contain("has a lamp matrix, which isn't supported")

    def it_refuses_firmware_too_old(rigs):
        rig = rigs(start=False)
        rig.cobra.firmware = [bytes.fromhex("00010000")]

        with pytest.raises(HardwareError, match="is older than"):
            rig.start()

    def it_stops_the_machine_when_a_port_cant_be_written(rigs):
        rig = rigs()

        def unplugged(data):
            raise OSError("Input/output error")

        rig.cobra.write = unplugged
        next(iter(rig.platform.chains.values())).send(bytes((0xFF,)))

        expect(rig.host.stopped).to_contain("Input/output error")

    def it_stops_the_machine_when_a_port_cant_be_read(rigs):
        rig = rigs()

        def unplugged(count):
            raise OSError("device disconnected")

        rig.cobra.read = unplugged
        rig.cobra.queue.append(b"")
        rig.settle()

        expect(rig.host.stopped).to_contain("device disconnected")

    def it_says_when_a_port_cant_be_opened(rigs):
        with pytest.raises(HardwareError, match="can't open the port"):
            rigs({"ports": "missing"})

    def describe_port_auto():
        AUTO = {"chains": {"0": {"port": "auto", "is_opp": True}, "1": "auto"}}
        COBRA = SerialPortInfo("cobra", 0x0483, 0x5740)
        LEGACY = SerialPortInfo("legacy", 0x04B4, 0x0002)
        OTHER = SerialPortInfo("display", 0x2341, 0x0043)

        def it_finds_each_kind_of_board_by_its_usb_id(rigs):
            rig = rigs(AUTO, start=False)
            rig.host.serial_ports = [OTHER, COBRA, LEGACY]
            rig.start()
            info = rig.platform.get_info_string()
            expect(info).to_contain("Chain 0: legacy (legacy OPP)")
            expect(info).to_contain("Chain 1: cobra")

        def it_leaves_out_ports_other_chains_name(rigs):
            rig = rigs({"chains": {"0": "other_cobra", "1": "auto"}}, start=False)
            rig.host.boards["other_cobra"] = rig.cobra
            rig.host.serial_ports = [SerialPortInfo("other_cobra", 0x0483, 0x5740), COBRA]
            rig.start()
            expect(rig.platform.get_info_string()).to_contain("Chain 1: cobra")

        def it_says_when_there_is_none(rigs):
            with pytest.raises(HardwareError, match="found no CobraPin board"):
                rigs({"ports": "auto"})

        def it_says_when_the_thermometer_driver_has_the_legacy_boards(rigs):
            chains = {"0": {"port": "auto", "is_opp": True}, "1": "cobra"}
            rig = rigs({"chains": chains}, start=False)
            rig.host.serial_ports = [COBRA]
            rig.host.drivers[0x04B4, 0x0002] = {"cytherm"}
            with pytest.raises(HardwareError, match="cytherm driver .* has it"):
                rig.start()

        def it_says_when_there_are_several(rigs):
            rig = rigs({"ports": "auto"}, start=False)
            rig.host.serial_ports = [COBRA, SerialPortInfo("cobra2", 0x0483, 0x5740)]
            with pytest.raises(HardwareError, match="several of this kind \\(cobra, cobra2\\)"):
                rig.start()

    def describe_legacy_boards():
        def it_refuses_them_until_the_config_says_opp(rigs):
            with pytest.raises(HardwareError, match="set opp: true on chain 0"):
                rigs({"ports": "legacy"})

        def it_refuses_a_chain_of_mixed_firmware(rigs):
            rig = rigs(GRAND_PRIX, start=False)
            rig.legacy.firmware[2] = bytes.fromhex("00020000")
            with pytest.raises(HardwareError, match="different firmware"):
                rig.start()


def describe_switches():
    SWITCHES = {
        "s_open": {"number": "0-0-16"},
        "s_closed": {"number": "0-0-17"},
        "s_nc": {"number": "0-0-18", "type": "NC"},
    }

    @pytest.fixture
    def rig(rigs):
        rig = rigs(switches=SWITCHES, start=False)
        rig.cobra.close_switch(0, 17)
        rig.start()
        return rig

    def it_reads_them_at_startup(rig):
        expect(rig.host.switch_states).to_equal({"s_open": 0, "s_closed": 1, "s_nc": 1})

    def it_reports_changes(rig):
        rig.cobra.close_switch(0, 16)
        rig.cobra.open_switch(0, 17)
        rig.cobra.close_switch(0, 18)
        rig.settle()
        expect(rig.host.switch_events).to_equal([("s_open", 1), ("s_closed", 0), ("s_nc", 0)])

    def it_carries_on_after_a_garbled_answer(rig):
        rig.cobra.garble = 1
        rig.cobra.close_switch(0, 16)
        rig.settle(0.3)
        expect(rig.host.switch_events).to_equal([("s_open", 1)])
        expect(rig.host.stopped).to_be_none()

    # Reading a board's inputs empties them: asked twice at once, it answers all zeros.
    def it_doesnt_believe_every_switch_closed_until_it_hears_it_twice(rig):
        rig.cobra.blanks = 1
        rig.settle()
        expect(rig.host.switch_events).to_equal([])

        rig.cobra.blanks = 10
        rig.settle()
        expect(rig.host.switch_events[0]).to_equal(("s_open", 1))

    def it_tells_the_chains_apart(rigs):
        rig = rigs(
            GRAND_PRIX,
            switches={"s_legacy": {"number": "0-1-24"}, "s_cobra": {"number": "1-0-24"}},
        )
        rig.legacy.close_switch(1, 24)
        rig.settle()
        expect(rig.host.switch_events).to_equal([("s_legacy", 1)])

    def it_stops_the_machine_when_the_boards_go_quiet(rig, monkeypatch):
        monkeypatch.setattr("vukery.platforms.cobrapin.chain.SILENT_SECONDS", 0.2)
        rig.cobra.silent = True
        rig.settle(0.5)
        expect(rig.host.stopped).to_contain("haven't answered")

    def it_says_nothing_when_every_board_answers_as_time_runs_out(rig, monkeypatch, caplog):
        async def late(waiting, timeout):   # a busy loop: the answers and the timeout at once
            await waiting
            raise TimeoutError

        monkeypatch.setattr("vukery.platforms.cobrapin.chain.asyncio.wait_for", late)
        rig.settle(0.3)

        expect(caplog.text).not_to_contain("No answer")
        expect(rig.host.stopped).to_be_none()

    @pytest.mark.parametrize(
        ("number", "message"),
        [
            ("0-0-0", "board 0 has no input 0"),
            ("0-4-1", "no board 4 on chain 0"),
            ("2-0-16", "no chain '2'"),
            ("0-0-x", "expected chain-board-number"),
        ],
    )
    def it_refuses_a_number_that_isnt_there(rigs, number, message):
        with pytest.raises(ConfigError, match=message):
            rigs(switches={"s": {"number": number}})

    def it_needs_the_chain_when_there_are_several(rigs):
        with pytest.raises(ConfigError, match="with several chains"):
            rigs(GRAND_PRIX, switches={"s": {"number": "0-24"}})

    def it_takes_a_number_without_its_chain_or_board_when_theres_one(rigs):
        rig = rigs(switches={"s_short": {"number": "24"}})
        expect(rig.host.switch_states).to_contain("s_short")

    def it_has_no_platform_settings(rigs):
        switch = {"number": "0-0-24", "platform_settings": {"debounce": "quick"}}
        with pytest.raises(ConfigError, match="CobraPin has no platform_settings"):
            rigs(switches={"s": switch})


def describe_coils():
    COILS = {
        "c_pulse": {"number": "0-0-4", "default_pulse_ms": 23},
        "c_hold": {"number": "0-0-5", "default_pulse_ms": 10, "default_hold_power": 0.375},
        "c_full": {"number": "0-0-6", "default_pulse_ms": 23, "can_enable": True},
    }

    @pytest.fixture
    def rig(rigs):
        rig = rigs(coils=COILS)
        rig.told(rig.cobra)
        return rig

    def it_sets_them_up_at_startup(rigs):
        told = rigs(coils=COILS).cobra.heard
        expect(told).to_contain("20 14 04 02 17 00")      # a pulse only
        expect(told).to_contain("20 14 05 00 0a 06")      # 6/16 hold
        expect(told).to_contain("20 1b 1f 04")            # full pulse power

    @pytest.mark.parametrize(
        ("coil", "message"),
        [
            ({"platform_settings": {"hold_ms": 5}}, "unknown platform_settings: hold_ms"),
            ({"platform_settings": {"recycle_factor": 9}}, "recycle_factor can be 1 to"),
            ({"default_timed_enable_ms": 500}, "CobraPin boards have no timed enable"),
        ],
    )
    def it_refuses_what_the_boards_cant_do(rigs, coil, message):
        with pytest.raises(ConfigError, match=message):
            rigs(coils={"c_x": {"number": "0-0-4", "default_pulse_ms": 23, **coil}})

    def it_pulses(rig):
        rig.coils["c_pulse"].pulse()
        expect(rig.told(rig.cobra)).to_equal(["20 07 00 10 00 10"])

    def it_pulses_for_another_time(rig):
        rig.coils["c_pulse"].pulse(50)
        expect(rig.told(rig.cobra)).to_equal(["20 14 04 02 32 00", "20 07 00 10 00 10"])

    def it_pulses_at_less_power(rigs):
        rig = rigs(
            coils={
                "c_soft": {
                    "number": "0-0-4",
                    "default_pulse_ms": 23,
                    "default_pulse_power": 0.5,
                }
            }
        )
        expect(rig.cobra.heard).to_contain("20 1b 0f 04")

    def it_holds_and_lets_go(rig):
        rig.coils["c_hold"].enable()
        rig.coils["c_hold"].disable()
        expect(rig.told(rig.cobra)).to_equal(["20 07 00 20 00 20", "20 07 00 00 00 20"])

    def it_refuses_a_coil_that_isnt_there(rigs):
        with pytest.raises(ConfigError, match="board 0 has no coil 9"):
            rigs(coils={"c": {"number": "0-0-9"}})

    def it_refuses_less_pulse_power_on_legacy_boards(rigs):
        with pytest.raises(ConfigError, match="always pulses at full power"):
            rigs(GRAND_PRIX, coils={"c": {"number": "0-1-0", "default_pulse_power": 0.5}})


def describe_safety():
    @pytest.fixture
    def rig(rigs):
        return rigs(
            switches={"s_own": {"number": "0-0-8"}},
            coils={"c_own": {"number": "0-0-4", "default_pulse_ms": 23}},
        )

    def it_turns_every_coil_off_first(rig):
        expect(rig.cobra.heard[0]).to_equal(ALL_OFF)

    def it_clears_the_rules_the_boards_still_have(rig):
        told = rig.cobra.heard
        expect(told).to_contain("20 17 08 84")            # input 8 no longer fires coil 4
        expect(told).to_contain("20 17 1f 87")
        # a coil the config doesn't name is blanked: no rule from the input next to it either
        expect(told).to_contain("20 14 07 00 00 00")

    def it_turns_coils_and_rules_off_as_it_stops(rig):
        rig.platform.set_pulse_on_hit_rule(rig.switches["s_own"], rig.driver("c_own"))
        rig.told(rig.cobra)
        rig.stop()
        told = rig.told(rig.cobra)
        expect(told[0]).to_equal("20 17 08 84")
        expect(told[-1]).to_equal(ALL_OFF)


def describe_rules():
    SWITCHES = {
        "s_own": {"number": "0-0-8"},
        "s_other": {"number": "0-0-16"},
        "s_nc": {"number": "0-0-17", "type": "NC"},
    }
    COILS = {
        "c_sling": {"number": "0-0-4", "default_pulse_ms": 23},
        "c_flipper": {"number": "0-0-5", "default_pulse_ms": 10, "default_hold_power": 0.375},
    }

    @pytest.fixture
    def rig(rigs):
        rig = rigs(switches=SWITCHES, coils=COILS)
        rig.told(rig.cobra)
        return rig

    def it_pulses_on_a_hit(rig):
        coil = rig.driver("c_sling", recycle=True)
        rig.platform.set_pulse_on_hit_rule(rig.switches["s_own"], coil)
        expect(rig.told(rig.cobra)).to_equal(["20 14 04 03 17 20", "20 17 08 04"])

        rig.platform.clear_hw_rule(rig.switches["s_own"], coil)
        # it isn't set up again: if it's firing, the board would leave it on
        expect(rig.told(rig.cobra)).to_equal(["20 17 08 84", "20 07 00 00 00 10"])

    def it_holds_a_flipper_until_the_button_opens(rig):
        coil = rig.driver("c_flipper", hold=True)
        rig.platform.set_pulse_on_hit_and_enable_and_release_rule(rig.switches["s_other"], coil)
        # off first: a kick still waiting in the board would hold it on
        expect(rig.told(rig.cobra)).to_equal(
            ["20 07 00 00 00 20", "20 14 05 20 0a 06", "20 17 10 05"]
        )

    def describe_its_report():
        def it_says_what_the_board_was_told_to_do_with_a_flipper(rig):
            coil = rig.driver("c_flipper", hold=True)
            rig.platform.set_pulse_on_hit_and_enable_and_release_rule(rig.switches["s_other"], coil)

            report = coil.hw_driver.report()

            expect(report).to_contain("c_flipper (0-0-5, CobraPin ")
            expect(report).to_contain("): input 16 fires it, 10 ms then hold 6/16, can cancel")
            expect(report).to_contain("; told 0.")

        def it_says_when_no_switch_fires_a_coil(rig):
            coil = rig.driver("c_sling")

            expect(coil.hw_driver.report()).to_contain(": no switch fires it")

    def describe_a_message_that_gets_lost():
        @pytest.fixture(autouse=True)
        def often(monkeypatch):
            monkeypatch.setattr(cobrapin, "REPEAT_SECONDS", 0.05)

        def it_says_which_switch_fires_the_coil_again_and_nothing_else(rig):
            coil = rig.driver("c_flipper", hold=True)
            button = rig.switches["s_other"]
            rig.platform.set_pulse_on_hit_and_enable_and_release_rule(button, coil)
            rig.told(rig.cobra)
            rig.settle(0.12)
            expect(set(rig.told(rig.cobra))).to_equal({"20 17 10 05"})

        def it_says_a_cleared_rule_is_gone_again(rig):
            coil = rig.driver("c_sling", recycle=True)
            rig.platform.set_pulse_on_hit_rule(rig.switches["s_own"], coil)
            rig.platform.clear_hw_rule(rig.switches["s_own"], coil)
            rig.told(rig.cobra)
            rig.settle(0.12)
            expect(set(rig.told(rig.cobra))).to_equal({"20 17 08 84"})

        def it_has_nothing_to_repeat_without_rules(rig):
            rig.settle(0.12)
            expect(rig.told(rig.cobra)).to_equal([])

    # A coil that's set up while it's on may stay on, so its rule waits for the pulse to end.
    def describe_firing_a_coil_that_has_a_rule_from_the_game():
        @pytest.fixture
        def sling(rig):
            coil = rig.driver("c_sling", recycle=True)
            rig.platform.set_pulse_on_hit_rule(rig.switches["s_own"], coil)
            rig.told(rig.cobra)
            return rig.coils["c_sling"]

        @pytest.fixture
        def flipper(rig):
            coil = rig.driver("c_flipper", hold=True)
            button = rig.switches["s_other"]
            rig.platform.set_pulse_on_hit_and_enable_and_release_rule(button, coil)
            rig.told(rig.cobra)
            return rig.coils["c_flipper"]

        def it_only_kicks_when_the_rule_is_the_same_pulse(rig, sling):
            sling.pulse()
            rig.settle()
            expect(rig.told(rig.cobra)).to_equal(["20 07 00 10 00 10"])

        def it_tells_the_board_about_a_stronger_pulse(rig, sling):     # 23 ms (0x17) to 26 (0x1a)
            sling.strength = "strong"
            sling.pulse()
            rig.settle(0.01)
            expect(rig.told(rig.cobra)).to_equal(["20 14 04 03 1a 00", "20 07 00 10 00 10"])

        def it_lets_another_pulse_finish_before_the_rule_comes_back(rig, sling):
            sling.pulse(50)
            rig.settle(0.04)
            expect(rig.told(rig.cobra)).to_equal(["20 14 04 03 32 00", "20 07 00 10 00 10"])
            rig.settle(0.06)
            expect(rig.told(rig.cobra)).to_equal(["20 14 04 03 17 20"])

        def it_pulses_a_flipper_without_the_flag_that_would_end_it_at_once(rig, flipper):
            flipper.pulse()
            expect(rig.told(rig.cobra)).to_equal(["20 14 05 02 0a 00", "20 07 00 20 00 20"])
            rig.settle()
            expect(rig.told(rig.cobra)).to_equal(["20 07 00 00 00 20", "20 14 05 20 0a 06"])

        def it_holds_until_the_game_lets_go(rig, flipper):
            flipper.enable()
            rig.settle()
            expect(rig.told(rig.cobra)).to_equal(
                ["20 07 00 00 00 20", "20 14 05 00 0a 06", "20 07 00 20 00 20"]
            )
            flipper.disable()
            expect(rig.told(rig.cobra)).to_equal(
                ["20 07 00 00 00 20", "20 07 00 00 00 20", "20 14 05 20 0a 06"]
            )

        def it_forgets_the_rule_if_its_cleared_meanwhile(rig, sling):
            sling.pulse(30)
            coil = rig.driver("c_sling", recycle=True)
            rig.platform.clear_hw_rule(rig.switches["s_own"], coil)
            rig.told(rig.cobra)
            rig.settle()
            expect(rig.told(rig.cobra)).to_equal([])

    def it_lets_two_switches_fire_one_coil(rig):
        coil = rig.driver("c_sling", recycle=True)
        rig.platform.set_pulse_on_hit_rule(rig.switches["s_own"], coil)
        rig.platform.set_pulse_on_hit_rule(rig.switches["s_other"], coil)
        rig.told(rig.cobra)
        rig.platform.clear_hw_rule(rig.switches["s_own"], coil)
        expect(rig.told(rig.cobra)).to_equal(["20 17 08 84"])

    def it_refuses_an_nc_switch(rig):
        with pytest.raises(ConfigError, match="an NC switch can't fire a coil"):
            rig.platform.set_pulse_on_hit_rule(rig.switches["s_nc"], rig.driver("c_sling"))

    def it_refuses_a_switch_on_another_board(rigs):
        rig = rigs(
            GRAND_PRIX,
            switches={"s": {"number": "1-0-16"}},
            coils={"c": {"number": "0-1-0"}},
        )
        with pytest.raises(ConfigError, match="must be on the same board"):
            rig.platform.set_pulse_on_hit_rule(rig.switches["s"], rig.driver("c"))

    def it_refuses_an_eos_switch(rig):
        button, eos = rig.switches["s_other"], rig.switches["s_own"]
        with pytest.raises(ConfigError, match="EOS"):
            rig.platform.set_pulse_on_hit_and_release_and_disable_rule(
                button,
                eos,
                rig.driver("c_flipper"),
            )


def describe_leds():
    @pytest.fixture
    def rig(rigs):
        rig = rigs(lights={"l_one": {"number": "0-0-0"}, "l_two": {"number": "0-0-1"}})
        rig.told(rig.cobra)
        return rig

    def it_starts_with_them_off(rigs):
        rig = rigs(lights={"l_one": {"number": "0-0-0"}})
        expect(rig.cobra.heard).to_contain("20 40 00 00 00 03 00 00 00 00 00")

    def it_sends_the_ones_next_to_each_other_together(rig):
        rig.lights["l_one"].off()
        rig.lights["l_two"].on()
        rig.settle()
        expect(rig.told(rig.cobra)).to_equal(["20 40 00 00 00 06 00 00 00 00 00 ff ff ff"])

    def it_lets_the_board_fade(rig):
        rig.lights["l_two"].color("wheat", fade_ms=2000)
        rig.settle()
        (told,) = rig.told(rig.cobra)
        expect(told).to_start_with("20 40 00 03 00 03 07")   # just under 2000 ms
        expect(told).to_end_with("f5 de b3")

    def it_says_nothing_when_nothing_changes(rig):
        rig.lights["l_one"].off()
        rig.settle()
        expect(rig.told(rig.cobra)).to_equal([])

    def it_says_their_colors_again(rig):              # the board may not have got them
        rig.lights["l_two"].on()
        rig.settle()
        rig.told(rig.cobra)
        rig.platform._repeat_lights()
        expect(rig.told(rig.cobra)).to_equal(["20 40 00 00 00 06 00 00 00 00 00 ff ff ff"])

    def it_leaves_a_fade_alone_when_it_says_them_again(rig):
        rig.lights["l_two"].color("wheat", fade_ms=2000)
        rig.settle()
        rig.told(rig.cobra)
        rig.platform._repeat_lights()
        expect(rig.told(rig.cobra)).to_equal(["20 40 00 00 00 03 00 00 00 00 00"])    # l_one's

    def it_refuses_one_on_a_board_without_leds(rigs):
        with pytest.raises(ConfigError, match="has no LED"):
            rigs(GRAND_PRIX, lights={"l": {"number": "0-0-0"}})

    def describe_its_log():
        def it_says_light_changes_need_naming_when_logging_at_debug(rigs, caplog):
            _unnamed_lights()
            caplog.set_level("DEBUG", logger="vukery.cobrapin")
            rigs(GRAND_PRIX)

            expect(caplog.text).to_contain(
                "Light changes aren't logged, even at debug: to log them, set logging: "
                "components: cobrapin.0.lights: debug"
            )

        def it_says_nothing_about_them_below_debug(rigs, caplog):
            _unnamed_lights()
            caplog.set_level("INFO", logger="vukery.cobrapin")
            rigs(GRAND_PRIX)

            expect(caplog.text).not_to_contain("Light changes aren't logged")

        def it_keeps_quiet_about_light_changes_unless_theyre_named(rig, caplog):
            caplog.set_level("DEBUG", logger="vukery.cobrapin")
            rig.lights["l_two"].on()
            rig.settle()

            lights = [r for r in caplog.records if r.name.endswith(".lights")]
            expect(lights).to_equal([])

        def it_logs_a_change_under_the_chains_lights(rig, caplog):
            (chain,) = rig.platform.chains.values()
            caplog.set_level("DEBUG", logger=chain.lights_log.name)
            rig.lights["l_two"].on()
            rig.settle()

            lights = [r for r in caplog.records if r.name.endswith(".lights")]
            expect(len(lights)).to_equal(1)
            expect(lights[0].getMessage()).to_contain("20 40 00 03 00 03")

        def it_doesnt_log_saying_them_again_or_asking_for_the_inputs(rig, caplog):
            rig.lights["l_two"].on()
            rig.settle()
            caplog.set_level("DEBUG", logger="vukery.cobrapin")
            rig.platform._repeat_lights()
            rig.platform._repeat_mappings()
            rig.settle()

            told = [r for r in caplog.records if r.name.startswith("vukery.cobrapin")]
            expect(told).to_equal([])


def _unnamed_lights():
    """The chains' light loggers as a new run finds them: not named in the config."""
    for name, logger in logging.root.manager.loggerDict.items():
        if name.endswith(".lights") and isinstance(logger, logging.Logger):
            logger.setLevel(logging.NOTSET)


def describe_lamps():
    @pytest.fixture
    def rig(rigs):
        rig = rigs(
            GRAND_PRIX,
            lights={
                "l_one": {"number": "0-0-0", "subtype": "incand"},
                "l_two": {"number": "0-0-17", "subtype": "matrix"},
                "l_far": {"number": "0-3-8", "subtype": "incand"},
            },
        )
        rig.told(rig.legacy)
        return rig

    def it_turns_a_legacy_boards_lamps_on_together(rig):
        rig.lights["l_one"].on()
        rig.lights["l_two"].on()
        rig.settle()
        expect(rig.told(rig.legacy)).to_equal(["20 13 07 00 02 00 01"])

        rig.lights["l_one"].off()
        rig.lights["l_far"].on()
        rig.settle()
        expect(rig.told(rig.legacy)).to_equal(["20 13 07 00 02 00 00", "23 13 07 00 00 01 00"])

    def it_says_a_legacy_boards_lamps_again(rig):
        rig.lights["l_one"].on()
        rig.settle()
        rig.told(rig.legacy)
        rig.platform._repeat_lights()
        expect(rig.told(rig.legacy)).to_equal(["20 13 07 00 00 00 01", "23 13 07 00 00 00 00"])

    def it_keeps_one_on_until_its_fade_ends(rig):
        rig.lights["l_one"].on()
        rig.settle()
        rig.told(rig.legacy)
        rig.lights["l_one"].off(fade_ms=200)
        rig.settle()
        expect(rig.told(rig.legacy)).to_equal([])
        rig.settle(0.25)
        expect(rig.told(rig.legacy)).to_equal(["20 13 07 00 00 00 00"])

    def it_dims_them_on_newer_boards(rigs):
        rig = rigs(COBRAPIN, lights={"l": {"number": "0-0-19", "subtype": "incand"}}, start=False)
        rig.cobra.wings = [bytes.fromhex("08010302")]
        rig.start()
        rig.told(rig.cobra)
        rig.lights["l"].color((153, 153, 153))
        rig.settle()
        expect(rig.told(rig.cobra)).to_equal(["20 40 10 13 00 01 00 00 99"])

    def it_refuses_a_lamp_that_isnt_there(rigs):
        with pytest.raises(ConfigError, match="board 0 has no lamp 24"):
            rigs(GRAND_PRIX, lights={"l": {"number": "0-0-24", "subtype": "incand"}})
