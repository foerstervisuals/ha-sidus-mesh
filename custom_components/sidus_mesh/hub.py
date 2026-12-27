"""Connection to the mesh through the light with the strongest signal."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterable
from dataclasses import replace

from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import APP_SOURCE_ADDRESS, DOMAIN, POLL_INTERVAL
from .mesh import (
    PDU_BEACON,
    PDU_NETWORK,
    PDU_PROXY_CONFIG,
    PROXY_DATA_IN,
    PROXY_DATA_OUT,
    PROXY_SERVICE,
    MeshNetwork,
    ProxyReassembler,
    split_proxy_pdu,
)
from .pattern import AnyPixelEffect
from .pixel import DEFAULT_SPEED
from .protocol import (
    BatteryReport,
    LightState,
    decode_battery_report,
    decode_report,
    encode_battery_request,
    encode_status_request,
    limit_to_max_intensity,
)

_LOGGER = logging.getLogger(__name__)

BEACON_TIMEOUT = 2.0
# Lights process one message every 200 ms.
MESSAGE_GAP = 0.2
REPORT_TIMEOUT = 2.5
VERIFY_DELAY = 1.5
INTENSITY_TOLERANCE = 20
UNANSWERED_POLLS_BEFORE_WARNING = 3
SILENT_POLLS_BEFORE_RECONNECT = 2
RECONNECT_DELAYS = (1, 2, 5, 10, 15, 15)
GRACE_PERIOD = 45
SEQUENCE_BLOCK = 1000
MAX_SEQUENCE = 0xFFFFFF
PREVIEW_EFFECT = "Vorschau"


class SequenceCounter:
    """Message counter that survives restarts.

    Lights drop messages whose number they have already seen. A block is
    therefore saved before use, so a crash skips numbers instead of repeating them.
    """

    def __init__(self, store: Store[dict[str, int]], initial_sequence: int) -> None:
        self._store = store
        self._next = initial_sequence
        self._reserved_until = 0

    async def async_load(self) -> None:
        """Continue after the last reserved block."""
        if saved := await self._store.async_load():
            self._next = max(self._next, saved["reserved_until"])

    async def async_next(self) -> int:
        """Return an unused sequence number."""
        if self._next > MAX_SEQUENCE:
            raise HomeAssistantError("The mesh sequence numbers are used up")
        if self._next >= self._reserved_until:
            self._reserved_until = self._next + SEQUENCE_BLOCK
            await self._store.async_save({"reserved_until": self._reserved_until})
        sequence = self._next
        self._next += 1
        return sequence


class SidusMeshHub(DataUpdateCoordinator[dict[int, LightState]]):
    """Sends commands to the mesh and tracks the state of its lights."""

    def __init__(
        self,
        hass: HomeAssistant,
        network: MeshNetwork,
        node_names: dict[int, str],
        initial_sequence: int,
        battery_nodes: set[int],
        pixel_effects: dict[int, dict[str, AnyPixelEffect]],
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=None,
            name=DOMAIN,
            update_interval=POLL_INTERVAL,
        )
        self.data = {address: LightState() for address in node_names}
        self.battery_reports: dict[int, BatteryReport] = {}
        self.brightness_limits = dict.fromkeys(node_names, 100)
        self._pixel_effects = pixel_effects
        self.custom_effect_configs: dict[str, ConfigType] = {}
        self._custom_effects: dict[str, AnyPixelEffect] = {}
        self._preview_effects: dict[str, AnyPixelEffect] = {}
        self.pixel_speeds = dict.fromkeys(node_names, DEFAULT_SPEED)
        self._battery_nodes = battery_nodes
        self._network = network
        self._node_names = node_names
        store_key = f"{DOMAIN}.{network.network_id.hex()}.{network.source_address:04x}"
        self._sequence = SequenceCounter(Store(hass, 1, store_key), initial_sequence)
        self._client: BleakClientWithServiceCache | None = None
        self._reassembler = ProxyReassembler()
        self._known_proxies: set[str] = set()
        self._reconnect_task: asyncio.Task[None] | None = None
        self._lost_at: float | None = None
        self._silent_polls = 0
        self._connect_lock = asyncio.Lock()
        self._send_lock = asyncio.Lock()
        self._beacon_received = asyncio.Event()
        self._report_received = {address: asyncio.Event() for address in node_names}
        self._unanswered_polls = dict.fromkeys(node_names, 0)
        self._verify_tasks: dict[int, asyncio.Task[None]] = {}

    async def async_load(self) -> None:
        """Load the persistent message counter."""
        await self._sequence.async_load()

    @property
    def is_connected(self) -> bool:
        """Return whether a light currently relays our messages."""
        return self._client is not None and self._client.is_connected

    @property
    def is_available(self) -> bool:
        """Return whether the mesh is reachable, ignoring short interruptions."""
        if self.is_connected:
            return True
        if self._lost_at is None:
            return False
        return self.hass.loop.time() - self._lost_at < GRACE_PERIOD

    def max_intensity(self, node_address: int) -> int:
        """Return the intensity that counts as full brightness for a light."""
        return limit_to_max_intensity(self.brightness_limits[node_address])

    @callback
    def set_brightness_limit(self, node_address: int, percentage: int) -> None:
        """Set the share of the full intensity a light may use."""
        self.brightness_limits[node_address] = percentage
        self.async_update_listeners()

    def get_pixel_effects(self, node_address: int) -> dict[str, AnyPixelEffect]:
        """Return the pixel effects of a light at its current speed."""
        speed = self.pixel_speeds[node_address]
        effects = (
            self._pixel_effects[node_address]
            | self._custom_effects
            | self._preview_effects
        )
        return {name: effect.with_speed(speed) for name, effect in effects.items()}

    def list_dmx_effects(self, node_address: int) -> list[str]:
        """Return the pixel effects in the order of the DMX effect channel."""
        return [*self._pixel_effects[node_address], *self._custom_effects]

    @callback
    def set_custom_effects(
        self, configs: dict[str, ConfigType], effects: dict[str, AnyPixelEffect]
    ) -> None:
        """Replace the effects that were created in the dashboard."""
        self._mark_changed(
            name
            for name, effect in self._custom_effects.items()
            if effects.get(name) != effect
        )
        self.custom_effect_configs = configs
        self._custom_effects = effects
        self.async_update_listeners()

    @callback
    def set_preview_effect(self, effect: AnyPixelEffect) -> None:
        """Set the effect that runs under the preview name."""
        self._mark_changed([PREVIEW_EFFECT])
        self._preview_effects = {PREVIEW_EFFECT: effect}

    @callback
    def _mark_changed(self, names: Iterable[str]) -> None:
        """Forget running effects so that their new version gets sent."""
        changed_names = set(names)
        for node_address, state in self.data.items():
            if state.effect in changed_names:
                self.data[node_address] = replace(state, effect=None)

    @callback
    def set_pixel_speed(self, node_address: int, speed: int) -> None:
        """Set the speed of the pixel effects in cm/s."""
        self.pixel_speeds[node_address] = speed
        self.async_update_listeners()

    async def async_send(
        self, node_address: int, messages: Iterable[bytes], expected: LightState
    ) -> None:
        """Send commands, show the expected state and verify it afterwards."""
        try:
            await self._async_connect()
            await self._async_write_messages(node_address, messages)
        except (UpdateFailed, BleakError, TimeoutError) as err:
            raise HomeAssistantError(
                f"{self._node_names[node_address]} is not reachable: {err}"
            ) from err
        self._set_state(node_address, expected)
        self._schedule_verification(node_address, expected)

    async def async_disconnect(self) -> None:
        """Close the Bluetooth connection."""
        for task in self._verify_tasks.values():
            task.cancel()
        await self._async_close_client()

    async def _async_close_client(self) -> None:
        client, self._client = self._client, None
        if client:
            try:
                await client.disconnect()
            except BleakError as err:
                _LOGGER.debug("Disconnecting failed: %s", err)

    async def _async_update_data(self) -> dict[int, LightState]:
        await self._async_connect()
        has_answer = False
        for node_address in self._node_names:
            try:
                is_answered = await self._async_request_report(node_address)
                if node_address in self._battery_nodes:
                    await self._async_write_messages(
                        node_address, [encode_battery_request()]
                    )
            except (BleakError, TimeoutError) as err:
                await self._async_close_client()
                raise UpdateFailed(f"Bluetooth connection lost: {err}") from err
            has_answer |= is_answered
            self._count_unanswered_poll(node_address, is_answered)
        await self._async_check_silence(has_answer)
        return self.data

    async def _async_check_silence(self, has_answer: bool) -> None:
        """Drop a connection that is open but no longer delivers any answers."""
        self._silent_polls = 0 if has_answer else self._silent_polls + 1
        if self._silent_polls >= SILENT_POLLS_BEFORE_RECONNECT:
            self._silent_polls = 0
            await self._async_close_client()
            raise UpdateFailed("No light answers, connecting again")

    def _find_proxies(self) -> list[tuple[str, BLEDevice]]:
        advertisement = b"\x00" + self._network.network_id
        proxies = [
            info
            for info in bluetooth.async_discovered_service_info(
                self.hass, connectable=True
            )
            if info.service_data.get(PROXY_SERVICE) == advertisement
            # Lights can alternate between advertising the network and their identity.
            or (
                info.address in self._known_proxies
                and PROXY_SERVICE in info.service_data
            )
        ]
        proxies.sort(key=lambda info: info.rssi, reverse=True)
        return [(info.address, info.device) for info in proxies]

    async def _async_connect(self) -> None:
        async with self._connect_lock:
            if self.is_connected:
                return
            proxies = self._find_proxies()
            if not proxies:
                raise UpdateFailed(
                    "No light of this mesh is in range. Is it switched on and are "
                    "amaran and Sidus Link closed?"
                )
            errors = []
            for address, device in proxies:
                try:
                    await self._async_open_proxy(device)
                except (BleakError, TimeoutError) as err:
                    errors.append(f"{address}: {err}")
                    await self._async_close_client()
                else:
                    self._known_proxies.add(address)
                    self._lost_at = None
                    _LOGGER.info("Connected to the mesh through %s", address)
                    return
            raise UpdateFailed("; ".join(errors))

    async def _async_open_proxy(self, device: BLEDevice) -> None:
        self._reassembler = ProxyReassembler()
        self._beacon_received.clear()
        self._client = await establish_connection(
            BleakClientWithServiceCache,
            device,
            DOMAIN,
            disconnected_callback=self._handle_disconnect,
            max_attempts=2,
        )
        await self._client.start_notify(PROXY_DATA_OUT, self._handle_notification)
        try:
            await asyncio.wait_for(self._beacon_received.wait(), BEACON_TIMEOUT)
        except TimeoutError:
            _LOGGER.debug(
                "No beacon received, using IV index %s", self._network.iv_index
            )
        async with self._send_lock:
            await self._async_write(
                PDU_PROXY_CONFIG,
                self._network.encrypt_accept_all_filter(
                    await self._sequence.async_next()
                ),
            )

    @callback
    def _handle_disconnect(self, client: BleakClientWithServiceCache) -> None:
        if client is not self._client:
            return
        self._client = None
        self._lost_at = self.hass.loop.time()
        _LOGGER.warning("Bluetooth connection to the lights lost, reconnecting")
        if self._reconnect_task is None or self._reconnect_task.done():
            self._reconnect_task = self.hass.async_create_background_task(
                self._async_reconnect(), f"{DOMAIN} reconnect"
            )

    async def _async_reconnect(self) -> None:
        for delay in RECONNECT_DELAYS:
            await asyncio.sleep(delay)
            try:
                await self._async_connect()
            except UpdateFailed as err:
                _LOGGER.debug("Reconnecting failed: %s", err)
            else:
                _LOGGER.warning("Bluetooth connection to the lights restored")
                await self.async_refresh()
                return
        self.async_update_listeners()

    @callback
    def _handle_notification(self, _characteristic: object, data: bytearray) -> None:
        if (received := self._reassembler.feed(bytes(data))) is None:
            return
        pdu_type, pdu = received
        if pdu_type == PDU_BEACON and self._network.apply_beacon(pdu):
            self._beacon_received.set()
        elif pdu_type == PDU_NETWORK:
            self._handle_network_pdu(pdu)

    @callback
    def _handle_network_pdu(self, pdu: bytes) -> None:
        message = self._network.decrypt_access(pdu)
        if message is None or message.source not in self._node_names:
            return
        if battery_report := decode_battery_report(message.payload):
            self._set_battery_report(message.source, battery_report)
            return
        state = decode_report(
            message.payload,
            self.data[message.source],
            self._pixel_effects[message.source],
        )
        if state is None:
            return
        self._set_state(message.source, state)
        self._report_received[message.source].set()

    @callback
    def _set_battery_report(self, node_address: int, report: BatteryReport) -> None:
        if self.battery_reports.get(node_address) != report:
            self.battery_reports[node_address] = report
            self.async_update_listeners()

    @callback
    def _set_state(self, node_address: int, state: LightState) -> None:
        if self.data[node_address] != state:
            self.data = {**self.data, node_address: state}
            self.async_update_listeners()

    async def _async_write_messages(
        self, node_address: int, messages: Iterable[bytes]
    ) -> None:
        async with self._send_lock:
            for message in messages:
                await self._async_write(
                    PDU_NETWORK,
                    self._network.encrypt_access(
                        node_address, message, await self._sequence.async_next()
                    ),
                )
                await asyncio.sleep(MESSAGE_GAP)

    async def _async_write(self, pdu_type: int, pdu: bytes) -> None:
        if self._client is None:
            raise BleakError("Not connected")
        for segment in split_proxy_pdu(pdu_type, pdu):
            await self._client.write_gatt_char(PROXY_DATA_IN, segment, response=False)

    async def _async_request_report(self, node_address: int) -> bool:
        report_received = self._report_received[node_address]
        report_received.clear()
        await self._async_write_messages(node_address, [encode_status_request()])
        try:
            await asyncio.wait_for(report_received.wait(), REPORT_TIMEOUT)
        except TimeoutError:
            return False
        return True

    def _count_unanswered_poll(self, node_address: int, is_answered: bool) -> None:
        if is_answered:
            self._unanswered_polls[node_address] = 0
            return
        self._unanswered_polls[node_address] += 1
        if self._unanswered_polls[node_address] == UNANSWERED_POLLS_BEFORE_WARNING:
            _LOGGER.warning(
                "%s does not answer status requests.%s",
                self._node_names[node_address],
                self._source_address_hint,
            )

    def _schedule_verification(self, node_address: int, expected: LightState) -> None:
        if task := self._verify_tasks.get(node_address):
            task.cancel()
        self._verify_tasks[node_address] = self.hass.async_create_background_task(
            self._async_verify(node_address, expected),
            f"{DOMAIN} verify {node_address}",
        )

    async def _async_verify(self, node_address: int, expected: LightState) -> None:
        await asyncio.sleep(VERIFY_DELAY)
        try:
            is_answered = await self._async_request_report(node_address)
        except (BleakError, HomeAssistantError, TimeoutError) as err:
            _LOGGER.debug("Verification failed: %s", err)
            return
        if is_answered and not _is_command_applied(expected, self.data[node_address]):
            _LOGGER.warning(
                "%s received a command but reports a different state.%s",
                self._node_names[node_address],
                self._source_address_hint,
            )

    @property
    def _source_address_hint(self) -> str:
        if self._network.source_address == APP_SOURCE_ADDRESS:
            return ""
        return " Some Aputure lights only obey 'source_address: 0x0001'."


def _is_command_applied(expected: LightState, reported: LightState) -> bool:
    if expected.is_on != reported.is_on:
        return False
    if not expected.is_on or expected.intensity is None or reported.intensity is None:
        return True
    return abs(expected.intensity - reported.intensity) <= INTENSITY_TOLERANCE
