"""Pixel effects: command 0x21, recorded from amaran Desktop with an INFINIBAR PB12.

A pixel effect consists of one message per color slot and a final message that
starts it. The brightness follows in a separate message.
"""

from __future__ import annotations

from dataclasses import dataclass

COMMAND_PIXEL_EFFECT = 0x21

_COLOR_SLOT = 0xD << 60
_START = 1 << 63
# Meaning unknown; amaran Desktop sends it with every color.
_SLOT_CONSTANT = 45 << 48
_BLACK = _SLOT_CONSTANT | 2 << 44
_WHITE_5600K = _SLOT_CONSTANT | 56 << 36 | 100 << 27

type HueSaturation = tuple[float, float]


@dataclass(frozen=True)
class PixelEffectType:
    """Recorded parameters of a pixel effect."""

    effect_id: int
    start_parameters: int
    color_count: int
    has_background: bool


PIXEL_EFFECT_TYPES = {
    "color_fade": PixelEffectType(0, 2 << 56 | 0x1190 << 40, 2, False),
    "color_cycle": PixelEffectType(1, 2 << 56 | 0x1050 << 40, 2, False),
    "one_pixel_chase": PixelEffectType(2, 1 << 56 | 0x2320 << 40, 1, True),
    "two_pixel_chase": PixelEffectType(3, 1 << 56 | 0x2320 << 40, 2, True),
    "three_pixel_chase": PixelEffectType(4, 1 << 56 | 0x2320 << 40, 3, True),
}


@dataclass(frozen=True)
class PixelEffect:
    """A pixel effect as the payload fields of its messages."""

    effect_id: int
    messages: tuple[int, ...]


def _encode_color(color: HueSaturation) -> int:
    hue, saturation = color
    return (
        _SLOT_CONSTANT | 1 << 44 | round(hue) << 35 | round(saturation) << 28 | 56 << 20
    )


def _build_effect(effect_type: PixelEffectType, slots: list[int]) -> PixelEffect:
    effect_id = effect_type.effect_id
    colors = [
        effect_id << 64 | _COLOR_SLOT | index << 56 | slot
        for index, slot in enumerate(slots)
    ]
    start = effect_id << 64 | _START | effect_type.start_parameters
    return PixelEffect(effect_id, (*colors, start))


def create_pixel_effect(
    type_name: str,
    colors: list[HueSaturation],
    background: HueSaturation | None = None,
) -> PixelEffect:
    """Create a pixel effect with own colors; no background means black."""
    effect_type = PIXEL_EFFECT_TYPES[type_name]
    slots = [_encode_color(color) for color in colors]
    if effect_type.has_background:
        slots.insert(0, _encode_color(background) if background else _BLACK)
    return _build_effect(effect_type, slots)


_GREEN, _BLUE, _RED = (120, 100), (240, 100), (360, 100)

PIXEL_EFFECTS: dict[str, PixelEffect] = {
    "Pixel: Color fade": _build_effect(
        PIXEL_EFFECT_TYPES["color_fade"], [_WHITE_5600K, _encode_color(_GREEN)]
    ),
    "Pixel: Color cycle": _build_effect(
        PIXEL_EFFECT_TYPES["color_cycle"], [_WHITE_5600K, _encode_color(_GREEN)]
    ),
    "Pixel: One pixel chase": create_pixel_effect("one_pixel_chase", [_GREEN], _GREEN),
    "Pixel: Two pixel chase": create_pixel_effect("two_pixel_chase", [_GREEN, _BLUE]),
    "Pixel: Three pixel chase": create_pixel_effect(
        "three_pixel_chase", [_GREEN, _BLUE, _RED]
    ),
    "Pixel: Rainbow": PixelEffect(7, (0x07_8B42_3200_0000_0000,)),
    "Pixel: Fire": PixelEffect(
        5,
        (
            0x05_E2D1_B464_3800_0000,
            0x05_D7D0_B406_4C80_0000,
            0x05_8050_0000_0000_0000,
        ),
    ),
}
