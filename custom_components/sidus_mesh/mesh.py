"""Bluetooth Mesh cryptography and proxy framing for unsegmented messages."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from hmac import compare_digest

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESCCM
from cryptography.hazmat.primitives.cmac import CMAC

PROXY_SERVICE = "00001828-0000-1000-8000-00805f9b34fb"
PROXY_DATA_IN = "00002add-0000-1000-8000-00805f9b34fb"
PROXY_DATA_OUT = "00002ade-0000-1000-8000-00805f9b34fb"

PDU_NETWORK = 0x00
PDU_BEACON = 0x01
PDU_PROXY_CONFIG = 0x02

NONCE_NETWORK = 0x00
NONCE_APPLICATION = 0x01
NONCE_PROXY = 0x03

MESSAGE_TTL = 7
# 20 bytes fit into the smallest possible BLE MTU, so no MTU negotiation is needed.
GATT_WRITE_SIZE = 20


def _aes_cmac(key: bytes, message: bytes) -> bytes:
    mac = CMAC(algorithms.AES(key))
    mac.update(message)
    return mac.finalize()


def _aes_ecb(key: bytes, block: bytes) -> bytes:
    encryptor = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
    return encryptor.update(block) + encryptor.finalize()


def _salt(text: bytes) -> bytes:
    return _aes_cmac(bytes(16), text)


def _xor(left: bytes, right: bytes) -> bytes:
    return bytes(a ^ b for a, b in zip(left, right, strict=True))


def derive_network_keys(net_key: bytes) -> tuple[int, bytes, bytes]:
    """Return NID, encryption key and privacy key (k2)."""
    base = _aes_cmac(_salt(b"smk2"), net_key)
    first = _aes_cmac(base, b"\x00\x01")
    encryption_key = _aes_cmac(base, first + b"\x00\x02")
    privacy_key = _aes_cmac(base, encryption_key + b"\x00\x03")
    return first[15] & 0x7F, encryption_key, privacy_key


def derive_network_id(net_key: bytes) -> bytes:
    """Return the public network ID (k3)."""
    return _aes_cmac(_aes_cmac(_salt(b"smk3"), net_key), b"id64\x01")[-8:]


def derive_app_key_id(app_key: bytes) -> int:
    """Return the application key identifier (k4)."""
    return _aes_cmac(_aes_cmac(_salt(b"smk4"), app_key), b"id6\x01")[15] & 0x3F


def derive_beacon_key(net_key: bytes) -> bytes:
    """Return the key that authenticates secure network beacons (k1)."""
    return _aes_cmac(_aes_cmac(_salt(b"nkbk"), net_key), b"id128\x01")


@dataclass(frozen=True)
class AccessMessage:
    """Decrypted application message."""

    source: int
    destination: int
    payload: bytes


class MeshNetwork:
    """Encrypts and decrypts messages of one mesh network."""

    def __init__(self, net_key: bytes, app_key: bytes, source_address: int) -> None:
        self.source_address = source_address
        self.network_id = derive_network_id(net_key)
        self.iv_index = 0
        self._iv_update_active = False
        self._app_key = app_key
        self._app_key_id = derive_app_key_id(app_key)
        self._beacon_key = derive_beacon_key(net_key)
        self._nid, self._encryption_key, self._privacy_key = derive_network_keys(
            net_key
        )

    @property
    def _transmit_iv_index(self) -> int:
        # During an IV update, nodes keep sending with the previous index.
        return self.iv_index - 1 if self._iv_update_active else self.iv_index

    def apply_beacon(self, beacon: bytes) -> bool:
        """Adopt the IV index of an authentic secure network beacon."""
        if len(beacon) != 22 or beacon[0] != 0x01 or beacon[2:10] != self.network_id:
            return False
        if not compare_digest(
            _aes_cmac(self._beacon_key, beacon[1:14])[:8], beacon[14:]
        ):
            return False
        self._iv_update_active = bool(beacon[1] & 0x02)
        self.iv_index = int.from_bytes(beacon[10:14])
        return True

    def encrypt_access(self, destination: int, payload: bytes, sequence: int) -> bytes:
        """Return a network PDU with an application-key encrypted payload."""
        if len(payload) > 11:
            raise ValueError("Segmented messages are not supported")
        iv_index = self._transmit_iv_index
        nonce = _application_nonce(sequence, self.source_address, destination, iv_index)
        upper = AESCCM(self._app_key, tag_length=4).encrypt(nonce, payload, None)
        transport = bytes([0x40 | self._app_key_id]) + upper
        return self._seal(
            MESSAGE_TTL, sequence, destination, transport, iv_index, NONCE_NETWORK
        )

    def encrypt_accept_all_filter(self, sequence: int) -> bytes:
        """Return a proxy configuration that forwards every message to us."""
        set_reject_list = b"\x00\x01"
        control_flag = 0x80
        return self._seal(
            control_flag,
            sequence,
            0x0000,
            set_reject_list,
            self._transmit_iv_index,
            NONCE_PROXY,
        )

    def decrypt_access(self, pdu: bytes) -> AccessMessage | None:
        """Decrypt an unsegmented application message or return None."""
        if len(pdu) < 14 or pdu[0] & 0x7F != self._nid:
            return None
        iv_index = self.iv_index
        if pdu[0] >> 7 != iv_index & 1:
            iv_index -= 1
        if iv_index < 0:
            return None

        header = _xor(pdu[1:7], self._privacy_mask(pdu[7:14], iv_index))
        if header[0] & 0x80:
            return None
        sequence = int.from_bytes(header[1:4])
        source = int.from_bytes(header[4:6])
        try:
            plain = AESCCM(self._encryption_key, tag_length=4).decrypt(
                _network_nonce(NONCE_NETWORK, header, iv_index), pdu[7:], None
            )
            destination = int.from_bytes(plain[:2])
            transport = plain[2:]
            if not transport or transport[0] != 0x40 | self._app_key_id:
                return None
            payload = AESCCM(self._app_key, tag_length=4).decrypt(
                _application_nonce(sequence, source, destination, iv_index),
                transport[1:],
                None,
            )
        except InvalidTag:
            return None
        return AccessMessage(source, destination, payload)

    def _seal(
        self,
        control_and_ttl: int,
        sequence: int,
        destination: int,
        transport: bytes,
        iv_index: int,
        nonce_type: int,
    ) -> bytes:
        header = (
            bytes([control_and_ttl])
            + sequence.to_bytes(3)
            + self.source_address.to_bytes(2)
        )
        tag_length = 8 if control_and_ttl & 0x80 else 4
        encrypted = AESCCM(self._encryption_key, tag_length=tag_length).encrypt(
            _network_nonce(nonce_type, header, iv_index),
            destination.to_bytes(2) + transport,
            None,
        )
        obfuscated = _xor(header, self._privacy_mask(encrypted[:7], iv_index))
        return bytes([(iv_index & 1) << 7 | self._nid]) + obfuscated + encrypted

    def _privacy_mask(self, privacy_random: bytes, iv_index: int) -> bytes:
        block = bytes(5) + iv_index.to_bytes(4) + privacy_random
        return _aes_ecb(self._privacy_key, block)[:6]


def _network_nonce(nonce_type: int, header: bytes, iv_index: int) -> bytes:
    control_and_ttl = header[0] if nonce_type == NONCE_NETWORK else 0
    return (
        bytes([nonce_type, control_and_ttl])
        + header[1:]
        + bytes(2)
        + iv_index.to_bytes(4)
    )


def _application_nonce(
    sequence: int, source: int, destination: int, iv_index: int
) -> bytes:
    return (
        bytes([NONCE_APPLICATION, 0])
        + sequence.to_bytes(3)
        + source.to_bytes(2)
        + destination.to_bytes(2)
        + iv_index.to_bytes(4)
    )


def split_proxy_pdu(pdu_type: int, pdu: bytes) -> Iterator[bytes]:
    """Split a PDU into proxy segments that fit into one GATT write."""
    size = GATT_WRITE_SIZE - 1
    chunks = [pdu[start : start + size] for start in range(0, len(pdu), size)]
    if len(chunks) == 1:
        yield bytes([pdu_type]) + chunks[0]
        return
    for index, chunk in enumerate(chunks):
        if index == 0:
            segment = 1
        elif index == len(chunks) - 1:
            segment = 3
        else:
            segment = 2
        yield bytes([segment << 6 | pdu_type]) + chunk


class ProxyReassembler:
    """Joins proxy segments received as GATT notifications."""

    def __init__(self) -> None:
        self._buffer = bytearray()

    def feed(self, data: bytes) -> tuple[int, bytes] | None:
        """Return PDU type and content once a PDU is complete."""
        if not data:
            return None
        segment = data[0] >> 6
        if segment in (0, 1):
            self._buffer.clear()
        self._buffer += data[1:]
        if segment in (1, 2):
            return None
        pdu = bytes(self._buffer)
        self._buffer.clear()
        return data[0] & 0x3F, pdu
