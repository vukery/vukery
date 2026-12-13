# Copied from the Mission Pinball Framework (MPF) 0.57.6:
# https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/platforms/opp/opp_rs232_intf.py
# Copyright (c) The Mission Pinball Framework team and other contributors.
# MIT License: see vukery/_mpf/NOTICE.
"""The serial protocol: commands, wing types, flags and the CRC.

It's the Open Pinball Project's, which CobraPin's firmware speaks too.

Changes from MPF: only what vukery sends or reads, as plain numbers, and ``message`` to build a
command with its CRC.
"""

COBRAPIN_USB_ID = (0x0483, 0x5740)     # (vendor, product): STMicro's own, for a virtual COM port
LEGACY_USB_ID = (0x04B4, 0x0002)
USB_IDS = {
    COBRAPIN_USB_ID: "CobraPin board",
    LEGACY_USB_ID: "legacy OPP board",
}

# --- commands: each message is a board's address, a command, its data and a CRC

GET_FIRMWARE = 0x02
FIRE_COILS = 0x07
READ_INPUTS = 0x08
GET_WINGS = 0x0D
SET_LAMPS = 0x13               # firmware before 2.1.0.0: every lamp of a board, on or off
LAMPS_ON_OFF = 0x07            # SET_LAMPS's only use here
CONFIGURE_COIL = 0x14
MAP_INPUT_TO_COIL = 0x17
SET_PULSE_POWER = 0x1B         # firmware 2.3.0.5 and later
FADE_LIGHTS = 0x40             # LEDs, and lamps from firmware 2.1.0.0

INVENTORY = 0xF0               # on its own, without an address or a CRC
END = 0xFF                     # ends a batch of messages, and gets the boards back in step

FIRST_BOARD = 0x20             # a chain's boards are 0x20, 0x21…
BOARD_MASK = 0xF0

# --- wings: what each of a board's four connectors is

WINGS = 4
COILS_AND_INPUTS = 0x01        # 4 coils, and 4 inputs of their own
INPUTS = 0x02
LAMPS = 0x03
LEDS = 0x06                    # WS2812s, on one of its pins; the rest are inputs
HIGH_SIDE_LAMPS = 0x07
LEDS_AND_COILS = 0x08
COILS = 0x0D                   # 8 coils
UNSUPPORTED_WINGS = {
    0x04: "switch matrix",
    0x05: "switch matrix",
    0x0A: "switch matrix",
    0x0B: "lamp matrix",
    0x0C: "lamp matrix",
}

# --- CONFIGURE_COIL's flags

OWN_INPUT = 0x01               # fire from the input next to the coil
PULSE_ONLY = 0x02              # off after the pulse (no hold)
FULL_HOLD = 0x04               # hold at full power
CAN_CANCEL = 0x20              # letting go of the switch ends the pulse

UNMAP = 0x80                   # added to MAP_INPUT_TO_COIL's coil: take the mapping away

# --- where each kind of light's numbers start, for FADE_LIGHTS

LAMP_OFFSET = 0x1000

# --- firmware

MINIMUM_FIRMWARE = 0x00020000          # 0.2.0.0: any input on a board can fire any of its coils
FADING_FIRMWARE = 0x02010000           # 2.1.0.0: lamps dim and fade; before it, the board is legacy
PULSE_POWER_FIRMWARE = 0x02030005      # 2.3.0.5: pulses at less than full power


def _crc_table() -> tuple[int, ...]:
    table: list[int] = []
    for byte in range(256):
        for _ in range(8):
            byte = (byte << 1) ^ 0x07 if byte & 0x80 else byte << 1
        table.append(byte & 0xFF)
    return tuple(table)


CRC_TABLE = _crc_table()


def crc(data: bytes) -> int:
    """The CRC-8 that ends a message."""
    value = 0xFF
    for byte in data:
        value = CRC_TABLE[value ^ byte]
    return value


def message(address: int, command: int, *data: int) -> bytes:
    """One command for one board, with its CRC."""
    body = bytes((address, command, *data))
    return body + bytes((crc(body),))


def two_bytes(value: int) -> tuple[int, int]:
    return (value >> 8) & 0xFF, value & 0xFF


def firmware_name(firmware: int) -> str:
    """``0x02030005`` as ``2.3.0.5``."""
    return ".".join(str(byte) for byte in firmware.to_bytes(4))


def spelled(data: bytes) -> str:
    """Bytes, for the log."""
    return data.hex(" ")
