"""Lokale Verwaltung der Serien und Filme, gespeichert im Home-Assistant-Store."""

from __future__ import annotations

from collections.abc import Iterable
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from datetime import datetime
import logging
from typing import Any
from uuid import uuid4

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    DEFAULT_TAGS,
    DOMAIN,
    MAX_TAG_LENGTH,
    REFRESH_ENDED,
    REFRESH_RUNNING,
    SERIES_ENDED,
    SERIES_RUNNING,
    SIGNAL_NEW_USER,
    SIGNAL_UPDATED,
    STATUS_DROPPED,
    STATUS_WATCHED,
    STATUS_WATCHING,
    STATUS_WATCHLIST,
    STORAGE_KEY,
    STORAGE_VERSION,
    TYPE_MOVIE,
    TYPE_TV,
)
from .tmdb import Details, TmdbClient, TmdbError, TmdbNotFoundError

_LOGGER = logging.getLogger(__name__)

_SAVE_DELAY = 1

# Was „Eine Folge weiter“ ändert und „Rückgängig“ wiederherstellt
_WATCH_STATE = (
    "status",
    "season",
    "episode",
    "watched",
    "earlier",
    "status_changed",
    "progress_changed",
    "last_watched",
)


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


def _tag_name(value: str) -> str:
    name = " ".join(value.split())
    if not name or len(name) > MAX_TAG_LENGTH:
        raise _error("tag_invalid", length=str(MAX_TAG_LENGTH))
    return name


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


def _moment_of(day: str | None) -> str | None:
    """Zeitpunkt zu einem von Hand eingetragenen Tag: heute jetzt, sonst mittags."""
    if day is None or day == _today():
        return day and _now()
    noon = datetime.fromisoformat(f"{day}T12:00:00").replace(tzinfo=dt_util.get_default_time_zone())
    return dt_util.as_utc(noon).isoformat()


@dataclass
class Title(Details):
    """Eine Serie oder ein Film in den Listen einer Person."""

    user_id: str = ""
    id: str = field(default_factory=lambda: uuid4().hex)
    status: str = STATUS_WATCHLIST
    # Zuletzt gesehene Folge
    season: int | None = None
    episode: int | None = None
    rating: int | None = None
    watched: str | None = None  # Datum JJJJ-MM-TT
    earlier: list[str] = field(default_factory=list)  # frühere „Gesehen am“-Daten
    companions: list[str] = field(default_factory=list)  # Benutzer, die mitschauen
    notes: str = ""
    tags: list[str] = field(default_factory=list)
    added: str = field(default_factory=_now)
    status_changed: str = field(default_factory=_now)
    progress_changed: str | None = None
    last_watched: str | None = None  # zuletzt „Eine Folge weiter“ oder von Hand eingetragen
    # Zuletzt erschienene Folge bei der letzten eigenen Änderung: Erst was danach erscheint, ist neu
    noticed: list[int] | None = None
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
    def remaining(self) -> tuple[int, int]:
        """Erschienene, noch nicht gesehene Folgen der angefangenen Staffel und weitere Staffeln."""
        season, episode = self.position
        last_season, last_episode = self.aired
        count = last_episode if season == last_season else dict(self.seasons).get(season, 0)
        later = sum(season < number <= last_season for number, _ in self.seasons)
        return (max(count - episode, 0), later)

    @property
    def last_seen(self) -> str | None:
        """Tag, an dem zuletzt etwas davon gesehen wurde, None ohne Datum."""
        if self.status == STATUS_WATCHED:
            return self.watched
        if self.status in (STATUS_WATCHING, STATUS_DROPPED) and self.last_watched:
            moment = datetime.fromisoformat(self.last_watched)
            return dt_util.as_local(moment).date().isoformat()
        return None

    @property
    def hint(self) -> str | None:
        """Hinweis für die Kachel."""
        if self.media_type != TYPE_TV:
            return None
        if self.status == STATUS_WATCHED:
            known = max(self.position, tuple(self.noticed or (0, 0)))
            if self.aired > known:
                return "new_season" if self.aired[0] > known[0] else "new_episodes"
        if self.status == STATUS_WATCHING and self.up_to_date:
            return "up_to_date"
        return None

    @property
    def finished(self) -> list[str]:
        """Alle Tage, an denen der Titel zu Ende gesehen wurde."""
        return sorted({*self.earlier, *([self.watched] if self.watched else [])})


class _Store(Store[dict[str, Any]]):
    """Speicher mit Übernahme der Daten aus älteren Versionen."""

    async def _async_migrate_func(
        self, old_major_version: int, old_minor_version: int, old_data: dict[str, Any]
    ) -> dict[str, Any]:
        """Bis Version 0.2.0 gab es nur eine Liste. Sie gehört dem Besitzer."""
        if old_data.get("titles"):
            owner = await self.hass.auth.async_get_owner()
            if owner is None:
                raise HomeAssistantError("Home Assistant hat keinen Besitzer für die Listen")
            old_data = {
                **old_data,
                "titles": [{**raw, "user_id": owner.id} for raw in old_data["titles"]],
            }
        return old_data


class WatchLibrary:
    """Hält die Titel aller Personen und speichert sie lokal."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: TmdbClient) -> None:
        """Initialisieren."""
        self.hass = hass
        self.client = client
        self._entry = entry
        # Fester Name: Die Daten überstehen ein Entfernen und erneutes Einrichten.
        self._store = _Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._titles: dict[str, Title] = {}
        # Benutzer mit eigenen Listen, auch wenn sie gerade leer sind
        self._users: list[str] = []
        # Tags je Benutzer, auch die gerade nicht vergebenen
        self._tags: dict[str, list[str]] = {}
        # Folgentitel: {TMDB-Kennung: {Staffel: [Titel]}}, Schlüssel als Text wegen JSON
        self._names: dict[str, dict[str, list[str]]] = {}
        self._stale_names: set[tuple[int, int]] = set()
        self._loading_names = False
        # Letztes „Eine Folge weiter“ je Benutzer: {Titel-ID: (Stand vorher, Stand nachher)}
        self._undo: dict[str, dict[str, tuple[dict[str, Any], dict[str, Any]]]] = {}

    async def async_load(self) -> None:
        """Titel aus dem Speicher laden."""
        data = await self._store.async_load() or {}
        known = set(Title.__dataclass_fields__)
        self._titles = {
            raw["id"]: Title(**{k: v for k, v in raw.items() if k in known})
            for raw in data.get("titles", [])
        }
        for raw in data.get("titles", []):
            if "last_watched" not in raw and raw.get("status") == STATUS_WATCHING:
                # Bis Version 0.3.0 nicht gespeichert: die letzte Änderung am Fortschritt gilt.
                self._titles[raw["id"]].last_watched = raw.get("progress_changed")
            if raw.get("incomplete") and raw.get("status") == STATUS_WATCHED:
                # In Version 0.5.0 blieben zurückgestellte Serien unter „Gesehen“.
                self._move(self._titles[raw["id"]], STATUS_WATCHING)
            if raw.get("status") == "paused":
                # Bis Version 0.7.0 gab es die Liste „Nicht zu Ende gesehen“.
                self._titles[raw["id"]].status = STATUS_WATCHING
        # Gelöschte Benutzer schauen nicht mehr mit.
        existing = {user.id for user in await self.hass.auth.async_get_users()}
        for title in self._titles.values():
            title.companions = [u for u in title.companions if u in existing]
        self._users = list(
            dict.fromkeys([*data.get("users", []), *(t.user_id for t in self._titles.values())])
        )
        self._tags = data.get("tags", {})
        self._names = data.get("episode_names", {})
        self._load_names()

    @callback
    def _changed(self) -> None:
        self._store.async_delay_save(self._data_to_save, _SAVE_DELAY)
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)
        self._load_names()

    @callback
    def _data_to_save(self) -> dict[str, Any]:
        series = {str(t.tmdb_id) for t in self._titles.values() if t.media_type == TYPE_TV}
        return {
            "titles": [asdict(title) for title in self._titles.values()],
            "users": self._users,
            "tags": self._tags,
            "episode_names": {k: v for k, v in self._names.items() if k in series},
        }

    async def async_flush(self) -> None:
        """Ausstehende Änderungen sofort speichern."""
        await self._store.async_save(self._data_to_save())

    # Lesen -----------------------------------------------------------

    @property
    def users(self) -> list[str]:
        """Benutzer mit eigenen Listen."""
        return list(self._users)

    @property
    def titles(self) -> list[Title]:
        """Die Titel aller Personen in Einfügereihenfolge."""
        return list(self._titles.values())

    def titles_of(self, user_id: str) -> list[Title]:
        """Titel einer Person."""
        return [t for t in self._titles.values() if t.user_id == user_id]

    def by_status(self, user_id: str, status: str) -> list[Title]:
        """Eine Liste einer Person."""
        return [t for t in self.titles_of(user_id) if t.status == status]

    def get_tmdb(self, user_id: str, media_type: str, tmdb_id: int) -> Title | None:
        """Titel einer Person per TMDB-Kennung."""
        for title in self.titles_of(user_id):
            if title.media_type == media_type and title.tmdb_id == tmdb_id:
                return title
        return None

    def find(self, user_id: str, query: str) -> Title:
        """Titel einer Person per ID oder Name (auch Teil des Namens) finden."""
        query = query.strip()
        titles = self.titles_of(user_id)
        wanted = query.casefold()
        matches = (
            [t for t in titles if t.id == query]
            or [t for t in titles if t.title.casefold() == wanted]
            or [t for t in titles if wanted and wanted in t.title.casefold()]
        )
        if len(matches) == 1:
            return matches[0]
        raise _error("title_ambiguous" if matches else "title_not_found", query=query)

    def current_series(self, user_id: str) -> Title | None:
        """Die zuletzt geschaute Serie."""
        return max(
            self.by_status(user_id, STATUS_WATCHING),
            # Nachgetragene Serien kommen erst nach denen, die wirklich weitergeschaut wurden
            key=lambda t: (t.last_watched or "", t.progress_changed or t.status_changed),
            default=None,
        )

    def recent(self, user_id: str) -> list[Title]:
        """Titel mit Datum, der zuletzt geschaute zuerst. Abgebrochene gehören nicht dazu."""
        return sorted(
            (
                t
                for t in self.titles_of(user_id)
                if t.last_seen and t.status != STATUS_DROPPED
            ),
            key=lambda t: (
                t.last_seen,
                t.last_watched if t.status == STATUS_WATCHING else t.status_changed,
            ),
            reverse=True,
        )

    def unfinished(self, user_id: str) -> list[Title]:
        """Angefangene Serien, von denen erschienene Folgen fehlen, zuletzt geschaute zuerst."""
        return sorted(
            (
                t
                for t in self.titles_of(user_id)
                if t.status in (STATUS_WATCHING, STATUS_WATCHED) and t.season and t.next_episode
            ),
            key=lambda t: t.last_watched or t.progress_changed or t.watched or "",
            reverse=True,
        )

    def watched_in_year(self, user_id: str, year: int, media_type: str) -> list[Title]:
        """In einem Jahr zu Ende gesehene Titel."""
        return [
            t
            for t in self.titles_of(user_id)
            if t.media_type == media_type and any(d[:4] == str(year) for d in t.finished)
        ]

    def episode_name(self, title: Title, episode: tuple[int, int] | None) -> str | None:
        """Titel einer Folge, soweit bekannt."""
        if not episode or not episode[0]:
            return None
        names = self._names.get(str(title.tmdb_id), {}).get(str(episode[0]), [])
        return (names[episode[1] - 1] or None) if episode[1] <= len(names) else None

    def as_json(self, title: Title) -> dict[str, Any]:
        """Für Panel und Service-Antworten, mit abgeleiteten Angaben."""
        following = title.next_episode
        return {
            **asdict(title),
            "finished": title.finished,
            "next_episode": list(following) if following else None,
            "hint": title.hint,
            "last_seen": title.last_seen,
            "remaining": list(title.remaining),
            "episode_name": self.episode_name(title, title.position),
            "next_episode_name": self.episode_name(title, following),
        }

    def summary(self, title: Title) -> dict[str, Any]:
        """Die eigenen Angaben in Kürze, zum Auslesen aller Titel."""
        keys = ("id", "tmdb_id", "media_type", "title", "year", "status", "season", "episode")
        keys += ("rating", "watched", "last_seen", "notes", "tags")
        return {key: getattr(title, key) for key in keys}

    # Folgentitel -----------------------------------------------------

    def _names_outdated(self, tmdb_id: int, season: int) -> bool:
        return (tmdb_id, season) in self._stale_names or str(season) not in self._names.get(
            str(tmdb_id), {}
        )

    @callback
    def _missing_names(self) -> list[tuple[int, int]]:
        """Staffeln angefangener Serien, deren Folgentitel noch fehlen."""
        return sorted(
            {
                (t.tmdb_id, episode[0])
                for t in self._titles.values()
                if t.media_type == TYPE_TV and t.status != STATUS_WATCHLIST
                for episode in (t.position, t.next_episode)
                if episode
                and episode[0]
                and self._names_outdated(t.tmdb_id, episode[0])
            }
        )

    @callback
    def _load_names(self) -> None:
        """Fehlende Folgentitel im Hintergrund holen."""
        if not self._loading_names and self._missing_names():
            self._loading_names = True
            self._entry.async_create_background_task(
                self.hass, self._async_load_names(), f"{DOMAIN}_episode_names"
            )

    async def _async_load_names(self) -> None:
        try:
            while missing := self._missing_names():
                await self.async_season_names(*missing[0])
                async_dispatcher_send(self.hass, SIGNAL_UPDATED)
        except TmdbError as err:
            # Ohne Folgentitel geht es auch, die nächste Änderung versucht es erneut.
            _LOGGER.debug("Folgentitel nicht geladen: %s", err)
        finally:
            self._loading_names = False

    async def async_season_names(self, tmdb_id: int, season: int) -> list[str]:
        """Folgentitel einer Staffel, aus dem Speicher oder von TMDB."""
        if self._names_outdated(tmdb_id, season):
            try:
                names = await self.client.async_episode_names(tmdb_id, season)
            except TmdbNotFoundError:
                names = []
            self._names.setdefault(str(tmdb_id), {})[str(season)] = names
            self._stale_names.discard((tmdb_id, season))
            self._store.async_delay_save(self._data_to_save, _SAVE_DELAY)
        return self._names[str(tmdb_id)][str(season)]

    # Ändern ----------------------------------------------------------

    def _insert(self, title: Title) -> None:
        self._titles[title.id] = title
        if title.user_id not in self._users:
            self._users.append(title.user_id)
            async_dispatcher_send(self.hass, SIGNAL_NEW_USER, title.user_id)

    @callback
    def add(
        self,
        user_id: str,
        details: Details,
        status: str,
        *,
        progress: tuple[int, int] | None = None,
        watched: str | None = None,
        rating: int | None = None,
        notes: str = "",
        companions: Iterable[str] = (),
    ) -> Title:
        """Titel hinzufügen. Ohne `watched` gilt heute, ein leerer Text heißt ohne Datum."""
        if existing := self.get_tmdb(user_id, details.media_type, details.tmdb_id):
            raise _error("title_exists", title=existing.title)
        title = Title(**asdict(details), user_id=user_id, rating=rating, notes=notes)
        self._apply_status(title, status)
        if progress:
            self._apply_progress(title, *progress, by_hand=True)
        if watched is not None and status == STATUS_WATCHED:
            title.watched = _watched_date(watched)
        if watched and status in (STATUS_WATCHING, STATUS_DROPPED):
            title.last_watched = _moment_of(_watched_date(watched))
        self._insert(title)
        if companions:
            self._apply_companions(title, companions)
        self._changed()
        return title

    @callback
    def remove(self, title: Title) -> None:
        """Titel löschen, bei Mitschauenden bleibt er."""
        self._apply_companions(title, ())
        self._titles.pop(title.id, None)
        self._changed()

    @callback
    def set_status(self, title: Title, status: str) -> None:
        """Titel von Hand in eine andere Liste verschieben."""
        if status != title.status:
            self._apply_status(title, status)
            self._share(title)
            self._changed()

    @callback
    def set_progress(self, title: Title, season: int, episode: int) -> None:
        """Zuletzt gesehene Folge eintragen (0, 0 setzt den Fortschritt zurück)."""
        self._apply_progress(title, season, episode, by_hand=True)
        self._share(title)
        self._changed()

    # Zusammen schauen ------------------------------------------------

    @callback
    def set_companions(self, title: Title, user_ids: Iterable[str]) -> None:
        """Festlegen, wer mitschaut. Der Stand gilt sofort bei allen."""
        self._apply_companions(title, user_ids)
        self._changed()

    def _apply_companions(self, title: Title, user_ids: Iterable[str]) -> None:
        wanted = [u for u in dict.fromkeys(user_ids) if u != title.user_id]
        members = [title]
        for user_id in wanted:
            other = self.get_tmdb(user_id, title.media_type, title.tmdb_id)
            if other is None:
                details = {key: getattr(title, key) for key in Details.__dataclass_fields__}
                other = Title(**deepcopy(details), user_id=user_id)
                self._insert(other)
            members.append(other)
        # Wer bisher mit jemandem davon geschaut hat und nicht mehr dabei ist, schaut getrennt.
        group = {member.user_id for member in members}
        for left in {u for member in members for u in member.companions} - group:
            if other := self.get_tmdb(left, title.media_type, title.tmdb_id):
                other.companions = [u for u in other.companions if u not in group]
        for member in members:
            member.companions = [m.user_id for m in members if m is not member]
        self._share(title)

    def _share(self, title: Title, *, advanced: bool = False) -> None:
        """Den eigenen Stand bei allen Mitschauenden eintragen, niemand wird zurückgesetzt."""
        # Unter „Gesehen“ darf auch eine angefangene Serie stehen, das gilt nur für einen selbst.
        finished = title.status == STATUS_WATCHED and title.next_episode is None
        for user_id in title.companions:
            other = self.get_tmdb(user_id, title.media_type, title.tmdb_id)
            if other is None or title.status == STATUS_WATCHLIST or other.status == STATUS_DROPPED:
                continue
            behind = other.position < title.position
            if behind:
                other.season, other.episode = title.position
                other.noticed = title.last_aired
                other.progress_changed = _now()
                other.last_watched = max(other.last_watched or "", title.last_watched or "") or None
            if finished:
                if other.position == title.position:
                    self._finish(other, title.watched)
            elif other.status == STATUS_WATCHLIST:
                started = title.status == STATUS_WATCHING and other.position == title.position
                if behind or started:
                    self._move(other, STATUS_WATCHING)
            elif behind and advanced:
                self._move(other, STATUS_WATCHING)

    def _share_date(self, title: Title, before: str | None) -> None:
        """Ein korrigiertes „Gesehen am“ auch bei den Mitschauenden ändern."""
        for user_id in title.companions:
            other = self.get_tmdb(user_id, title.media_type, title.tmdb_id)
            if other is None or other.status != STATUS_WATCHED:
                continue
            if before and before == other.watched:
                other.watched = title.watched
                other.earlier = [d for d in other.earlier if d != title.watched]
            elif title.watched:
                self._finish(other, title.watched)

    # Einzelne Angaben ------------------------------------------------

    def _apply_progress(
        self, title: Title, season: int, episode: int, *, by_hand: bool = False
    ) -> None:
        if title.media_type != TYPE_TV:
            raise _error("series_only")
        if not season and not episode:
            title.season = title.episode = title.last_watched = None
            title.noticed = title.last_aired
            return
        if not 1 <= episode <= dict(title.seasons).get(season, 0):
            raise _error("episode_unknown", episode=f"S{season} F{episode}")
        partly = title.position < tuple(title.noticed or (0, 0))
        title.season, title.episode = season, episode
        title.noticed = title.last_aired
        title.progress_changed = _now()
        if by_hand:
            # Die Liste wählt man selbst. Nur von der Merkliste geht es mit der ersten Folge los.
            if title.status == STATUS_WATCHLIST:
                self._move(title, STATUS_WATCHING)
        elif not title.up_to_date or title.season_running:
            if partly:
                self._undo_today(title)
            self._move(title, STATUS_WATCHING)
        else:
            self._finish(title, _today())

    @callback
    def advance(self, title: Title) -> None:
        """Eine Folge weiter."""
        if title.media_type != TYPE_TV:
            raise _error("series_only")
        following = title.next_episode
        if following is None:
            raise _error("no_next_episode", title=title.title)
        shared = (self.get_tmdb(u, title.media_type, title.tmdb_id) for u in title.companions)
        before = {t.id: self._watch_state(t) for t in (title, *shared) if t}
        self._apply_progress(title, *following)
        title.last_watched = _now()
        self._share(title, advanced=True)
        self._undo[title.user_id] = {
            key: (state, after)
            for key, state in before.items()
            if (after := self._watch_state(self._titles[key])) != state
        }
        self._changed()

    @staticmethod
    def _watch_state(title: Title) -> dict[str, Any]:
        return {key: deepcopy(getattr(title, key)) for key in _WATCH_STATE}

    @callback
    def undo_advance(self, title: Title) -> None:
        """Das letzte „Eine Folge weiter“ zurücknehmen, auch bei den Mitschauenden."""
        states = self._undo.get(title.user_id, {})
        if title.id not in states or self._watch_state(title) != states[title.id][1]:
            raise _error("undo_impossible", title=title.title)
        del self._undo[title.user_id]
        for key, (before, after) in states.items():
            # Wer den Titel inzwischen selbst geändert hat, behält seinen Stand.
            if (other := self._titles.get(key)) and self._watch_state(other) == after:
                for name, value in before.items():
                    setattr(other, name, value)
        self._changed()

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

    # Tags ------------------------------------------------------------

    def tags_of(self, user_id: str) -> list[str]:
        """Alle Tags einer Person, alphabetisch."""
        return sorted(self._tags.get(user_id, DEFAULT_TAGS), key=str.casefold)

    def _known_tag(self, user_id: str, name: str) -> str | None:
        """Vorhandener Tag in gespeicherter Schreibweise."""
        wanted = _tag_name(name).casefold()
        return next((t for t in self.tags_of(user_id) if t.casefold() == wanted), None)

    @callback
    def change_tags(
        self, title: Title, add: Iterable[str] = (), remove: Iterable[str] = ()
    ) -> None:
        """Tags vergeben und entfernen, unbekannte werden dabei angelegt."""
        user_id = title.user_id
        added = list(dict.fromkeys(_tag_name(name) for name in add))
        gone = {_tag_name(name).casefold() for name in remove}
        tags = [t for t in title.tags if t.casefold() not in gone]
        for name in added:
            if (tag := self._known_tag(user_id, name)) is None:
                tag = name
                self._tags[user_id] = [*self.tags_of(user_id), tag]
            if tag not in tags:
                tags.append(tag)
        title.tags = sorted(tags, key=str.casefold)
        self._changed()

    @callback
    def rename_tag(self, user_id: str, name: str, new_name: str) -> None:
        """Tag bei allen Titeln umbenennen. Gibt es den neuen Namen schon, werden beide eins."""
        new_name = _tag_name(new_name)
        if (old := self._known_tag(user_id, name)) is None:
            raise _error("tag_unknown", tag=name)
        existing = self._known_tag(user_id, new_name)
        self._replace_tag(user_id, old, new_name if existing in (None, old) else existing)

    @callback
    def delete_tag(self, user_id: str, name: str) -> None:
        """Tag löschen und von allen Titeln nehmen."""
        if (tag := self._known_tag(user_id, name)) is None:
            raise _error("tag_unknown", tag=name)
        self._replace_tag(user_id, tag, None)

    def _replace_tag(self, user_id: str, old: str, new: str | None) -> None:
        def swap(tags: list[str]) -> list[str]:
            swapped = (new if tag == old else tag for tag in tags)
            return sorted({tag for tag in swapped if tag}, key=str.casefold)

        self._tags[user_id] = swap(self.tags_of(user_id))
        for title in self.titles_of(user_id):
            title.tags = swap(title.tags)
        self._changed()

    @callback
    def set_watched_date(self, title: Title, value: str) -> None:
        """„Gesehen am“, außerhalb von „Gesehen“ „Zuletzt gesehen am“. Leer löscht das Datum."""
        if title.status in (STATUS_WATCHING, STATUS_DROPPED):
            self._set_last_watched(title, _watched_date(value))
            self._changed()
            return
        if title.status != STATUS_WATCHED:
            raise _error("date_not_possible")
        before = title.watched
        title.watched = _watched_date(value)
        title.earlier = [d for d in title.earlier if d != title.watched]
        self._share_date(title, before)
        self._changed()

    def _set_last_watched(self, title: Title, day: str | None) -> None:
        before = title.last_seen
        if day == before:
            return  # Die Uhrzeit von „Eine Folge weiter“ bleibt
        title.last_watched = _moment_of(day)
        if title.status == STATUS_DROPPED:
            return  # Abgebrochen hat man nur für sich
        for user_id in title.companions:
            other = self.get_tmdb(user_id, title.media_type, title.tmdb_id)
            # Wer schon weiter ist oder die Serie nicht gerade schaut, behält sein Datum.
            if (
                other is None
                or other.status != STATUS_WATCHING
                or other.position != title.position
            ):
                continue
            if other.last_seen == before or (day and day > (other.last_seen or "")):
                other.last_watched = title.last_watched

    @callback
    def watch_again(self, title: Title) -> None:
        """Heute noch einmal gesehen, das bisherige Datum bleibt gespeichert."""
        if title.status != STATUS_WATCHED:
            raise _error("date_not_possible")
        self._finish(title, _today())
        self._share(title)
        self._changed()

    @callback
    def remove_earlier(self, title: Title, value: str) -> None:
        """Ein früheres „Gesehen am“ löschen."""
        title.earlier = [d for d in title.earlier if d != value]
        self._changed()

    def _apply_status(self, title: Title, status: str) -> None:
        if title.media_type == TYPE_MOVIE and status == STATUS_WATCHING:
            raise _error("movie_not_watching")
        if status == STATUS_WATCHED and title.last_aired and not title.up_to_date:
            # Als gesehen markiert: Fortschritt auf die letzte erschienene Folge
            title.season, title.episode = title.last_aired
        title.noticed = title.last_aired
        if status != STATUS_WATCHED:
            self._undo_today(title)
        self._move(title, status)

    def _move(self, title: Title, status: str) -> None:
        if title.status == status and (status != STATUS_WATCHED or title.watched):
            return
        if status == STATUS_WATCHED:
            self._finish(title, _today())
            return
        title.earlier = title.finished
        title.watched = None
        title.status = status
        title.status_changed = _now()

    def _finish(self, title: Title, date: str | None) -> None:
        """Als gesehen eintragen. Das jüngste Datum gilt, die anderen bleiben gespeichert."""
        if title.status != STATUS_WATCHED:
            title.status = STATUS_WATCHED
            title.status_changed = _now()
        if date:
            *title.earlier, title.watched = sorted({*title.finished, date})

    def _undo_today(self, title: Title) -> None:
        """Heute versehentlich als gesehen markiert: Das Datum zählt dann nicht."""
        if title.watched == _today():
            title.watched = None

    # Abgleich mit TMDB -----------------------------------------------

    def due_for_refresh(self, now: datetime) -> list[Title]:
        """Titel, die mit TMDB abgeglichen werden sollten."""
        return [
            t
            for t in self._titles.values()
            if t.providers is None  # mit Version 0.1.0 hinzugefügt
            or (t.media_type == TYPE_TV and t.series_status is None)  # bis Version 0.2.0
            or (t.media_type == TYPE_TV and t.season_names is None)  # bis Version 0.5.0
            or t.vote_count is None  # bis Version 0.8.2
            or now - datetime.fromisoformat(t.refreshed)
            >= (REFRESH_ENDED if t.ended or t.media_type == TYPE_MOVIE else REFRESH_RUNNING)
        ]

    def _copies(self, title: Title) -> list[Title]:
        """Derselbe Titel bei allen Personen."""
        return [
            t
            for t in self._titles.values()
            if (t.media_type, t.tmdb_id) == (title.media_type, title.tmdb_id)
        ]

    @callback
    def mark_refreshed(self, title: Title) -> None:
        """Abgleich ohne neue Daten vermerken."""
        for copy in self._copies(title):
            copy.refreshed = _now()
            copy.providers = copy.providers or []
            copy.vote_count = copy.vote_count or 0
            if copy.media_type == TYPE_TV:
                copy.season_names = copy.season_names or {}
            if copy.media_type == TYPE_TV and copy.series_status is None:
                copy.series_status = SERIES_ENDED if copy.ended else SERIES_RUNNING
        self._changed()

    @callback
    def refresh(self, title: Title, details: Details) -> None:
        """Neue Angaben von TMDB bei allen Personen übernehmen, eigene Angaben bleiben."""
        for copy in self._copies(title):
            waiting = copy.status == STATUS_WATCHING and copy.up_to_date and copy.season_running
            for key, value in asdict(details).items():
                setattr(copy, key, value)
            copy.refreshed = _now()
            if waiting and copy.up_to_date and not copy.season_running:
                # Die Staffel endete doch schon mit der zuletzt gesehenen Folge.
                self._move(copy, STATUS_WATCHED)
        if details.media_type == TYPE_TV and not details.ended and details.seasons:
            # Titel neuer Folgen trägt TMDB oft erst kurz vor der Ausstrahlung ein.
            for number in (details.seasons[-1][0], (details.last_aired or [0])[0]):
                self._stale_names.add((details.tmdb_id, number))
        self._changed()


def get_library(hass: HomeAssistant) -> WatchLibrary:
    """Die Bibliothek der geladenen Integration."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data
    raise _error("not_loaded")
