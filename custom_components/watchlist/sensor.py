"""Sensoren für Dashboards und Automationen."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from . import WatchlistConfigEntry
from .const import DOMAIN, SIGNAL_UPDATED, STATUS_WATCHLIST, TYPE_MOVIE, TYPE_TV

_POSTER_URL = "https://image.tmdb.org/t/p/w342"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WatchlistConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Sensoren anlegen."""
    async_add_entities(
        [
            CurrentSeriesSensor(entry, "current_series"),
            WatchlistSensor(entry, "watchlist"),
            WatchedThisYearSensor(entry, "series_this_year", TYPE_TV),
            WatchedThisYearSensor(entry, "movies_this_year", TYPE_MOVIE),
        ]
    )


class WatchlistEntity(SensorEntity):
    """Gemeinsame Basis: Aktualisierung bei jeder Änderung."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: WatchlistConfigEntry, key: str) -> None:
        """Initialisieren."""
        self.library = entry.runtime_data
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        """Auf Änderungen hören."""
        self._refresh()
        self.async_on_remove(
            async_dispatcher_connect(self.hass, SIGNAL_UPDATED, self._handle_update)
        )

    @callback
    def _handle_update(self) -> None:
        self._refresh()
        self.async_write_ha_state()

    @callback
    def _refresh(self) -> None:
        raise NotImplementedError


class CurrentSeriesSensor(WatchlistEntity):
    """Die zuletzt geschaute Serie."""

    @callback
    def _refresh(self) -> None:
        title = self.library.current_series
        self._attr_native_value = title.title[:255] if title else None
        self._attr_entity_picture = (
            f"{_POSTER_URL}{title.poster_path}" if title and title.poster_path else None
        )
        attributes: dict[str, Any] = {}
        if title:
            following = title.next_episode
            attributes = {
                "title_id": title.id,
                "season": title.season,
                "episode": title.episode,
                "next_season": following[0] if following else None,
                "next_episode": following[1] if following else None,
                "next_air_date": title.next_air_date,
                "rating": title.rating,
            }
        self._attr_extra_state_attributes = attributes


class WatchlistSensor(WatchlistEntity):
    """Anzahl der Titel auf der Merkliste."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    @callback
    def _refresh(self) -> None:
        titles = self.library.by_status(STATUS_WATCHLIST)
        self._attr_native_value = len(titles)
        self._attr_extra_state_attributes = {"titles": [t.title for t in titles]}


class WatchedThisYearSensor(WatchlistEntity):
    """In diesem Jahr gesehene Serien oder Filme."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: WatchlistConfigEntry, key: str, media_type: str) -> None:
        """Initialisieren."""
        super().__init__(entry, key)
        self._media_type = media_type

    async def async_added_to_hass(self) -> None:
        """Zum Jahreswechsel neu zählen."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_track_time_change(self.hass, self._midnight, hour=0, minute=0, second=1)
        )

    @callback
    def _midnight(self, _now) -> None:
        self._handle_update()

    @callback
    def _refresh(self) -> None:
        titles = self.library.watched_in_year(dt_util.now().year, self._media_type)
        self._attr_native_value = len(titles)
        self._attr_extra_state_attributes = {"titles": [t.title for t in titles]}
