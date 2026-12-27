"""Dashboard card that is served together with the integration."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import DOMAIN

CARD_URL = f"/{DOMAIN}/sidus-mixer.js"
CARD_PATH = Path(__file__).parent / "frontend" / "sidus-mixer.js"


async def async_register_card(hass: HomeAssistant) -> None:
    """Load the card in every dashboard."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(CARD_PATH))]
    )
    integration = await async_get_integration(hass, DOMAIN)
    # The version makes browsers load the new file after an update.
    add_extra_js_url(hass, f"{CARD_URL}?v={integration.version}")
