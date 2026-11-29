"""Serve the Working Mode Lovelace card and load it on every dashboard.

The card ships inside the integration (frontend/mms-working-mode-card.js), so
users get it with the integration: no HACS frontend repo, no manual resource.
Imports are lazy so the rest of the integration (and its tests) never depend
on the http / frontend components being present.
"""
from __future__ import annotations

import json
from pathlib import Path

from .const import DOMAIN, LOGGER

CARD_FILENAME = "mms-working-mode-card.js"
CARD_URL = f"/{DOMAIN}/{CARD_FILENAME}"
_REGISTERED_KEY = f"{DOMAIN}_working_mode_card"


def _integration_version() -> str:
    try:
        manifest = Path(__file__).parent / "manifest.json"
        return json.loads(manifest.read_text()).get("version", "0")
    except Exception:  # noqa: BLE001 - cache-busting only
        return "0"


async def async_register_card(hass) -> None:
    """Register the card's static path and add it to the frontend once per HA run."""
    if hass.data.get(_REGISTERED_KEY):
        return
    if getattr(hass, "http", None) is None:
        return
    path = Path(__file__).parent / "frontend" / CARD_FILENAME
    if not path.is_file():
        LOGGER.warning("Working mode card file missing: %s", path)
        return
    try:
        try:
            from homeassistant.components.http import StaticPathConfig

            await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(path), True)])
        except ImportError:  # HA before 2024.7
            hass.http.register_static_path(CARD_URL, str(path), True)
        from homeassistant.components.frontend import add_extra_js_url

        # Version in the URL so a new integration release busts the browser cache.
        add_extra_js_url(hass, f"{CARD_URL}?v={_integration_version()}")
        hass.data[_REGISTERED_KEY] = True
        LOGGER.debug("Registered working mode card at %s", CARD_URL)
    except Exception as err:  # noqa: BLE001 - a missing card must never break setup
        LOGGER.warning("Could not register the working mode card: %s", err)
