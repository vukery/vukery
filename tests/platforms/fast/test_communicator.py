"""What a FAST board's serial connection does when things go wrong: a port that won't open, the
wrong processor on a port, bytes that aren't text (dropped), a port that closes. And what it logs
with the fast: debug setting."""

import logging

import pytest

from tests.mpf_ported.fast.mock_fast import MockFastRgb
from tests.platforms.fast.rig import FastRig
from tests.platforms.fast.test_nano import make_rig
from vukery.core.errors import HardwareError
from vukery.testing import expect


@pytest.fixture
def rig():
    rig = make_rig()
    rig.start()
    yield rig
    rig.stop()


def _net(rig):
    return rig.platform.serial_connections["net"]


def describe_a_fast_connection():
    def it_explains_a_port_that_wont_open():
        rig = FastRig("nano.yaml", boards={"com5": MockFastRgb(None)}, expected={})

        with pytest.raises(HardwareError, match="could not connect to any of its serial ports"):
            rig.start()

    def it_stops_the_machine_when_a_port_has_another_processor():
        rig = make_rig(id_response="ID:RGB FP-CPU-002-2  01.05")

        rig.start()
        rig.stop()

        expect(rig.host.stopped).to_equal("FAST Serial port mismatch")

    def it_drops_bytes_that_arent_text_and_keeps_reading(rig, caplog):
        read = []
        _net(rig)._received = read.append

        with caplog.at_level(logging.WARNING):
            _net(rig).parse_incoming_raw_bytes(b"\x82\x35\xffER:P\rXX:F\r")   # noise on a reply

        expect(caplog.text).to_contain("Interference / bad data received")
        expect(read).to_equal(["XX:F"])
        expect(rig.host.stopped).to_be_none()

    def it_ignores_them_while_clearing_the_boards_buffer(rig):
        _net(rig).ignore_decode_errors = True
        _net(rig).parse_incoming_raw_bytes(b"\xff\xfe\r")
        expect(rig.host.stopped).to_be_none()

    def it_skips_empty_lines(rig):
        _net(rig).parse_incoming_raw_bytes(b"\r\r")
        expect(rig.host.stopped).to_be_none()

    def it_logs_an_unexpected_xx(rig, caplog):
        with caplog.at_level(logging.WARNING):
            rig.boards["com6"].queue.append("XX:F")
            rig.settle()

        expect(caplog.text).to_contain("Received XX response:F")

    def it_stops_the_machine_when_the_port_closes(rig):
        _net(rig).serial.close()
        rig.settle()

        expect(rig.host.stopped).to_equal("Serial com6 closed.")

    def it_says_a_port_isnt_open_when_writing_to_none(rig, caplog):
        with caplog.at_level(logging.WARNING):
            serial = _net(rig).serial
            _net(rig).serial = None
            _net(rig).write_to_port(b"WD:1\r")
            _net(rig).serial = serial

        expect(caplog.text).to_contain("Serial connection is not open")

    def it_logs_every_message_both_ways_with_debug(rig, caplog):
        _net(rig).port_debug = True
        rig.expect("com6", {"TN:04,01": "TN:P"})

        with caplog.at_level(logging.INFO):
            rig.coils["c_test"].pulse()
            rig.settle()

        expect(caplog.text).to_contain(">>>> TN:04,01")
        expect(caplog.text).to_contain("<<<<")

    def it_logs_a_messages_readable_version_when_it_has_one(rig, caplog):
        _net(rig).port_debug = True
        rig.expect("com6", {"WD:3E8": "WD:P", "SA:": "SA:0E,00"})

        with caplog.at_level(logging.INFO):
            _net(rig).send_and_forget("WD:3E8", log_msg="the watchdog, for a second")
            _net(rig).send_bytes(b"SA:\r", "every switch")
            rig.settle()

        expect(caplog.text).to_contain(">>>> the watchdog, for a second")
        expect(caplog.text).to_contain(">>>> every switch")
