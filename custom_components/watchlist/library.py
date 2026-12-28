"""Lokale Verwaltung der Serien und Filme, gespeichert im Home-Assistant-Store."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any
from uuid import uuid4

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN,
    REFRESH_ENDED,
    REFRESH_RUNNING,
    SIGNAL_UPDATED,
    STATUS_WATCHED,
    STATUS_WATCHING,
    STATUS_WATCHLIST,
    STORAGE_KEY,
    STORAGE_VERSION,
    TYPE_MOVIE,
    TYPE_TV,
)
from .tmdb import Details, TmdbClient

_SAVE_DELAY = 1


def _error(key: str, **placeholders: str) -> ServiceValidationError:
    return ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key=key,
        translation_placeholders=placeholders or None,
    )


def _now() -> str:
    return dt_util.utcnow().isoformat()


def _today() -> str:
    return dt_util.now().date().isoformat()


def _watched_date(value: str) -> str | None:
    """„Gesehen am“ prüfen, ein leerer Text heißt ohne Datum."""
    if not value:
        return None
    parsed = dt_util.parse_date(value)
    if parsed is None:
        raise _error("date_invalid", date=value)
    if parsed > dt_util.now().date():
        raise _error("date_future")
    return parsed.isoformat()


@dataclass
class Title(Details):
    """Eine Serie oder ein Film mit den eigenen Angaben."""

    id: str = field(default_factory=lambda: uuid4().hex)
    status: str = STATUS_WATCHLIST
    # Zuletzt gesehene Folge
    season: int | None = None
    episode: int | None = None
    rating: int | None = None
    watched: str | None = None  # Datum JJJJ-MM-TT
    notes: str = ""
    added: str = field(default_factory=_now)
    status_changed: str = field(default_factory=_now)
    progress_changed: str | None = None
    refreshed: str = field(default_factory=_now)

    @property
    def position(self) -> tuple[int, int]:
        """Zuletzt gesehene Folge, (0, 0) ohne Fortschritt."""
        return (self.season or 0, self.episode or 0)

    @property
    def aired(self) -> tuple[int, int]:
        """Zuletzt erschienene Folge, (0, 0) wenn noch nichts erschienen ist."""
        return tuple(self.last_aired) if self.last_aired else (0, 0)

    @property
    def season_running(self) -> bool:
        """Kommen in der zuletzt erschienenen Staffel noch Folgen?"""
        if self.ended or not self.last_aired:
            return False
        season, episode = self.last_aired
        return self.next_air_season == season or episode < dict(self.seasons).get(season, 0)

    @property
    def up_to_date(self) -> bool:
        """Alle erschienenen Folgen gesehen."""
        return bool(self.last_aired) and self.position >= self.aired

    @property
    def next_episode(self) -> tuple[int, int] | None:
        """Die nächste bereits erschienene Folge."""
        season, episode = self.position
        for number, count in self.seasons:
            if number < season or (number == season and episode >= count):
                continue
            upcoming = (number, episode + 1 if number == season else 1)
            return upcoming if upcoming <= self.aired else None
        return None

    @property
    def hint(self) -> str | None:
        """Hinweis für die Kachel."""
        if self.media_type != TYPE_TV:
            return None
        if self.status == STATUS_WATCHED and self.aired > self.position:
            return "new_season" if self.aired[0] > self.position[0] else "new_episodes"
        if self.status == STATUS_WATCHING and self.up_to_date:
            return "up_to_date"
        return None

    def as_json(self) -> dict[str, Any]:
        """Für Panel und Service-Antworten, mit abgeleiteten Angaben."""
        following = self.next_episode
        return {
            **asdict(self),
            "next_episode": list(following) if following else None,
            "hint": self.hint,
        }


class WatchLibrary:
    """Hält alle Titel und speichert sie lokal."""

    def __init__(self, hass: HomeAssistant, client: TmdbClient) -> None:
        """Initialisieren."""
        self.hass = hass
        self.client = client
        # Fester Name: Die Daten überstehen ein Entfernen und erneutes Einrichten.
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._titles: dict[str, Title] = {}

    async def async_load(self) -> None:
        """Titel aus dem Speicher laden."""
        data = await self._store.async_load() or {}
        known = set(Title.__dataclass_fields__)
        self._titles = {
            raw["id"]: Title(**{k: v for k, v in raw.items() if k in known})
            for raw in data.get("titles", [])
        }

    @callback
    def _changed(self) -> None:
        self._store.async_delay_save(self._data_to_save, _SAVE_DELAY)
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)

    @callback
    def _data_to_save(self) -> dict[str, Any]:
        return {"titles": [asdict(title) for title in self._titles.values()]}

    async def async_flush(self) -> None:
        """Ausstehende Änderungen sofort speichern."""
        await self._store.async_save(self._data_to_save())

    # Lesen -----------------------------------------------------------

    @property
    def titles(self) -> list[Title]:
        """Alle Titel in Einfügereihenfolge."""
        return list(self._titles.values())

    def by_status(self, status: str) -> list[Title]:
        """Titel einer Liste."""
        return [t for t in self._titles.values() if t.status == status]

    def get(self, title_id: str) -> Title | None:
        """Titel per ID."""
        return self._titles.get(title_id)

    def get_tmdb(self, media_type: str, tmdb_id: int) -> Title | None:
        """Titel per TMDB-Kennung."""
        for title in self._titles.values():
            if title.media_type == media_type and title.tmdb_id == tmdb_id:
                return title
        return None

    def find(self, query: str) -> Title:
        """Titel per ID oder Name (auch Teil des Namens) finden."""
        query = query.strip()
        if query in self._titles:
            return self._titles[query]
        wanted = query.casefold()
        exact = [t for t in self._titles.values() if t.title.casefold() == wanted]
        matches = exact or [
            t for t in self._titles.values() if wanted and wanted in t.title.casefold()
        ]
        if len(matches) == 1:
            return matches[0]
        raise _error("title_ambiguous" if matches else "title_not_found", query=query)

    @property
    def current_series(self) -> Title | None:
        """Die zuletzt geschaute Serie."""
        return max(
            self.by_status(STATUS_WATCHING),
            key=lambda t: t.progress_changed or t.status_changed,
            default=None,
        )

    def watched_in_year(self, year: int, media_type: str) -> list[Title]:
        """In einem Jahr gesehene Titel."""
        return [
            t
            for t in self.by_status(STATUS_WATCHED)
            if t.media_type == media_type and t.watched and t.watched[:4] == str(year)
        ]

    # Ändern ----------------------------------------------------------

    @callback
    def add(
        self,
        details: Details,
        status: str,
        *,
        progress: tuple[int, int] | None = None,
        watched: str | None = None,
        rating: int | None = None,
    ) -> Title:
        """Titel hinzufügen. Ohne `watched` gilt heute, ein leerer Text heißt ohne Datum."""
        if existing := self.get_tmdb(details.media_type, details.tmdb_id):
            raise _error("title_exists", title=existing.title)
        title = Title(**asdict(details), rating=rating)
        self._apply_status(title, status)
        if progress:
            self._apply_progress(title, *progress)
        if watched is not None and status == STATUS_WATCHED:
            title.watched = _watched_date(watched)
        self._titles[title.id] = title
        self._changed()
        return title

    @callback
    def remove(self, title: Title) -> None:
        """Titel löschen."""
        self._titles.pop(title.id, None)
        self._changed()

    @callback
    def set_status(self, title: Title, status: str) -> None:
        """Titel von Hand in eine andere Liste verschieben."""
        if status != title.status:
            self._apply_status(title, status)
            self._changed()

    @callback
    def set_progress(self, title: Title, season: int, episode: int) -> None:
        """Zuletzt gesehene Folge eintragen (0, 0 setzt den Fortschritt zurück)."""
        self._apply_progress(title, season, episode)
        self._changed()

    def _apply_progress(self, title: Title, season: int, episode: int) -> None:
        if title.media_type != TYPE_TV:
            raise _error("series_only")
        if not season and not episode:
            title.season = title.episode = None
            if title.status == STATUS_WATCHED:
                self._move(title, STATUS_WATCHING)
            return
        if not 1 <= episode <= dict(title.seasons).get(season, 0):
            raise _error("episode_unknown", episode=f"S{season} F{episode}")
        title.season, title.episode = season, episode
        title.progress_changed = _now()
        done = title.up_to_date and not title.season_running
        self._move(title, STATUS_WATCHED if done else STATUS_WATCHING)

    @callback
    def advance(self, title: Title) -> None:
        """Eine Folge weiter."""
        if title.media_type != TYPE_TV:
            raise _error("series_only")
        following = title.next_episode
        if following is None:
            raise _error("no_next_episode", title=title.title)
        self.set_progress(title, *following)

    @callback
    def rate(self, title: Title, rating: int | None) -> None:
        """1 bis 5 Sterne setzen (None entfernt sie)."""
        title.rating = rating
        self._changed()

    @callback
    def set_notes(self, title: Title, notes: str) -> None:
        """Notizen setzen."""
        title.notes = notes
        self._changed()

    @callback
    def set_watched_date(self, title: Title, value: str) -> None:
        """„Gesehen am“ setzen, ein leerer Text löscht das Datum."""
        if title.status != STATUS_WATCHED:
            raise _error("date_only_watched")
        title.watched = _watched_date(value)
        self._changed()

    def _apply_status(self, title: Title, status: str) -> None:
        if title.media_type == TYPE_MOVIE and status == STATUS_WATCHING:
            raise _error("movie_not_watching")
        if status == STATUS_WATCHED and title.last_aired and not title.up_to_date:
            # Als gesehen markiert: Fortschritt auf die letzte erschienene Folge
            title.season, title.episode = title.last_aired
        self._move(title, status)

    def _move(self, title: Title, status: str) -> None:
        if title.status == status and (status != STATUS_WATCHED or title.watched):
            return
        title.status = status
        title.status_changed = _now()
        title.watched = _today() if status == STATUS_WATCHED else None

    # Abgleich mit TMDB -----------------------------------------------

    def due_for_refresh(self, now: datetime) -> list[Title]:
        """Titel, die mit TMDB abgeglichen werden sollten."""
        return [
            t
            for t in self._titles.values()
            if t.providers is None  # mit Version 0.1.0 hinzugefügt
            or now - datetime.fromisoformat(t.refreshed)
            >= (REFRESH_ENDED if t.ended or t.media_type == TYPE_MOVIE else REFRESH_RUNNING)
        ]

    @callback
    def mark_refreshed(self, title: Title) -> None:
        """Abgleich ohne neue Daten vermerken."""
        title.refreshed = _now()
        title.providers = title.providers or []
        self._changed()

    @callback
    def refresh(self, title: Title, details: Details) -> None:
        """Neue Angaben von TMDB übernehmen, eigene Angaben bleiben."""
        if title.id not in self._titles:
            return
        waiting = title.status == STATUS_WATCHING and title.up_to_date and title.season_running
        for key, value in asdict(details).items():
            setattr(title, key, value)
        title.refreshed = _now()
        if waiting and title.up_to_date and not title.season_running:
            # Die Staffel endete doch schon mit der zuletzt gesehenen Folge.
            self._move(title, STATUS_WATCHED)
        self._changed()


def get_library(hass: HomeAssistant) -> WatchLibrary:
    """Die Bibliothek der geladenen Integration."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data
    raise _error("not_loaded")
