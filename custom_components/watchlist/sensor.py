"""Sensoren für Dashboards und Automationen."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from . import WatchlistConfigEntry
from .const import (
    DOMAIN,
    SIGNAL_NEW_USER,
    SIGNAL_UPDATED,
    STATUS_WATCHLIST,
    TYPE_MOVIE,
    TYPE_TV,
)
from .people import async_get_names

_POSTER_URL = "https://image.tmdb.org/t/p/w342"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WatchlistConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Sensoren für jede Person mit eigenen Listen anlegen."""
    await _async_migrate(hass, entry)

    async def add(*user_ids: str) -> None:
        names = await async_get_names(hass)
        async_add_entities(
            sensor
            for user_id in user_ids
            if (person := (user_id, names.get(user_id)))[1]
            for sensor in (
                CurrentSeriesSensor(entry, person, "current_series"),
                WatchlistSensor(entry, person, "watchlist"),
                WatchedThisYearSensor(entry, person, "series_this_year", TYPE_TV),
                WatchedThisYearSensor(entry, person, "movies_this_year", TYPE_MOVIE),
            )
        )

    @callback
    def new_user(user_id: str) -> None:
        entry.async_create_task(hass, add(user_id))

    entry.async_on_unload(async_dispatcher_connect(hass, SIGNAL_NEW_USER, new_user))
    await add(*entry.runtime_data.users)


async def _async_migrate(hass: HomeAssistant, entry: WatchlistConfigEntry) -> None:
    """Die Sensoren aus Version 0.2.0 gehören dem Besitzer und behalten ihre Entitäts-ID."""
    devices = dr.async_get(hass)
    old = (DOMAIN, entry.entry_id)
    device = next(
        (
            d
            for d in dr.async_entries_for_config_entry(devices, entry.entry_id)
            if old in d.identifiers
        ),
        None,
    )
    owner = await hass.auth.async_get_owner()
    if device is None or owner is None:
        return
    entities = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(entities, entry.entry_id):
        key = entity.unique_id.removeprefix(f"{entry.entry_id}_")
        entities.async_update_entity(
            entity.entity_id, new_unique_id=f"{entry.entry_id}_{owner.id}_{key}"
        )
    devices.async_update_device(
        device.id, new_identifiers={(DOMAIN, f"{entry.entry_id}_{owner.id}")}
    )


class WatchlistEntity(SensorEntity):
    """Gemeinsame Basis: Aktualisierung bei jeder Änderung."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: WatchlistConfigEntry, person: tuple[str, str], key: str) -> None:
        """Initialisieren."""
        self.library = entry.runtime_data
        self._user_id, name = person
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{self._user_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry.entry_id}_{self._user_id}")},
            name=f"{entry.title} {name}",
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
        title = self.library.current_series(self._user_id)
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
                "episode_name": self.library.episode_name(title, title.position),
                "next_episode_name": self.library.episode_name(title, following),
                "series_status": title.series_status,
                "next_air_date": title.next_air_date,
                "rating": title.rating,
            }
        self._attr_extra_state_attributes = attributes


class WatchlistSensor(WatchlistEntity):
    """Anzahl der Titel auf der Merkliste."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    @callback
    def _refresh(self) -> None:
        titles = self.library.by_status(self._user_id, STATUS_WATCHLIST)
        self._attr_native_value = len(titles)
        self._attr_extra_state_attributes = {"titles": [t.title for t in titles]}


class WatchedThisYearSensor(WatchlistEntity):
    """In diesem Jahr gesehene Serien oder Filme."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self, entry: WatchlistConfigEntry, person: tuple[str, str], key: str, media_type: str
    ) -> None:
        """Initialisieren."""
        super().__init__(entry, person, key)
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
        titles = self.library.watched_in_year(
            self._user_id, dt_util.now().year, self._media_type
        )
        self._attr_native_value = len(titles)
        self._attr_extra_state_attributes = {"titles": [t.title for t in titles]}
