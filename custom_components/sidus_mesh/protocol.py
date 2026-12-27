"""Sidus light commands: 10-byte payloads carried in mesh opcode 0x26.

Every payload is an 80-bit little-endian value. Byte 0 is the checksum,
byte 9 holds the command type and the setter bit.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from .pattern import COMMAND_PIXEL_COLOR, AnyPixelEffect
from .pixel import COMMAND_PIXEL_EFFECT

SIDUS_OPCODE = 0x26
PAYLOAD_LENGTH = 10
MAX_INTENSITY = 1000
MIN_INTENSITY = 4

SETTER = 0x80
COMMAND_HSI = 0x01
COMMAND_CCT = 0x02
COMMAND_EFFECT = 0x07
COMMAND_BATTERY = 0x0A
COMMAND_POWER = 0x0C
COMMAND_STATUS = 0x0E
COMMAND_BRIGHTNESS = 0x0F
COMMAND_EFFECT_2 = 0x22

EFFECT_OFF_ID = 15


@dataclass(frozen=True)
class Effect:
    """Preset of a built-in effect.

    intensity_bit is None if the light expects the intensity in a separate message.
    """

    command: int
    effect_id: int
    parameters: int
    intensity_bit: int | None


_COLOR_III = 112 << 24 | 100 << 33 | 1 << 40 | 180 << 49 | 1 << 58 | 1 << 61
_PALETTE_III = 112 << 33 | 100 << 42 | 1 << 49 | 1 << 58 | 1 << 61
_FLASH = 100 << 30 | 5 << 56 | 1 << 60

# Effects the amaran Desktop catalog lists for the INFINIBAR PB12.
EFFECTS: dict[str, Effect] = {
    "Candle": Effect(COMMAND_EFFECT, 4, 5 << 50, 54),
    "Club lights": Effect(COMMAND_EFFECT, 0, 5 << 50, 54),
    "Color chase": Effect(COMMAND_EFFECT, 12, 100 << 43 | 5 << 50, 54),
    "Cop car": Effect(COMMAND_EFFECT, 11, 2 << 46 | 5 << 50, 54),
    "Cop car III": Effect(COMMAND_EFFECT_2, 17, 2 << 45 | 5 << 48, 52),
    "Explosion": Effect(COMMAND_EFFECT, 7, 1 << 28 | _FLASH, 46),
    "Faulty bulb": Effect(COMMAND_EFFECT, 8, 5 << 24 | 2 << 28 | _FLASH, 46),
    "Faulty bulb III": Effect(COMMAND_EFFECT_2, 15, _PALETTE_III, None),
    "Fire": Effect(COMMAND_EFFECT, 5, 5 << 50, 54),
    "Fire III": Effect(COMMAND_EFFECT_2, 14, _COLOR_III, None),
    "Fireworks": Effect(COMMAND_EFFECT, 14, 5 << 50, 54),
    "Fireworks II": Effect(COMMAND_EFFECT_2, 11, 20 << 34 | 60 << 43, 52),
    "Lightning": Effect(
        COMMAND_EFFECT, 2, 5 << 27 | 2 << 31 | 10 << 33 | 560 << 40 | 5 << 50, 54
    ),
    "Lightning III": Effect(COMMAND_EFFECT_2, 12, _PALETTE_III, None),
    "Paparazzi": Effect(COMMAND_EFFECT, 1, 10 << 33 | 560 << 40 | 5 << 50, 54),
    "Paparazzi II": Effect(COMMAND_EFFECT_2, 0, _PALETTE_III, None),
    "Party lights": Effect(COMMAND_EFFECT, 13, 100 << 43 | 5 << 50, 54),
    "Party lights II": Effect(COMMAND_EFFECT_2, 10, 5 << 36 | 100 << 42, 52),
    "Pulsing": Effect(COMMAND_EFFECT, 9, 5 << 24 | 2 << 28 | _FLASH, 46),
    "Pulsing III": Effect(
        COMMAND_EFFECT_2,
        16,
        112 << 16 | 100 << 25 | 1 << 32 | 1 << 41 | 5 << 44,
        52,
    ),
    "Strobe": Effect(COMMAND_EFFECT, 6, 2 << 28 | _FLASH, 46),
    "TV": Effect(COMMAND_EFFECT, 3, 5 << 50, 54),
    "TV III": Effect(COMMAND_EFFECT_2, 13, _COLOR_III, None),
    "Welding": Effect(COMMAND_EFFECT, 10, 18 << 21 | 2 << 28 | _FLASH, 46),
}


@dataclass(frozen=True)
class LightState:
    """Last known state of a light; None means unknown."""

    is_on: bool | None = None
    intensity: int | None = None
    kelvin: int | None = None
    green_magenta: int = 0
    hue: int | None = None
    saturation: int | None = None
    effect: str | None = None


@dataclass(frozen=True)
class BatteryReport:
    """Battery state of a light."""

    percentage: int | None
    runtime_minutes: int | None
    has_external_power: bool


def _encode(command: int, fields: int = 0) -> bytes:
    payload = bytearray((command << 72 | fields).to_bytes(PAYLOAD_LENGTH, "little"))
    payload[0] = sum(payload[1:]) & 0xFF
    return bytes([SIDUS_OPCODE]) + payload


def _clamp(value: int, minimum: int, maximum: int) -> int:
    return max(minimum, min(maximum, value))


def encode_power(is_on: bool) -> bytes:
    """Switch the light on or off."""
    return _encode(SETTER | COMMAND_POWER, int(is_on) << 64)


def encode_brightness(intensity: int) -> bytes:
    """Change the intensity without changing the color mode."""
    return _encode(
        SETTER | COMMAND_BRIGHTNESS, _clamp(intensity, 0, MAX_INTENSITY) << 62
    )


def encode_color_temperature(
    kelvin: int, intensity: int, green_magenta: int = 0
) -> bytes:
    """Set white light; green_magenta ranges from -10 to 10."""
    value = round(kelvin / 10)
    extended_range = value > 1000
    if extended_range:
        value -= 1000
    return _encode(
        SETTER | COMMAND_CCT,
        int(extended_range) << 42
        | _clamp(green_magenta + 10, 0, 20) << 45
        | value << 52
        | _clamp(intensity, 0, MAX_INTENSITY) << 62,
    )


def encode_hue_saturation(hue: int, saturation: int, intensity: int) -> bytes:
    """Set a color; hue in degrees, saturation in percent."""
    return _encode(
        SETTER | COMMAND_HSI,
        _clamp(saturation, 0, 100) << 46
        | _clamp(hue, 0, 360) << 53
        | _clamp(intensity, 0, MAX_INTENSITY) << 62,
    )


def encode_status_request() -> bytes:
    """Ask the light for its state."""
    return _encode(COMMAND_STATUS)


def encode_battery_request() -> bytes:
    """Ask the light for its battery state."""
    return _encode(COMMAND_BATTERY)


def encode_effect(name: str, intensity: int) -> list[bytes]:
    """Start an effect; some effects need two messages."""
    effect = EFFECTS[name]
    command = SETTER | effect.command
    fields = effect.effect_id << 64 | effect.parameters
    intensity = _clamp(intensity, 0, MAX_INTENSITY)

    if effect.intensity_bit is not None:
        run_flag = 1 << (8 if effect.command == COMMAND_EFFECT else 62)
        return [_encode(command, fields | run_flag | intensity << effect.intensity_bit)]

    if name == "Fire III":
        timing = 5 << 43
    else:
        timing = 20 << 33 | 60 << 42
    staged = effect.effect_id << 64 | timing | intensity << 51 | 3 << 62
    return [_encode(command, staged), _encode(command, fields | 1 << 62)]


def encode_effect_stop(name: str) -> bytes:
    """Stop the given effect."""
    effect = EFFECTS[name]
    if effect.command == COMMAND_EFFECT:
        return _encode(SETTER | COMMAND_EFFECT, EFFECT_OFF_ID << 64)
    return _encode(SETTER | effect.command, effect.effect_id << 64 | effect.parameters)


def limit_to_max_intensity(percentage: int) -> int:
    """Return the highest intensity for a perceived brightness limit."""
    # Eyes respond roughly to the square root of the light output.
    return round(MAX_INTENSITY * (percentage / 100) ** 2)


def brightness_to_intensity(brightness: int, max_intensity: int) -> int:
    """Map 1-255 to the usable range without darkening its lower end."""
    share = (brightness - 1) / 254
    return round(MIN_INTENSITY + share * (max_intensity - MIN_INTENSITY))


def intensity_to_brightness(intensity: int, max_intensity: int) -> int:
    """Map an intensity back to 1-255; 0 stays 0."""
    if intensity == 0:
        return 0
    share = (intensity - MIN_INTENSITY) / (max_intensity - MIN_INTENSITY)
    return _clamp(round(1 + share * 254), 1, 255)


def encode_change(
    current: LightState,
    target: LightState,
    intensity: int,
    pixel_effects: dict[str, AnyPixelEffect],
) -> list[bytes]:
    """Return the messages that turn the look of one state into another."""
    if replace(current, is_on=True) == target:
        return []
    is_only_dimmed = replace(current, is_on=True, intensity=target.intensity) == target
    effect = pixel_effects.get(target.effect or "")
    if is_only_dimmed and effect and not effect.includes_brightness:
        # Sending the whole effect again would restart its motion.
        return [encode_brightness(intensity)]
    return encode_look(target, intensity, pixel_effects)


def encode_look(
    state: LightState, intensity: int, pixel_effects: dict[str, AnyPixelEffect]
) -> list[bytes]:
    """Return the messages that apply the effect, color or white of a state."""
    if effect := pixel_effects.get(state.effect or ""):
        messages = [
            _encode(SETTER | command, fields)
            for command, fields in effect.encode(intensity)
        ]
        if not effect.includes_brightness:
            messages.append(encode_brightness(intensity))
        return messages
    if state.effect:
        return encode_effect(state.effect, intensity)
    if state.hue is not None and state.saturation is not None:
        return [encode_hue_saturation(state.hue, state.saturation, intensity)]
    if state.kelvin is not None:
        return [encode_color_temperature(state.kelvin, intensity, state.green_magenta)]
    return [encode_brightness(intensity)]


def _extract_payload(message: bytes) -> bytes | None:
    if len(message) != PAYLOAD_LENGTH + 1 or message[0] != SIDUS_OPCODE:
        return None
    payload = message[1:]
    if payload[0] != sum(payload[1:]) & 0xFF:
        return None
    return payload


def decode_battery_report(message: bytes) -> BatteryReport | None:
    """Return the battery state; None if the message is no battery report."""
    payload = _extract_payload(message)
    if payload is None or payload[9] & 0x7F != COMMAND_BATTERY:
        return None
    value = int.from_bytes(payload, "little")
    percentage = value >> 33 & 0x7F
    if percentage > 100:
        return None
    has_external_power = bool(value >> 56 & 0xFFFF)
    battery_voltage = value >> 40 & 0xFFFF
    if battery_voltage == 0:
        # On external power, the INFINIBAR PB12 reports zeros instead of its charge.
        return BatteryReport(None, None, has_external_power)
    return BatteryReport(
        percentage=percentage,
        runtime_minutes=value >> 24 & 0x1FF,
        has_external_power=has_external_power,
    )


def decode_report(
    message: bytes, previous: LightState, pixel_effects: dict[str, AnyPixelEffect]
) -> LightState | None:
    """Merge a status report into the previous state; None if it is no report."""
    payload = _extract_payload(message)
    if payload is None or payload[9] & SETTER:
        return None

    command = payload[9]
    value = int.from_bytes(payload, "little")
    if command == COMMAND_CCT:
        kelvin = (value >> 52 & 0x3FF) * 10
        if value >> 42 & 1:
            kelvin += 10000
        return LightState(
            is_on=bool(value >> 8 & 1),
            intensity=_clamp(value >> 62 & 0x3FF, 0, MAX_INTENSITY),
            kelvin=kelvin,
            green_magenta=_clamp((value >> 45 & 0x7F) - 10, -10, 10),
        )
    if command == COMMAND_HSI:
        return LightState(
            is_on=bool(value >> 8 & 1),
            intensity=_clamp(value >> 62 & 0x3FF, 0, MAX_INTENSITY),
            green_magenta=previous.green_magenta,
            hue=_clamp(value >> 53 & 0x1FF, 0, 360),
            saturation=_clamp(value >> 46 & 0x7F, 0, 100),
        )
    if command in (COMMAND_EFFECT, COMMAND_EFFECT_2):
        return _decode_effect_report(command, value, previous)
    if command in (COMMAND_PIXEL_EFFECT, COMMAND_PIXEL_COLOR):
        return _decode_pixel_report(command, value, previous, pixel_effects)
    return None


def _decode_pixel_report(
    command: int,
    value: int,
    previous: LightState,
    pixel_effects: dict[str, AnyPixelEffect],
) -> LightState:
    effect_id = value >> 64 & 0xFF
    matches = [
        name
        for name, effect in pixel_effects.items()
        if effect.command == command and effect.effect_id in (None, effect_id)
    ]
    # The report names only the type, which several effects can share.
    if previous.effect in matches:
        name = previous.effect
    else:
        name = matches[0] if matches else None
    return replace(previous, is_on=bool(value >> 8 & 1), effect=name)


def _decode_effect_report(command: int, value: int, previous: LightState) -> LightState:
    effect_id = value >> 64 & 0xFF
    is_first_generation = command == COMMAND_EFFECT
    is_stopped = (
        effect_id == EFFECT_OFF_ID if is_first_generation else not value >> 62 & 3
    )
    if is_stopped:
        return replace(previous, effect=None)

    for name, effect in EFFECTS.items():
        if (effect.command, effect.effect_id) != (command, effect_id):
            continue
        intensity = previous.intensity
        if effect.intensity_bit is not None:
            intensity = _clamp(value >> effect.intensity_bit & 0x3FF, 0, MAX_INTENSITY)
        is_on = bool(value >> 8 & 1) if is_first_generation else True
        return replace(previous, is_on=is_on, intensity=intensity, effect=name)
    return previous
