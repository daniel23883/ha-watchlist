"""Zugriff auf The Movie Database (TMDB)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import json
import re
from typing import Any
import unicodedata

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .const import (
    SERIES_CANCELED,
    SERIES_ENDED,
    SERIES_PLANNED,
    SERIES_RUNNING,
    TMDB_API_URL,
    TMDB_LANGUAGE,
    TMDB_REGION,
    TYPE_MOVIE,
    TYPE_TV,
)

_TIMEOUT = aiohttp.ClientTimeout(total=15)
_MAX_RESULTS = 20
# Akzente nur an lateinischen Buchstaben, in anderen Schriften gehören sie zum Zeichen
_ACCENTS = re.compile(r"([A-Za-z])[\u0300-\u036f]+")
# Platzhalter, die TMDB ohne deutschen Folgentitel liefert
_NO_TITLE = re.compile(r"(Folge|Episode) \d+")
# Bei Staffeln steht der Platzhalter manchmal auch vor dem Namen: „Staffel 12: Delicate“
_SEASON_NUMBER = re.compile(r"(Staffel|Season|Series) \d+(\s*[:–-]\s*|$)", re.IGNORECASE)


def _plain(text: str) -> str:
    """ä, ö, ü, é und ß als a, o, u, e und ss.

    Angefangene Wörter findet TMDB nur in dieser Schreibweise, ganze Wörter in beiden.
    """
    text = _ACCENTS.sub(r"\1", unicodedata.normalize("NFD", text))
    return unicodedata.normalize("NFC", text).replace("ß", "ss").replace("ẞ", "SS")


class TmdbError(Exception):
    """TMDB ist nicht erreichbar oder antwortet unerwartet."""


class TmdbAuthError(TmdbError):
    """Der API-Schlüssel wird abgelehnt."""


class TmdbNotFoundError(TmdbError):
    """Den Titel gibt es bei TMDB nicht (mehr)."""


@dataclass
class SearchResult:
    """Ein Suchtreffer."""

    tmdb_id: int
    media_type: str
    title: str
    original_title: str | None
    year: int | None
    overview: str
    poster_path: str | None
    vote_average: float  # 0 bis 10
    vote_count: int
    genres: list[str] = field(default_factory=list)


@dataclass
class Details:
    """Alles, was von TMDB gespeichert wird."""

    tmdb_id: int
    media_type: str
    title: str
    original_title: str | None = None
    year: int | None = None
    overview: str = ""
    poster_path: str | None = None
    genres: list[str] = field(default_factory=list)
    runtime: int | None = None
    # Bewertung der TMDB-Nutzer, None: mit einer älteren Version gespeichert
    vote_average: float | None = None
    vote_count: int | None = None
    # Streaming im Abo: [{"name", "logo_path"}], None solange noch nie abgefragt
    providers: list[dict[str, str | None]] | None = None
    # Nur Serien: [Staffelnummer, Anzahl Folgen], ohne Specials
    seasons: list[list[int]] = field(default_factory=list)
    # Eigene Namen der Staffeln: {"12": "Delicate"}, None solange noch nie abgefragt
    season_names: dict[str, str] | None = None
    last_aired: list[int] | None = None
    next_air_date: str | None = None
    next_air_season: int | None = None
    ended: bool = False
    series_status: str | None = None  # None: mit einer älteren Version gespeichert
    # TMDB zählt die Folgen über Staffeln hinweg weiter
    continuous_numbering: bool = False


def _year(value: str | None) -> int | None:
    return int(value[:4]) if value and value[:4].isdigit() else None


class TmdbClient:
    """Kleiner Client. Nimmt den API-Schlüssel (v3) oder das Lesetoken (v4)."""

    def __init__(self, hass: HomeAssistant, api_key: str) -> None:
        """Initialisieren."""
        self._session = async_get_clientsession(hass)
        self._api_key = api_key
        self._genres: dict[str, dict[int, str]] = {}

    async def _get(self, path: str, **params: str) -> dict[str, Any]:
        headers = {"Accept": "application/json"}
        if self._api_key.startswith("eyJ"):
            headers["Authorization"] = f"Bearer {self._api_key}"
        else:
            params["api_key"] = self._api_key
        try:
            async with self._session.get(
                f"{TMDB_API_URL}{path}", params=params, headers=headers, timeout=_TIMEOUT
            ) as resp:
                if resp.status == 401:
                    raise TmdbAuthError("TMDB lehnt den API-Schlüssel ab")
                if resp.status == 404:
                    raise TmdbNotFoundError(f"Bei TMDB nicht gefunden: {path}")
                if resp.status != 200:
                    raise TmdbError(f"TMDB antwortet mit HTTP {resp.status}")
                data = json.loads(await resp.text())
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            # Nur die Fehlerart nennen: der Text kann die Adresse mit dem Schlüssel enthalten.
            raise TmdbError(f"TMDB nicht erreichbar ({type(err).__name__})") from None
        if not isinstance(data, dict):
            raise TmdbError("TMDB antwortet unerwartet")
        return data

    async def async_validate(self) -> None:
        """Schlüssel prüfen."""
        await self._get("/configuration")

    async def async_search(self, query: str, media_type: str | None = None) -> list[SearchResult]:
        """Serien und Filme suchen: genaue Titel zuerst, sonst Serien vor Filmen."""
        types = (media_type,) if media_type else (TYPE_TV, TYPE_MOVIE)
        answers, genres = await asyncio.gather(
            asyncio.gather(
                *(
                    self._get(
                        f"/search/{kind}",
                        query=_plain(query),
                        language=TMDB_LANGUAGE,
                        include_adult="false",
                    )
                    for kind in types
                )
            ),
            asyncio.gather(*(self._genre_names(kind) for kind in types)),
        )
        limit = _MAX_RESULTS // len(types)
        results: list[SearchResult] = []
        for kind, data, names in zip(types, answers, genres, strict=True):
            for raw in data.get("results", [])[:limit]:
                result = _result(kind, raw)
                result.genres = [names[g] for g in raw.get("genre_ids") or [] if g in names]
                results.append(result)
        wanted = _plain(query.strip()).casefold()
        return sorted(
            results,
            key=lambda r: wanted
            not in (_plain(r.title).casefold(), _plain(r.original_title or "").casefold()),
        )

    async def _genre_names(self, media_type: str) -> dict[int, str]:
        """Namen der Genres, die Suche nennt nur Nummern. Ohne sie geht die Suche auch."""
        if media_type not in self._genres:
            try:
                data = await self._get(f"/genre/{media_type}/list", language=TMDB_LANGUAGE)
            except TmdbError:
                return {}
            self._genres[media_type] = {
                g["id"]: g["name"] for g in data.get("genres") or [] if g.get("name")
            }
        return self._genres[media_type]

    async def async_details(self, media_type: str, tmdb_id: int) -> Details:
        """Details eines Titels, bei Serien mit Staffeln und Folgen."""
        data = await self._get(
            f"/{media_type}/{tmdb_id}",
            language=TMDB_LANGUAGE,
            append_to_response="translations,watch/providers",
        )
        base = _result(media_type, data)
        details = Details(
            tmdb_id=base.tmdb_id,
            media_type=media_type,
            title=base.title,
            original_title=base.original_title,
            year=base.year,
            overview=base.overview or _english_overview(data),
            poster_path=base.poster_path,
            genres=[g["name"] for g in data.get("genres") or [] if g.get("name")],
            vote_average=base.vote_average,
            vote_count=base.vote_count,
            providers=_providers(data),
        )
        if media_type == TYPE_MOVIE:
            details.runtime = data.get("runtime") or None
            return details

        details.seasons = sorted(
            [s["season_number"], s["episode_count"]]
            for s in data.get("seasons") or []
            if s.get("season_number") and s.get("episode_count")
        )
        details.season_names = {
            str(s["season_number"]): name
            for s in data.get("seasons") or []
            if s.get("season_number")
            and (name := _SEASON_NUMBER.sub("", (s.get("name") or "").strip(), count=1))
        }
        details.ended = data.get("status") in ("Ended", "Canceled")
        details.series_status = {
            "Ended": SERIES_ENDED,
            "Canceled": SERIES_CANCELED,
        }.get(
            data.get("status"),
            SERIES_RUNNING if data.get("last_episode_to_air") else SERIES_PLANNED,
        )
        if last := data.get("last_episode_to_air"):
            details.last_aired = await self._last_aired(tmdb_id, last, data.get("seasons") or [])
            details.continuous_numbering = (last.get("episode_number") or 0) > dict(
                details.seasons
            ).get(last.get("season_number"), float("inf"))
        if upcoming := data.get("next_episode_to_air"):
            details.next_air_date = upcoming.get("air_date") or None
            details.next_air_season = upcoming.get("season_number")
        return details

    async def async_episode_names(self, tmdb_id: int, season: int) -> list[str]:
        """Titel aller Folgen einer Staffel, leerer Text ohne eigenen Titel."""
        data = await self._get(f"/tv/{tmdb_id}/season/{season}", language=TMDB_LANGUAGE)
        names = [(e.get("name") or "").strip() for e in data.get("episodes") or []]
        return ["" if _NO_TITLE.fullmatch(name) else name for name in names]

    async def _last_aired(
        self, tmdb_id: int, last: dict[str, Any], seasons: list[dict[str, Any]]
    ) -> list[int] | None:
        """Zuletzt erschienene Folge als [Staffel, Position in der Staffel]."""
        season, episode = last.get("season_number"), last.get("episode_number")
        counts = {
            s["season_number"]: s["episode_count"]
            for s in seasons
            if s.get("season_number") and s.get("episode_count")
        }
        if season not in counts or not episode:
            # Zuletzt erschien ein Special: die letzte begonnene Staffel zählt.
            today = dt_util.now().date().isoformat()
            started = [
                s["season_number"]
                for s in seasons
                if s.get("season_number") in counts and (s.get("air_date") or "9") <= today
            ]
            return [max(started), counts[max(started)]] if started else None
        if episode > counts[season]:
            # Manche Serien zählen über Staffeln hinweg weiter: Position nachschlagen.
            data = await self._get(f"/tv/{tmdb_id}/season/{season}", language=TMDB_LANGUAGE)
            numbers = [e.get("episode_number") for e in data.get("episodes") or []]
            episode = numbers.index(episode) + 1 if episode in numbers else counts[season]
        return [season, min(episode, counts[season])]


def _result(media_type: str, raw: dict[str, Any]) -> SearchResult:
    tv = media_type == TYPE_TV
    original = raw.get("original_name" if tv else "original_title")
    return SearchResult(
        tmdb_id=raw["id"],
        media_type=media_type,
        title=raw.get("name" if tv else "title") or original or "Ohne Titel",
        original_title=original,
        year=_year(raw.get("first_air_date" if tv else "release_date")),
        overview=raw.get("overview") or "",
        poster_path=raw.get("poster_path"),
        vote_average=raw.get("vote_average") or 0,
        vote_count=raw.get("vote_count") or 0,
    )


def _providers(data: dict[str, Any]) -> list[dict[str, str | None]]:
    """Anbieter, bei denen der Titel im Abo läuft."""
    region = ((data.get("watch/providers") or {}).get("results") or {}).get(TMDB_REGION) or {}
    offers = sorted(
        (p for p in region.get("flatrate") or [] if p.get("provider_name")),
        key=lambda p: p.get("display_priority") or 0,
    )
    names = [p["provider_name"] for p in offers]
    return [
        {"name": p["provider_name"], "logo_path": p.get("logo_path")}
        for p in offers
        # „Netflix Standard with Ads“ neben „Netflix“ wäre doppelt.
        if not (
            p["provider_name"].endswith(" with Ads")
            and any(n != p["provider_name"] and p["provider_name"].startswith(n) for n in names)
        )
    ]


def _english_overview(data: dict[str, Any]) -> str:
    """Ersatz, wenn es keine deutsche Beschreibung gibt."""
    for item in (data.get("translations") or {}).get("translations", []):
        if item.get("iso_639_1") == "en":
            return (item.get("data") or {}).get("overview") or ""
    return ""
