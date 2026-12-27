"""Free pixel patterns: commands 0x23, 0x24 and 0x26, recorded from Sidus Link.

Every distinct color takes one message with a mask of the pixels that show it.
"""

from __future__ import annotations

from dataclasses import dataclass

from .pixel import PixelEffect

COMMAND_PIXEL_COLOR = 0x23
COMMAND_PIXEL_ANIMATION = 0x24
COMMAND_PIXEL_GRID = 0x26

PIXEL_COUNT = 32
ANIMATIONS = {"flash": 0, "flicker": 1, "breathe": 2}

_HUE_SATURATION = 1 << 34
_STATIC = 1 << 35
_MASK_BIT = 40
_GRID_BIT = 63
# Meaning unknown; Sidus Link sends it with every animation.
_ANIMATION_CONSTANT = 1 << 31
# Codes up to 9 stand for tenths, so whole numbers start at 10.
_WHOLE_NUMBER_OFFSET = 9

type PatternColor = tuple[float, float, float]


@dataclass(frozen=True)
class PixelAnimation:
    """Animation that makes every pixel of a pattern blink on its own."""

    mode: str
    duration: tuple[int, int]
    pause: tuple[int, int]
    frequency: tuple[int, int]
    min_brightness: int

    def encode(self) -> int:
        """Return the payload fields."""
        fields = _ANIMATION_CONSTANT | self.min_brightness << 24
        fields |= ANIMATIONS[self.mode] << 70
        for bit, (low, high) in (
            (32, self.frequency),
            (42, self.pause),
            (56, self.duration),
        ):
            width = 5 if bit == 32 else 7
            fields |= (high + _WHOLE_NUMBER_OFFSET) << bit
            fields |= (low + _WHOLE_NUMBER_OFFSET) << bit + width
        return fields


@dataclass(frozen=True)
class PixelPattern:
    """Colors of all pixels as hue, saturation and brightness in percent."""

    pixels: tuple[PatternColor, ...]
    animation: PixelAnimation | None = None

    command = COMMAND_PIXEL_COLOR
    effect_id = None
    includes_brightness = True

    def with_speed(self, _speed: int) -> PixelPattern:
        """Return the pattern unchanged, because it has no motion."""
        return self

    def encode(self, intensity: int) -> list[tuple[int, int]]:
        """Return commands and payload fields of all messages."""
        masks: dict[PatternColor, int] = {}
        for index, color in enumerate(self.pixels):
            masks[color] = masks.get(color, 0) | 1 << PIXEL_COUNT - 1 - index
        colors = [
            _encode_color(color, intensity) | mask << _MASK_BIT
            for color, mask in masks.items()
        ]
        messages = [
            (COMMAND_PIXEL_COLOR, _encode_color(self.pixels[0], intensity)),
            (COMMAND_PIXEL_GRID, PIXEL_COUNT << _GRID_BIT),
            *((COMMAND_PIXEL_COLOR, color) for color in colors),
        ]
        if self.animation:
            messages.append((COMMAND_PIXEL_ANIMATION, self.animation.encode()))
        return messages


type AnyPixelEffect = PixelEffect | PixelPattern


def _encode_color(color: PatternColor, intensity: int) -> int:
    hue, saturation, brightness = color
    return (
        _STATIC
        | _HUE_SATURATION
        | round(intensity * brightness / 100) << 24
        | round(hue) << 15
        | round(saturation) << 8
    )
