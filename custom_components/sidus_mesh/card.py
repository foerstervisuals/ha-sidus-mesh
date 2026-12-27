"""Dashboard card that is served together with the integration."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import DOMAIN

CARD_FOLDER = Path(__file__).parent / "frontend"


async def async_register_card(hass: HomeAssistant) -> None:
    """Load the card in every dashboard."""
    integration = await async_get_integration(hass, DOMAIN)
    # The version makes browsers load the new files after an update.
    url = f"/{DOMAIN}/{integration.version}"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(url, str(CARD_FOLDER))]
    )
    add_extra_js_url(hass, f"{url}/sidus-mixer.js")
