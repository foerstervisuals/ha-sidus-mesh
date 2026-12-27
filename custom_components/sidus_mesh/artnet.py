"""Art-Net messages: DMX over the network."""

from __future__ import annotations

from dataclasses import dataclass
from ipaddress import IPv4Address

ARTNET_PORT = 6454

_HEADER = b"Art-Net\x00"
_OP_POLL = 0x2000
_OP_POLL_REPLY = 0x2100
_OP_DMX = 0x5000
_DMX_DATA_START = 18


@dataclass(frozen=True)
class DmxFrame:
    """Channel values of one universe."""

    universe: int
    channels: bytes


def is_poll(packet: bytes) -> bool:
    """Return whether a controller is searching for devices."""
    return _read_opcode(packet) == _OP_POLL


def parse_dmx(packet: bytes) -> DmxFrame | None:
    """Return the channel values of a packet; None if it holds none."""
    if _read_opcode(packet) != _OP_DMX or len(packet) < _DMX_DATA_START:
        return None
    universe = int.from_bytes(packet[14:16], "little") & 0x7FFF
    length = int.from_bytes(packet[16:18], "big")
    return DmxFrame(universe, packet[_DMX_DATA_START : _DMX_DATA_START + length])


def build_poll_reply(address: str, universe: int, name: str) -> bytes:
    """Return the answer that makes a controller list this device."""
    reply = bytearray(239)
    reply[0:8] = _HEADER
    reply[8:10] = _OP_POLL_REPLY.to_bytes(2, "little")
    reply[10:14] = IPv4Address(address).packed
    reply[14:16] = ARTNET_PORT.to_bytes(2, "little")
    reply[18] = universe >> 8
    reply[19] = universe >> 4 & 0xF
    encoded_name = name.encode("ascii", "replace")
    reply[26:43] = encoded_name[:17].ljust(17, b"\x00")
    reply[44:107] = encoded_name[:63].ljust(63, b"\x00")
    reply[173] = 1  # number of ports
    reply[174] = 0x80  # port 1 turns Art-Net into DMX
    reply[182] = 0x80  # port 1 receives data
    reply[190] = universe & 0xF
    reply[207:211] = IPv4Address(address).packed
    reply[211] = 1
    reply[212] = 0x08  # supports 15 bit universes
    return bytes(reply)


def _read_opcode(packet: bytes) -> int | None:
    if len(packet) < 10 or not packet.startswith(_HEADER):
        return None
    return int.from_bytes(packet[8:10], "little")
