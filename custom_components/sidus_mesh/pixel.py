"""Pixel effects: command 0x21, recorded from amaran Desktop with an INFINIBAR PB12.

A pixel effect consists of one message per color slot and a final message that
starts it.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

COMMAND_PIXEL_EFFECT = 0x21

DEFAULT_SPEED = 100
MAX_SPEED = 640
DIRECTIONS = {"left": 0, "right": 1, "loop": 2}
LENGTHS = {"short": 0, "medium": 1, "long": 2}
TRANSITIONS = {"step": 0, "smooth": 1}
DEFAULT_DURATION = 2

_COLOR_SLOT = 0xD << 60
_START = 1 << 63
_INTENSITY_BIT = 46
_MODE_HUE_SATURATION = 1 << 44
_MODE_BLACK = 2 << 44
_SPEED_WIDTH = 10
_LENGTH_BIT = 56
_COLOR_COUNT_BIT = 56
_DURATION_BIT = 42
_TRANSITION_BIT = 40
_DOUBLE_CHASE = 1 << 58

type HueSaturation = tuple[float, float]


@dataclass(frozen=True)
class PixelEffectType:
    """Layout and recorded parameters of a pixel effect.

    The direction follows directly after the ten bits of the speed. Color cycle
    has a duration in tenths of a second in place of the speed.
    """

    effect_id: int
    start_parameters: int
    color_counts: tuple[int, ...]
    speed_bit: int
    is_chase: bool = False
    has_speed: bool = True

    @property
    def directions(self) -> tuple[str, ...]:
        """Return the supported directions."""
        return tuple(DIRECTIONS) if self.is_chase else ("left", "right")


PIXEL_EFFECT_TYPES = {
    "color_fade": PixelEffectType(0, 0, (2, 3, 4), 42),
    "color_cycle": PixelEffectType(1, 0, (2, 3, 4), 42, has_speed=False),
    "one_pixel_chase": PixelEffectType(2, 0, (1, 2), 43, is_chase=True),
    "two_pixel_chase": PixelEffectType(3, 0, (2,), 43, is_chase=True),
    "three_pixel_chase": PixelEffectType(4, 0, (3,), 43, is_chase=True),
    "rainbow": PixelEffectType(7, 0xB40 << 48, (0,), 39),
}


def is_double_chase(type_name: str, color_count: int) -> bool:
    """Return whether the colors make a one pixel chase a double chase."""
    return type_name == "one_pixel_chase" and color_count == 2


@dataclass(frozen=True)
class ColorSlot:
    """A color and its share of the brightness of the light."""

    fields: int
    brightness: float = 1

    def encode(self, intensity: int) -> int:
        """Return the slot at the given intensity of the light."""
        return self.fields | round(intensity * self.brightness) << _INTENSITY_BIT


@dataclass(frozen=True)
class PixelEffect:
    """A pixel effect that can be sent at any intensity and speed."""

    effect_id: int
    slots: tuple[ColorSlot, ...]
    start: int
    speed_bit: int | None = None
    speed: int = DEFAULT_SPEED
    has_fixed_speed: bool = False

    command = COMMAND_PIXEL_EFFECT
    includes_brightness = False

    def with_speed(self, speed: int) -> PixelEffect:
        """Return the effect with a speed in cm/s, unless it has its own."""
        return self if self.has_fixed_speed else replace(self, speed=speed)

    def encode(self, intensity: int) -> list[tuple[int, int]]:
        """Return commands and payload fields of all messages."""
        colors = [
            _COLOR_SLOT | index << 56 | slot.encode(intensity)
            for index, slot in enumerate(self.slots)
        ]
        start = _START | self.start
        if self.speed_bit is not None:
            start |= self.speed << self.speed_bit
        return [
            (self.command, self.effect_id << 64 | fields) for fields in (*colors, start)
        ]


@dataclass(frozen=True)
class RecordedPixelEffect(PixelEffect):
    """An effect with unknown fields that is sent exactly as recorded."""

    recorded: tuple[int, ...] = ()

    def encode(self, intensity: int) -> list[tuple[int, int]]:
        """Return the command with the recorded payload fields."""
        return [(self.command, fields) for fields in self.recorded]


def _create_color(color: HueSaturation, brightness: float = 1) -> ColorSlot:
    hue, saturation = color
    fields = (
        _MODE_HUE_SATURATION | round(hue) << 35 | round(saturation) << 28 | 56 << 20
    )
    return ColorSlot(fields, brightness)


_BLACK = ColorSlot(_MODE_BLACK)
_WHITE_5600K = ColorSlot(56 << 36 | 100 << 27)


def _build_effect(
    type_name: str,
    slots: list[ColorSlot],
    speed: int | None = None,
    direction: str = "right",
    parameters: int = 0,
) -> PixelEffect:
    effect_type = PIXEL_EFFECT_TYPES[type_name]
    if not effect_type.is_chase:
        parameters |= len(slots) << _COLOR_COUNT_BIT
    direction_bit = effect_type.speed_bit + _SPEED_WIDTH
    return PixelEffect(
        effect_type.effect_id,
        tuple(slots),
        effect_type.start_parameters
        | DIRECTIONS[direction] << direction_bit
        | parameters,
        effect_type.speed_bit if effect_type.has_speed else None,
        speed or DEFAULT_SPEED,
        speed is not None,
    )


def _encode_cycle(duration: float, transition: str) -> int:
    return (
        round(duration * 10) << _DURATION_BIT
        | TRANSITIONS[transition] << _TRANSITION_BIT
    )


def create_pixel_effect(
    type_name: str,
    colors: list[HueSaturation],
    background: HueSaturation | None = None,
    background_brightness: float = 100,
    speed: int | None = None,
    direction: str = "right",
    length: str = "medium",
    duration: float = DEFAULT_DURATION,
    transition: str = "step",
) -> PixelEffect:
    """Create a pixel effect with own colors; no background means black."""
    slots = [_create_color(color) for color in colors]
    parameters = 0
    if type_name == "color_cycle":
        parameters = _encode_cycle(duration, transition)
    if PIXEL_EFFECT_TYPES[type_name].is_chase:
        parameters = LENGTHS[length] << _LENGTH_BIT
        if is_double_chase(type_name, len(colors)):
            parameters |= _DOUBLE_CHASE
        slots.insert(
            0,
            _create_color(background, background_brightness / 100)
            if background
            else _BLACK,
        )
    return _build_effect(type_name, slots, speed, direction, parameters)


_GREEN, _BLUE, _RED = (120, 100), (240, 100), (360, 100)

PIXEL_EFFECTS: dict[str, PixelEffect] = {
    "Pixel: Color fade": _build_effect(
        "color_fade", [_WHITE_5600K, _create_color(_GREEN)]
    ),
    "Pixel: Color cycle": _build_effect(
        "color_cycle",
        [_WHITE_5600K, _create_color(_GREEN)],
        parameters=_encode_cycle(DEFAULT_DURATION, "step"),
    ),
    "Pixel: One pixel chase": create_pixel_effect("one_pixel_chase", [_GREEN]),
    "Pixel: Two pixel chase": create_pixel_effect("two_pixel_chase", [_GREEN, _BLUE]),
    "Pixel: Three pixel chase": create_pixel_effect(
        "three_pixel_chase", [_GREEN, _BLUE, _RED]
    ),
    "Pixel: Rainbow": create_pixel_effect("rainbow", []),
    "Pixel: Fire": RecordedPixelEffect(
        5,
        (),
        0,
        recorded=(
            0x05_E2D1_B464_3800_0000,
            0x05_D7D0_B406_4C80_0000,
            0x05_8050_0000_0000_0000,
        ),
    ),
}
