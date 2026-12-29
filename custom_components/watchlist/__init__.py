"""Sofaschaf: Serien und Filme in Home Assistant verwalten."""

from __future__ import annotations

import asyncio
from datetime import datetime
import logging
from pathlib import Path

import voluptuous as vol

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_KEY, Platform
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from .const import (
    APP_NAME,
    ATTR_ADD,
    ATTR_COMPANIONS,
    ATTR_DATE,
    ATTR_EPISODE,
    ATTR_MEDIA_TYPE,
    ATTR_NOTES,
    ATTR_PERSON,
    ATTR_RATING,
    ATTR_REMOVE,
    ATTR_SEASON,
    ATTR_STATUS,
    ATTR_TITLE,
    ATTR_TMDB_ID,
    DOMAIN,
    MEDIA_TYPES,
    REFRESH_CHECK_INTERVAL,
    REFRESH_PAUSE,
    SERVICE_ADD_TITLE,
    SERVICE_CHANGE_COMPANIONS,
    SERVICE_CHANGE_TAGS,
    SERVICE_GET_TITLES,
    SERVICE_NEXT_EPISODE,
    SERVICE_RATE,
    SERVICE_SET_NOTES,
    SERVICE_SET_PROGRESS,
    SERVICE_SET_STATUS,
    SERVICE_SET_WATCHED_DATE,
    STATUS_WATCHLIST,
    STATUSES,
)
from .library import Title, WatchLibrary, get_library
from .people import async_resolve_companions, async_resolve_user, user_of
from .tmdb import TmdbAuthError, TmdbClient, TmdbError, TmdbNotFoundError
from .websocket_api import async_setup as async_setup_websocket

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PANEL_URL_PATH = "watchlist"
PANEL_COMPONENT = "watchlist-panel"
STATIC_URL = "/watchlist_static"
FRONTEND_DIR = Path(__file__).parent / "frontend"

type WatchlistConfigEntry = ConfigEntry[WatchLibrary]

_PERSON = {vol.Optional(ATTR_PERSON): cv.entity_domain("person")}
_TITLE = {vol.Required(ATTR_TITLE): cv.string, **_PERSON}
_PERSONS = cv.entities_domain("person")
_NUMBER = vol.All(vol.Coerce(int), vol.Range(min=0))

ADD_TITLE_SCHEMA = vol.All(
    vol.Schema(
        {
            vol.Optional(ATTR_TITLE): cv.string,
            vol.Optional(ATTR_TMDB_ID): vol.All(vol.Coerce(int), vol.Range(min=1)),
            vol.Optional(ATTR_MEDIA_TYPE): vol.In(MEDIA_TYPES),
            vol.Optional(ATTR_STATUS, default=STATUS_WATCHLIST): vol.In(STATUSES),
            vol.Optional(ATTR_COMPANIONS, default=list): _PERSONS,
            **_PERSON,
        }
    ),
    cv.has_at_least_one_key(ATTR_TITLE, ATTR_TMDB_ID),
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Aktionen, WebSocket-Befehle und Panel-Dateien registrieren."""
    async_setup_websocket(hass)
    if hass.http is not None:
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_URL, str(FRONTEND_DIR), cache_headers=False)]
        )

    async def add_title(call: ServiceCall) -> ServiceResponse:
        library = get_library(hass)
        user_id = await async_resolve_user(hass, library, call.data.get(ATTR_PERSON), call.context)
        companions = await async_resolve_companions(hass, library, call.data[ATTR_COMPANIONS])
        media_type = call.data.get(ATTR_MEDIA_TYPE)
        tmdb_id = call.data.get(ATTR_TMDB_ID)
        try:
            if tmdb_id is None:
                query = call.data[ATTR_TITLE]
                results = await library.client.async_search(query, media_type)
                if not results:
                    raise ServiceValidationError(
                        translation_domain=DOMAIN,
                        translation_key="tmdb_no_result",
                        translation_placeholders={"query": query},
                    )
                tmdb_id, media_type = results[0].tmdb_id, results[0].media_type
            elif media_type is None:
                raise ServiceValidationError(
                    translation_domain=DOMAIN, translation_key="media_type_missing"
                )
            details = await library.client.async_details(media_type, tmdb_id)
        except TmdbError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="tmdb_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        title = library.add(user_id, details, call.data[ATTR_STATUS], companions=companions)
        return {"title": library.as_json(title)}

    async def change_companions(call: ServiceCall) -> ServiceResponse:
        library = get_library(hass)
        user_id = await async_resolve_user(hass, library, call.data.get(ATTR_PERSON), call.context)
        added = await async_resolve_companions(hass, library, call.data.get(ATTR_ADD, ()))
        gone = [user_of(hass, person) for person in call.data.get(ATTR_REMOVE, ())]
        title = library.find(user_id, call.data[ATTR_TITLE])
        library.set_companions(title, [u for u in (*title.companions, *added) if u not in gone])
        return {"title": library.as_json(title)}

    async def get_titles(call: ServiceCall) -> ServiceResponse:
        library = get_library(hass)
        user_id = await async_resolve_user(hass, library, call.data.get(ATTR_PERSON), call.context)
        return {
            "titles": [
                library.summary(title)
                for title in library.titles_of(user_id)
                if title.status == call.data.get(ATTR_STATUS, title.status)
                and title.media_type == call.data.get(ATTR_MEDIA_TYPE, title.media_type)
            ]
        }

    def on_title(action):
        """Aktion, die einen vorhandenen Titel ändert und ihn zurückgibt."""

        async def handler(call: ServiceCall) -> ServiceResponse:
            library = get_library(hass)
            user_id = await async_resolve_user(
                hass, library, call.data.get(ATTR_PERSON), call.context
            )
            title = library.find(user_id, call.data[ATTR_TITLE])
            action(library, title, call.data)
            return {"title": library.as_json(title)}

        return handler

    for name, handler, schema in (
        (SERVICE_ADD_TITLE, add_title, ADD_TITLE_SCHEMA),
        (
            SERVICE_SET_STATUS,
            on_title(lambda lib, title, data: lib.set_status(title, data[ATTR_STATUS])),
            vol.Schema({**_TITLE, vol.Required(ATTR_STATUS): vol.In(STATUSES)}),
        ),
        (
            SERVICE_SET_PROGRESS,
            on_title(
                lambda lib, title, data: lib.set_progress(
                    title, data[ATTR_SEASON], data[ATTR_EPISODE]
                )
            ),
            vol.Schema(
                {
                    **_TITLE,
                    vol.Required(ATTR_SEASON): _NUMBER,
                    vol.Required(ATTR_EPISODE): _NUMBER,
                }
            ),
        ),
        (
            SERVICE_NEXT_EPISODE,
            on_title(lambda lib, title, data: lib.advance(title)),
            vol.Schema(_TITLE),
        ),
        (
            SERVICE_RATE,
            on_title(lambda lib, title, data: lib.rate(title, data[ATTR_RATING] or None)),
            vol.Schema(
                {
                    **_TITLE,
                    vol.Required(ATTR_RATING): vol.All(
                        vol.Coerce(int), vol.Range(min=0, max=5)
                    ),
                }
            ),
        ),
        (
            SERVICE_SET_WATCHED_DATE,
            on_title(lambda lib, title, data: lib.set_watched_date(title, data[ATTR_DATE])),
            vol.Schema({**_TITLE, vol.Required(ATTR_DATE): cv.string}),
        ),
        (
            SERVICE_SET_NOTES,
            on_title(lambda lib, title, data: lib.set_notes(title, data[ATTR_NOTES])),
            vol.Schema(
                {
                    **_TITLE,
                    vol.Required(ATTR_NOTES): vol.All(cv.string, vol.Length(max=10000)),
                }
            ),
        ),
        (
            SERVICE_CHANGE_TAGS,
            on_title(
                lambda lib, title, data: lib.change_tags(
                    title, data.get(ATTR_ADD, ()), data.get(ATTR_REMOVE, ())
                )
            ),
            vol.All(
                vol.Schema(
                    {
                        **_TITLE,
                        vol.Optional(ATTR_ADD): vol.All(cv.ensure_list, [cv.string]),
                        vol.Optional(ATTR_REMOVE): vol.All(cv.ensure_list, [cv.string]),
                    }
                ),
                cv.has_at_least_one_key(ATTR_ADD, ATTR_REMOVE),
            ),
        ),
        (
            SERVICE_CHANGE_COMPANIONS,
            change_companions,
            vol.All(
                vol.Schema(
                    {
                        **_TITLE,
                        vol.Optional(ATTR_ADD): _PERSONS,
                        vol.Optional(ATTR_REMOVE): _PERSONS,
                    }
                ),
                cv.has_at_least_one_key(ATTR_ADD, ATTR_REMOVE),
            ),
        ),
    ):
        hass.services.async_register(
            DOMAIN,
            name,
            handler,
            schema=schema,
            supports_response=SupportsResponse.OPTIONAL,
        )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_TITLES,
        get_titles,
        schema=vol.Schema(
            {
                vol.Optional(ATTR_STATUS): vol.In(STATUSES),
                vol.Optional(ATTR_MEDIA_TYPE): vol.In(MEDIA_TYPES),
                **_PERSON,
            }
        ),
        supports_response=SupportsResponse.ONLY,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: WatchlistConfigEntry) -> bool:
    """Integration einrichten."""
    library = WatchLibrary(hass, entry, TmdbClient(hass, entry.data[CONF_API_KEY]))
    await library.async_load()
    entry.runtime_data = library
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    lock = asyncio.Lock()

    async def refresh(_now: datetime | None = None) -> None:
        if not lock.locked():
            async with lock:
                await _async_refresh(hass, entry)

    entry.async_on_unload(
        async_track_time_interval(
            hass, refresh, REFRESH_CHECK_INTERVAL, cancel_on_shutdown=True
        )
    )
    entry.async_create_background_task(hass, refresh(), f"{DOMAIN}_refresh")

    if hass.http is not None and PANEL_URL_PATH not in hass.data.get(
        frontend.DATA_PANELS, {}
    ):
        version = str((await async_get_integration(hass, DOMAIN)).version)
        await panel_custom.async_register_panel(
            hass,
            frontend_url_path=PANEL_URL_PATH,
            webcomponent_name=PANEL_COMPONENT,
            sidebar_title=APP_NAME,
            sidebar_icon="mdi:television-classic",
            module_url=f"{STATIC_URL}/watchlist-panel.js?v={version}",
            config={"version": version, "name": APP_NAME},
            require_admin=False,
        )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: WatchlistConfigEntry) -> bool:
    """Integration entladen."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.async_flush()
    frontend.async_remove_panel(hass, PANEL_URL_PATH, warn_if_unknown=False)
    return True


async def _async_refresh(hass: HomeAssistant, entry: WatchlistConfigEntry) -> None:
    """Fällige Serien mit TMDB abgleichen."""
    library = entry.runtime_data
    due: list[Title] = library.due_for_refresh(dt_util.utcnow())
    # Derselbe Titel bei mehreren Personen braucht nur eine Abfrage.
    for title in {(t.media_type, t.tmdb_id): t for t in due}.values():
        try:
            details = await library.client.async_details(title.media_type, title.tmdb_id)
        except TmdbAuthError:
            entry.async_start_reauth(hass)
            return
        except TmdbNotFoundError:
            library.mark_refreshed(title)
        except TmdbError as err:
            _LOGGER.warning("Abgleich abgebrochen, neuer Versuch in einer Stunde: %s", err)
            return
        else:
            library.refresh(title, details)
        await asyncio.sleep(REFRESH_PAUSE)
