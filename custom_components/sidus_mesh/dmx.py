"""Virtual DMX fixtures: Art-Net controls the lights through Home Assistant."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_EFFECT,
    ATTR_HS_COLOR,
)
from homeassistant.components.light import DOMAIN as LIGHT_DOMAIN
from homeassistant.components.network import async_get_source_ip
from homeassistant.components.number import (
    ATTR_VALUE,
    SERVICE_SET_VALUE,
)
from homeassistant.components.number import DOMAIN as NUMBER_DOMAIN
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    Platform,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util.color import color_RGB_to_hs

from .artnet import ARTNET_PORT, build_poll_reply, is_poll, parse_dmx
from .const import DOMAIN
from .pixel import MAX_SPEED, HueSaturation

_LOGGER = logging.getLogger(__name__)

CHANNEL_COUNT = 8
EFFECT_STEP = 5
STROBE_THRESHOLD = 128
MIN_KELVIN = 2000
MAX_KELVIN = 10000
RETRY_DELAY = 2


@dataclass(frozen=True)
class DmxLook:
    """What the channels of a fixture ask for; no attributes mean off."""

    attributes: tuple[tuple[str, Any], ...] = ()
    speed: int | None = None

    @property
    def brightness(self) -> int:
        """Return the brightness; 0 means off."""
        return dict(self.attributes).get(ATTR_BRIGHTNESS, 0)

    @property
    def color(self) -> HueSaturation | None:
        """Return hue and saturation; None without a color."""
        return dict(self.attributes).get(ATTR_HS_COLOR)


def effect_values(effects: list[str]) -> dict[str, int]:
    """Return the middle of the channel range that selects each effect."""
    return {
        effect: index * EFFECT_STEP + 3
        for index, effect in enumerate(effects[: 255 // EFFECT_STEP])
    }


def read_look(
    channels: bytes, effects: list[str], last_color: HueSaturation = (0, 0)
) -> DmxLook:
    """Translate the eight channels; strobe wins over effect, white and color.

    Only the dimmer switches off, because the light restarts its display every
    time. Black therefore becomes the last color at the lowest brightness.
    """
    dimmer, red, green, blue, white, effect, speed, strobe = channels
    pixel_speed = round(1 + (speed - 1) / 254 * (MAX_SPEED - 1)) if speed else None
    effect_index = (effect - 1) // EFFECT_STEP
    if not dimmer:
        return DmxLook(speed=pixel_speed)

    look: dict[str, Any] = {ATTR_BRIGHTNESS: dimmer}
    if strobe >= STROBE_THRESHOLD:
        look[ATTR_EFFECT] = "Strobe"
    elif effect and effect_index < len(effects):
        look[ATTR_EFFECT] = effects[effect_index]
    elif white:
        share = (white - 1) / 254
        kelvin = MIN_KELVIN + share * (MAX_KELVIN - MIN_KELVIN)
        look[ATTR_COLOR_TEMP_KELVIN] = round(kelvin / 50) * 50
    else:
        level = max(red, green, blue)
        look[ATTR_BRIGHTNESS] = max(1, round(dimmer * level / 255))
        hue, saturation = color_RGB_to_hs(red, green, blue)
        look[ATTR_HS_COLOR] = (round(hue), round(saturation)) if level else last_color
    return DmxLook(tuple(look.items()), pixel_speed)


class DmxFixture:
    """Eight channels that control one light.

    The light is much slower than DMX, so only the newest look gets sent. With
    hold_peaks it is the brightest one since the last command, which keeps beats.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        address: int,
        unique_id: str,
        list_effects: Callable[[], list[str]],
        hold_peaks: bool = False,
    ) -> None:
        self._hass = hass
        self._first_index = address - 1
        self._unique_id = unique_id
        self._list_effects = list_effects
        self._hold_peaks = hold_peaks
        self._last_color: HueSaturation = (0, 0)
        self._peak: DmxLook | None = None
        self._target: DmxLook | None = None
        self._sent: DmxLook | None = None
        self._task: asyncio.Task[None] | None = None

    @callback
    def receive(self, universe_channels: bytes) -> None:
        """Take over the newest channel values."""
        end = self._first_index + CHANNEL_COUNT
        channels = universe_channels[self._first_index : end]
        if len(channels) < CHANNEL_COUNT:
            return
        target = read_look(channels, self._list_effects(), self._last_color)
        self._last_color = target.color or self._last_color
        if self._sent is None and not target.attributes:
            # Controllers start with zeros, which must not switch off the light.
            self._sent = target
        self._target = target
        if self._hold_peaks and (
            self._peak is None or target.brightness > self._peak.brightness
        ):
            self._peak = target
        if target != self._sent and (self._task is None or self._task.done()):
            self._task = self._hass.async_create_background_task(
                self._async_send(), f"{DOMAIN} dmx {self._unique_id}"
            )

    @callback
    def stop(self) -> None:
        """Stop sending."""
        if self._task:
            self._task.cancel()

    async def _async_send(self) -> None:
        has_failed = False
        while self._target is not None and self._target != self._sent:
            target, self._peak = self._peak or self._target, None
            try:
                await self._async_apply(target)
            except HomeAssistantError as err:
                if not has_failed:
                    _LOGGER.warning("The DMX values could not be sent: %s", err)
                has_failed = True
                await asyncio.sleep(RETRY_DELAY)
                continue
            self._sent = target

    async def _async_apply(self, target: DmxLook) -> None:
        sent = self._sent or DmxLook()
        if target.speed is not None and target.speed != sent.speed:
            await self._async_call(
                NUMBER_DOMAIN,
                SERVICE_SET_VALUE,
                {ATTR_VALUE: target.speed},
                "_pixel_speed",
            )
        if self._sent and target.attributes == sent.attributes:
            return
        service = SERVICE_TURN_ON if target.attributes else SERVICE_TURN_OFF
        await self._async_call(LIGHT_DOMAIN, service, dict(target.attributes))

    async def _async_call(
        self, domain: str, service: str, data: dict[str, Any], suffix: str = ""
    ) -> None:
        entity_id = er.async_get(self._hass).async_get_entity_id(
            Platform(domain), DOMAIN, self._unique_id + suffix
        )
        if entity_id is None:
            raise HomeAssistantError(f"No {domain} entity for {self._unique_id}")
        await self._hass.services.async_call(
            domain, service, data | {ATTR_ENTITY_ID: entity_id}, blocking=True
        )


class ArtNetReceiver(asyncio.DatagramProtocol):
    """Receives one universe and hands it to the fixtures."""

    def __init__(
        self, hass: HomeAssistant, universe: int, fixtures: list[DmxFixture]
    ) -> None:
        self._hass = hass
        self._universe = universe
        self._fixtures = fixtures
        self._transport: asyncio.DatagramTransport | None = None

    async def async_start(self) -> None:
        """Listen for Art-Net."""
        try:
            await self._hass.loop.create_datagram_endpoint(
                lambda: self, local_addr=("0.0.0.0", ARTNET_PORT)
            )
        except OSError as err:
            _LOGGER.error("Art-Net port %s is not available: %s", ARTNET_PORT, err)

    @callback
    def stop(self) -> None:
        """Stop listening."""
        for fixture in self._fixtures:
            fixture.stop()
        if self._transport:
            self._transport.close()

    def connection_made(self, transport: asyncio.DatagramTransport) -> None:
        """Keep the transport for replies."""
        self._transport = transport

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        """Handle a packet."""
        if is_poll(data):
            self._hass.async_create_background_task(
                self._async_reply(addr[0]), f"{DOMAIN} art-net reply"
            )
            return
        frame = parse_dmx(data)
        if frame and frame.universe == self._universe:
            for fixture in self._fixtures:
                fixture.receive(frame.channels)

    async def _async_reply(self, controller: str) -> None:
        address = await async_get_source_ip(self._hass, target_ip=controller)
        if address and self._transport:
            reply = build_poll_reply(address, self._universe, "Sidus Mesh")
            self._transport.sendto(reply, (controller, ARTNET_PORT))
