"""Constants for the Sidus Mesh integration."""

from datetime import timedelta

DOMAIN = "sidus_mesh"

ATTR_DMX_EFFECTS = "dmx_effects"
ATTR_EDITABLE_EFFECTS = "editable_effects"

CONF_ANIMATION = "animation"
CONF_APP_KEY = "app_key"
CONF_BATTERY = "battery"
CONF_COLOR = "color"
CONF_EFFECTS = "effects"
CONF_HOLD_PEAKS = "hold_peaks"
CONF_INITIAL_SEQUENCE = "initial_sequence"
CONF_MAX_KELVIN = "max_kelvin"
CONF_MIN_KELVIN = "min_kelvin"
CONF_NET_KEY = "net_key"
CONF_NODE_ADDRESS = "node_address"
CONF_BACKGROUND = "background"
CONF_BACKGROUND_BRIGHTNESS = "background_brightness"
CONF_COLORS = "colors"
CONF_DIRECTION = "direction"
CONF_DMX = "dmx"
CONF_DMX_ADDRESS = "dmx_address"
CONF_DURATION = "duration"
CONF_FREQUENCY = "frequency"
CONF_LENGTH = "length"
CONF_MIN_BRIGHTNESS = "min_brightness"
CONF_PAUSE = "pause"
CONF_PIXELS = "pixels"
CONF_PIXEL_EFFECTS = "pixel_effects"
CONF_SPEED = "speed"
CONF_TRANSITION = "transition"
CONF_SOURCE_ADDRESS = "source_address"

APP_SOURCE_ADDRESS = 0x0001
DEFAULT_SOURCE_ADDRESS = 0x7E10

POLL_INTERVAL = timedelta(seconds=30)
CONF_UNIVERSE = "universe"
