"""Tests für Listenlogik, TMDB-Abgleich, Aktionen, WebSocket und Einrichtung."""

from datetime import timedelta
import logging

import aiohttp
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from homeassistant.components import frontend
from homeassistant.config_entries import SOURCE_RECONFIGURE, SOURCE_USER
from homeassistant.core import Context
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.watchlist.const import DOMAIN, TMDB_API_URL

from .conftest import API_KEY, MOVIE, mock_seasons, series


async def admin(hass):
    """Der angemeldete Benutzer der Tests."""
    return next(u for u in await hass.auth.async_get_users() if u.is_admin and not u.is_owner)


async def call(hass, action, **data):
    result = await hass.services.async_call(
        DOMAIN,
        action,
        data,
        blocking=True,
        return_response=True,
        context=Context(user_id=(await admin(hass)).id),
    )
    return result["title"]


async def add_series(hass, status="watchlist"):
    return await call(hass, "add_title", tmdb_id=100, media_type="tv", status=status)


def answer(tmdb, **changes):
    """TMDB liefert ab jetzt andere Angaben zur Serie."""
    tmdb.clear_requests()
    tmdb.get(f"{TMDB_API_URL}/tv/100", json=series(**changes))
    mock_seasons(tmdb)


async def pass_time(hass, freezer, delta):
    freezer.tick(delta)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_series_moves_through_lists(hass, entry):
    title = await add_series(hass)
    assert title["status"] == "watchlist"
    assert title["seasons"] == [[1, 3], [2, 2]]
    assert title["next_episode"] == [1, 1]

    title = await call(hass, "next_episode", title="dark")
    assert (title["status"], title["season"], title["episode"]) == ("watching", 1, 1)
    assert title["watched"] is None

    title = await call(hass, "set_progress", title="Dark", season=1, episode=3)
    assert title["next_episode"] == [2, 1]
    await call(hass, "next_episode", title="Dark")
    title = await call(hass, "next_episode", title="Dark")
    assert (title["status"], title["season"], title["episode"]) == ("watched", 2, 2)
    assert title["watched"] == dt_util.now().date().isoformat()
    assert title["hint"] is None

    with pytest.raises(ServiceValidationError):
        await call(hass, "next_episode", title="Dark")
    with pytest.raises(ServiceValidationError):
        await call(hass, "set_progress", title="Dark", season=2, episode=3)

    # Die Liste bleibt, auch ganz ohne Fortschritt
    title = await call(hass, "set_progress", title="Dark", season=0, episode=0)
    assert (title["status"], title["season"], title["hint"]) == ("watched", None, None)


async def test_running_season_stays_in_watching(hass, tmdb, entry, freezer):
    answer(
        tmdb,
        status="Returning Series",
        last_episode_to_air={"season_number": 2, "episode_number": 1},
        next_episode_to_air={"season_number": 2, "episode_number": 2, "air_date": "2099-01-01"},
    )
    await add_series(hass)
    title = await call(hass, "set_progress", title="Dark", season=2, episode=1)
    assert (title["status"], title["hint"]) == ("watching", "up_to_date")
    assert title["next_episode"] is None

    # Das Finale erscheint: Die Serie wartet auf die letzte Folge
    answer(tmdb, status="Returning Series")
    await pass_time(hass, freezer, timedelta(days=1))
    library = entry.runtime_data
    assert library.titles[0].status == "watching"
    assert library.titles[0].next_episode == (2, 2)
    title = await call(hass, "next_episode", title="Dark")
    assert title["status"] == "watched"


async def test_season_shorter_than_planned(hass, tmdb, entry, freezer):
    answer(
        tmdb,
        status="Returning Series",
        last_episode_to_air={"season_number": 2, "episode_number": 1},
    )
    await add_series(hass)
    await call(hass, "set_progress", title="Dark", season=2, episode=1)
    seasons = series()["seasons"][:2] + [{"season_number": 2, "episode_count": 1}]
    answer(
        tmdb,
        status="Returning Series",
        seasons=seasons,
        last_episode_to_air={"season_number": 2, "episode_number": 1},
    )
    await pass_time(hass, freezer, timedelta(days=1))
    assert entry.runtime_data.titles[0].status == "watched"


async def test_new_season_only_hints(hass, tmdb, entry, freezer):
    await add_series(hass, "watched")
    await call(hass, "rate", title="Dark", rating=4)
    watched = entry.runtime_data.titles[0].watched

    answer(
        tmdb,
        status="Returning Series",
        seasons=series()["seasons"] + [{"season_number": 3, "episode_count": 8}],
        last_episode_to_air={"season_number": 3, "episode_number": 1},
        next_episode_to_air={"season_number": 3, "episode_number": 2, "air_date": "2099-01-01"},
    )
    await pass_time(hass, freezer, timedelta(days=2))
    assert not entry.runtime_data.titles[0].hint  # beendete Serien nur wöchentlich
    await pass_time(hass, freezer, timedelta(days=6))
    title = entry.runtime_data.titles[0]
    assert (title.status, title.hint, title.watched) == ("watched", "new_season", watched)

    title = await call(hass, "next_episode", title="Dark")
    assert (title["status"], title["season"], title["rating"]) == ("watching", 3, 4)
    # Das alte Datum bleibt für die Statistik erhalten
    assert (title["watched"], title["finished"]) == (None, [watched])


async def test_refresh_failure_keeps_data(hass, tmdb, entry, freezer, caplog):
    await add_series(hass, "watched")
    tmdb.clear_requests()
    tmdb.get(f"{TMDB_API_URL}/tv/100", exc=aiohttp.ClientError(f"url?api_key={API_KEY}"))
    await pass_time(hass, freezer, timedelta(days=8))
    assert entry.runtime_data.titles[0].seasons == [[1, 3], [2, 2]]
    assert "Abgleich abgebrochen" in caplog.text
    ours = [r.getMessage() for r in caplog.records if "watchlist" in r.name]
    assert not any(API_KEY in message for message in ours)

    tmdb.clear_requests()
    tmdb.get(f"{TMDB_API_URL}/tv/100", status=401)
    await pass_time(hass, freezer, timedelta(hours=2))
    assert [f["context"]["source"] for f in hass.config_entries.flow.async_progress()] == ["reauth"]


async def test_continuous_numbering_and_specials(hass, tmdb, entry):
    tmdb.clear_requests()
    tmdb.get(
        f"{TMDB_API_URL}/tv/100",
        json=series(
            status="Returning Series",
            last_episode_to_air={"season_number": 2, "episode_number": 4},
        ),
    )
    tmdb.get(
        f"{TMDB_API_URL}/tv/100/season/2",
        json={"episodes": [{"episode_number": 4}, {"episode_number": 5}]},
    )
    title = await add_series(hass)
    assert (title["last_aired"], title["continuous_numbering"]) == ([2, 1], True)
    entry.runtime_data.remove(entry.runtime_data.titles[0])

    answer(tmdb, last_episode_to_air={"season_number": 0, "episode_number": 4})
    title = await add_series(hass)
    assert (title["last_aired"], title["continuous_numbering"]) == ([2, 2], False)


async def test_movie(hass, entry):
    title = await call(hass, "add_title", title="das boot")  # genauer Titel vor Serien
    assert (title["media_type"], title["title"]) == ("movie", "Das Boot")
    assert title["overview"] == "A submarine."
    with pytest.raises(ServiceValidationError):
        await call(hass, "set_status", title="Das Boot", status="watching")
    with pytest.raises(ServiceValidationError):
        await call(hass, "set_watched_date", title="Das Boot", date="2026-01-01")
    title = await call(hass, "set_status", title="Das Boot", status="watched")
    assert title["watched"]
    title = await call(hass, "set_watched_date", title="Das Boot", date="2020-05-04")
    assert title["watched"] == "2020-05-04"
    with pytest.raises(ServiceValidationError):
        await call(hass, "set_watched_date", title="Das Boot", date="2999-01-01")
    with pytest.raises(ServiceValidationError):
        await call(hass, "add_title", tmdb_id=200, media_type="movie")


def offers(*names):
    """TMDB-Antwort zu Streaming-Anbietern in Deutschland."""
    flatrate = [
        {"provider_name": name, "logo_path": f"/{i}.jpg", "display_priority": -i}
        for i, name in enumerate(names)
    ]
    rent = [{"provider_name": "Leihladen", "logo_path": "/x.jpg", "display_priority": 0}]
    return {
        "results": {
            "DE": {"flatrate": flatrate, "rent": rent},
            "US": {"flatrate": [{"provider_name": "Hulu", "logo_path": "/h.jpg"}]},
        }
    }


async def test_streaming_providers(hass, tmdb, entry, freezer):
    answer(tmdb, **{"watch/providers": offers("Netflix Standard with Ads", "WOW", "Netflix")})
    title = await add_series(hass, "watched")
    assert [p["name"] for p in title["providers"]] == ["Netflix", "WOW"]
    details = [url for _, url, *_ in tmdb.mock_calls if url.path.endswith("/tv/100")]
    assert details[-1].query["append_to_response"] == "translations,watch/providers"

    # Anbieter wechseln: beendete Serien und Filme werden wöchentlich abgeglichen
    answer(tmdb)
    tmdb.get(f"{TMDB_API_URL}/movie/200", json={**MOVIE, "watch/providers": offers("MUBI")})
    await call(hass, "add_title", tmdb_id=200, media_type="movie")
    tmdb.clear_requests()
    tmdb.get(f"{TMDB_API_URL}/tv/100", json=series())
    tmdb.get(f"{TMDB_API_URL}/movie/200", json=MOVIE)
    await pass_time(hass, freezer, timedelta(days=8))
    assert [t.providers for t in entry.runtime_data.titles] == [[], []]


async def test_titles_from_old_versions(hass, tmdb, hass_storage, hass_owner_user):
    old = {"id": "a", "tmdb_id": 100, "media_type": "tv", "title": "Dark", "status": "watched"}
    gone = {"id": "b", "tmdb_id": 999, "media_type": "movie", "title": "Weg", "notes": "Alt"}
    hass_storage["watchlist"] = {"version": 1, "data": {"titles": [old, gone]}}
    owner = await hass.auth.async_get_owner()
    tmdb.clear_requests()
    tmdb.get(f"{TMDB_API_URL}/tv/100", json=series(**{"watch/providers": offers("Netflix")}))
    tmdb.get(f"{TMDB_API_URL}/movie/999", status=404)
    mock_seasons(tmdb)
    entry = MockConfigEntry(domain=DOMAIN, data={"api_key": API_KEY})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    first, second = entry.runtime_data.titles
    assert ([p["name"] for p in first.providers], first.status) == (["Netflix"], "watched")
    assert (second.providers, second.notes) == ([], "Alt")
    assert (first.user_id, second.user_id) == (owner.id, owner.id)
    assert (first.series_status, second.series_status) == ("ended", None)
    assert entry.runtime_data.due_for_refresh(dt_util.utcnow()) == []


async def test_sensors(hass, entry):
    await add_series(hass)
    await call(hass, "add_title", tmdb_id=200, media_type="movie", status="watched")
    await hass.async_block_till_done(wait_background_tasks=True)
    prefix = "sensor.sofaschaf_mock_user"
    assert hass.states.get(f"{prefix}_merkliste").state == "1"
    assert hass.states.get(f"{prefix}_filme_dieses_jahr").state == "1"
    await call(hass, "next_episode", title="Dark")
    await hass.async_block_till_done(wait_background_tasks=True)
    state = hass.states.get(f"{prefix}_aktuelle_serie")
    assert state.state == "Dark"
    assert (state.attributes["season"], state.attributes["next_episode"]) == (1, 2)
    assert (state.attributes["episode_name"], state.attributes["next_episode_name"]) == (
        "Geheimnisse",
        None,
    )


async def test_data_survives_reload(hass, entry):
    await add_series(hass)
    await call(hass, "next_episode", title="Dark")
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    title = entry.runtime_data.titles[0]
    assert (title.title, title.position, title.status) == ("Dark", (1, 1), "watching")


async def test_websocket_and_panel(hass, tmdb, entry, hass_ws_client, hass_client):
    assert hass.data[frontend.DATA_PANELS]["watchlist"].sidebar_title == "Sofaschaf"
    client = await hass_client()
    for name in ("watchlist-panel.js", "tmdb.svg", "logo.svg"):
        assert (await client.get(f"/watchlist_static/{name}")).status == 200

    ws = await hass_ws_client(hass)
    events = []
    counter = 0

    async def send(kind, **data):
        nonlocal counter
        counter += 1
        await ws.send_json({"id": counter, "type": f"watchlist/{kind}", **data})
        while True:
            msg = await ws.receive_json()
            if msg["type"] == "event":
                events.append(msg["event"])
            else:
                return msg

    assert (await send("subscribe"))["success"]
    results = (await send("search", query="das boot"))["result"]["results"]
    assert [r["media_type"] for r in results] == ["movie", "tv", "tv"]
    title = (await send("add", tmdb_id=100, media_type="tv", status="watching"))["result"]["title"]
    assert events[0] == {"titles": [], "recent": [], "unfinished": [], "people": [], "tags": ["Nochmal schauen", "Top-Serie"]}
    # Noch keine Folge gesehen: in keinem der beiden Blöcke
    assert (events[-1]["recent"], events[-1]["unfinished"]) == ([], [])
    msg = await send("update", title_id=title["id"], season=2, episode=1, rating=5, notes="Toll")
    assert (msg["result"]["title"]["rating"], msg["result"]["title"]["notes"]) == (5, "Toll")
    msg = await send("add", tmdb_id=100, media_type="tv", status="watching")
    assert msg["error"]["code"] == "title_exists"
    assert (await send("next_episode", title_id=title["id"]))["result"]["title"]["status"] == "watched"
    assert (await send("delete", title_id=title["id"]))["success"]
    assert entry.runtime_data.titles == []

    names = (await send("season", tmdb_id=100, season=1))["result"]["names"]
    assert names == ["Geheimnisse", "", "Lügen"]

    # Angaben zum Treffer ansehen speichert nichts
    preview = (await send("details", tmdb_id=100, media_type="tv"))["result"]["title"]
    assert (preview["seasons"], entry.runtime_data.titles) == ([[1, 3], [2, 2]], [])
    # Ungültige Angaben legen keinen halben Titel an
    show = {"tmdb_id": 100, "media_type": "tv"}
    msg = await send("add", **show, status="watching", season=1, episode=9)
    assert msg["error"]["code"] == "episode_unknown"
    msg = await send("add", **show, status="watched", watched="2999-01-01")
    assert (msg["error"]["code"], entry.runtime_data.titles) == ("date_future", [])
    msg = await send("add", **show, status="watching", season=2, episode=1)
    title = msg["result"]["title"]
    assert (title["status"], title["season"], title["episode"]) == ("watching", 2, 1)
    await send("delete", title_id=title["id"])
    msg = await send("add", **show, status="watching", season=1, episode=1, watched="2026-04-10")
    title = msg["result"]["title"]
    assert (title["last_seen"], title["watched"]) == ("2026-04-10", None)
    await send("delete", title_id=title["id"])
    title = (await send("add", **show, status="dropped", watched="2026-04-10"))["result"]["title"]
    assert (title["status"], title["last_seen"]) == ("dropped", "2026-04-10")
    await send("delete", title_id=title["id"])
    title = (await send("add", **show, status="watched", rating=4))["result"]["title"]
    assert (title["status"], title["watched"], title["rating"]) == ("watched", None, 4)
    assert title["episode"] == 2
    await send("delete", title_id=title["id"])
    # Als gesehen, aber nur bis zu einer früheren Folge
    part = {"season": 1, "episode": 2, "rating": 3, "notes": "Pause"}
    msg = await send("add", **show, status="watched", watched="2020-05-04", **part)
    title = msg["result"]["title"]
    assert (title["status"], title["episode"], title["watched"]) == ("watched", 2, "2020-05-04")
    assert (title["rating"], title["notes"]) == (3, "Pause")
    film = {"tmdb_id": 200, "media_type": "movie"}
    title = (await send("add", **film, status="watched", watched="2020-05-04"))["result"]["title"]
    assert (title["watched"], title["rating"]) == ("2020-05-04", None)

    tmdb.clear_requests()
    tmdb.get(f"{TMDB_API_URL}/search/tv", status=500)
    msg = await send("search", query="dark", media_type="tv")
    assert msg["error"]["code"] == "tmdb_failed"

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert "watchlist" not in hass.data[frontend.DATA_PANELS]


async def test_dates_are_kept(hass, entry, freezer):
    """Frühere „Gesehen am“ bleiben, ein Versehen vom selben Tag nicht."""
    library = entry.runtime_data
    freezer.move_to("2025-03-01 12:00:00")
    await call(hass, "add_title", tmdb_id=200, media_type="movie", status="watched")
    film = library.titles[0]
    await call(hass, "set_status", title="Das Boot", status="watchlist")
    assert film.finished == []
    await call(hass, "set_status", title="Das Boot", status="watched")

    freezer.move_to("2026-05-01 12:00:00")
    library.watch_again(film)
    assert (film.watched, film.earlier) == ("2026-05-01", ["2025-03-01"])
    # Eine Korrektur ersetzt nur das aktuelle Datum
    await call(hass, "set_watched_date", title="Das Boot", date="2026-04-30")
    assert film.finished == ["2025-03-01", "2026-04-30"]
    await call(hass, "set_status", title="Das Boot", status="watchlist")
    assert (film.watched, film.finished) == (None, ["2025-03-01", "2026-04-30"])
    for year in (2025, 2026):
        assert library.watched_in_year(film.user_id, year, "movie") == [film]
    library.remove_earlier(film, "2025-03-01")
    assert library.watched_in_year(film.user_id, 2025, "movie") == []


async def test_recent_and_unfinished(hass, tmdb, entry, freezer):
    library = entry.runtime_data
    freezer.move_to("2026-05-01 12:00:00")
    show = await add_series(hass)
    film = await call(hass, "add_title", tmdb_id=200, media_type="movie", status="watched")
    user = show["user_id"]

    def blocks():
        return [[t.title for t in block(user)] for block in (library.recent, library.unfinished)]

    # Ein Nachtrag zählt nicht als geschaut
    title = await call(hass, "set_progress", title="Dark", season=1, episode=1)
    assert (title["last_seen"], title["remaining"]) == (None, [2, 1])
    assert blocks() == [["Das Boot"], ["Dark"]]
    freezer.move_to("2026-05-02 12:00:00")
    title = await call(hass, "next_episode", title="Dark")
    assert (title["last_seen"], title["remaining"]) == ("2026-05-02", [1, 1])
    assert blocks()[0] == ["Dark", "Das Boot"]
    library.set_watched_date(library.find(user, film["id"]), "")
    assert blocks()[0] == ["Dark"]

    # Zu Ende gesehen, dann erscheint eine neue Staffel
    title = await call(hass, "set_status", title="Dark", status="watched")
    assert (title["remaining"], blocks()) == ([0, 0], [["Dark"], []])
    answer(
        tmdb,
        seasons=series()["seasons"] + [{"season_number": 3, "episode_count": 8}],
        last_episode_to_air={"season_number": 3, "episode_number": 2},
    )
    library.refresh(library.find(user, "Dark"), await library.client.async_details("tv", 100))
    assert library.find(user, "Dark").remaining == (0, 1)
    assert blocks()[1] == ["Dark"]
    title = await call(hass, "next_episode", title="Dark")
    assert title["remaining"] == [1, 0]
    await call(hass, "set_status", title="Dark", status="watchlist")
    assert blocks() == [[], []]


async def test_list_changes_only_by_hand(hass, tmdb, entry, freezer):
    """Unter „Gesehen“ darf auch eine angefangene Serie stehen."""
    library = entry.runtime_data
    freezer.move_to("2026-05-01 12:00:00")
    title = await add_series(hass, "watched")
    user = title["user_id"]
    title = await call(hass, "set_progress", title="Dark", season=1, episode=2)
    assert (title["status"], title["hint"], title["watched"]) == ("watched", None, "2026-05-01")
    assert [t.title for t in library.unfinished(user)] == ["Dark"]
    title = await call(hass, "set_progress", title="Dark", season=2, episode=2)
    assert title["status"] == "watched"
    await call(hass, "set_progress", title="Dark", season=1, episode=3)

    # Nur was seitdem erschienen ist, gilt als neu
    seasons = [*series()["seasons"], {"season_number": 3, "episode_count": 4}]
    answer(tmdb, seasons=seasons, last_episode_to_air={"season_number": 3, "episode_number": 4})
    await pass_time(hass, freezer, timedelta(days=8))
    assert library.titles[0].hint == "new_season"

    # Weiterschauen bringt sie zurück, von Hand bleibt sie auch mit der letzten Folge dort
    title = await call(hass, "next_episode", title="Dark")
    assert (title["status"], title["season"]) == ("watching", 2)
    title = await call(hass, "set_progress", title="Dark", season=3, episode=4)
    assert (title["status"], title["hint"]) == ("watching", "up_to_date")
    await call(hass, "set_progress", title="Dark", season=3, episode=3)
    title = await call(hass, "next_episode", title="Dark")
    assert (title["status"], title["hint"]) == ("watched", None)


async def test_accidental_date_of_today_is_dropped(hass, entry, freezer):
    freezer.move_to("2026-05-01 12:00:00")
    await add_series(hass, "watched")
    await call(hass, "set_progress", title="Dark", season=1, episode=2)
    title = await call(hass, "next_episode", title="Dark")
    assert (title["status"], title["finished"]) == ("watching", [])


async def test_dropped(hass, entry, freezer, people):
    me, anna, _ = people
    library = entry.runtime_data
    await add_series(hass)
    await call(hass, "next_episode", title="Dark")
    mine = library.titles[0]
    library.set_companions(mine, [anna])
    hers = library.get_tmdb(anna, "tv", 100)
    title = await call(hass, "set_status", title="Dark", status="dropped")
    assert (title["status"], title["episode"], title["hint"]) == ("dropped", 1, None)
    assert title["last_seen"] == mine.last_seen is not None  # der Tag bleibt stehen
    assert (library.unfinished(me), library.recent(me)) == ([], [])
    assert library.current_series(me) is None
    assert (hers.status, library.unfinished(anna)) == ("watching", [hers])

    # Schaut Anna weiter, bleibt die Serie bei mir abgebrochen, wo sie war
    library.advance(hers)
    library.set_status(hers, "watched")
    assert (mine.status, mine.position) == ("dropped", (1, 1))
    title = await call(hass, "set_progress", title="Dark", season=1, episode=3)
    assert title["status"] == "dropped"
    assert (await call(hass, "next_episode", title="Dark"))["status"] == "watching"
    # Ohne Fortschritt abgebrochen gilt nicht als angefangen
    library.set_progress(mine, 0, 0)
    library.set_status(mine, "dropped")
    library.set_status(hers, "watchlist")
    library.set_progress(hers, 0, 0)
    library.set_companions(mine, [anna])
    assert hers.status == "watchlist"

    await call(hass, "add_title", tmdb_id=200, media_type="movie", status="dropped")
    assert [t.title for t in library.by_status(me, "dropped")] == ["Dark", "Das Boot"]


async def test_change_companions(hass, entry, people):
    me, anna, ben = people
    library = entry.runtime_data
    title = await call(
        hass, "add_title", tmdb_id=100, media_type="tv", status="watching", companions="person.anna"
    )
    assert title["companions"] == [anna]
    assert library.get_tmdb(anna, "tv", 100).status == "watching"
    await call(hass, "set_progress", title="Dark", season=1, episode=2)
    title = await call(hass, "change_companions", title="Dark", add=["person.ben"])
    assert title["companions"] == [anna, ben]
    assert library.get_tmdb(ben, "tv", 100).position == (1, 2)
    title = await call(hass, "change_companions", title="Dark", remove="person.anna")
    assert title["companions"] == [ben]
    assert library.get_tmdb(anna, "tv", 100).companions == []
    hass.states.async_set("person.gast", "home", {})
    for bad in ("person.mqtt", "person.gast"):
        with pytest.raises(ServiceValidationError):
            await call(hass, "change_companions", title="Dark", add=bad)
    with pytest.raises(ServiceValidationError):
        await call(hass, "add_title", tmdb_id=200, media_type="movie", companions="person.mqtt")
    assert library.get_tmdb(me, "movie", 200) is None


async def test_update_from_0_7_0(hass, tmdb, hass_storage):
    """„Nicht zu Ende gesehen“ geht in „Schaue ich gerade“ auf."""
    base = {"user_id": "u", "media_type": "tv", "seasons": [[1, 3], [2, 2]], "last_aired": [2, 2]}
    base |= {"providers": [], "season_names": {}, "series_status": "ended", "ended": True}
    base |= {"vote_count": 0}
    base |= {"refreshed": dt_util.utcnow().isoformat(), "status_changed": "2026-12-01T10:00:00+00:00"}
    old = [
        {**base, "id": "a", "tmdb_id": 100, "title": "Dark", "status": "paused", "season": 1,
         "episode": 2, "progress_changed": "2026-12-29T10:00:00+00:00", "last_watched": None},
        {**base, "id": "b", "tmdb_id": 101, "title": "Lost", "status": "watching", "season": 1,
         "episode": 1, "progress_changed": "2026-12-20T10:00:00+00:00",
         "last_watched": "2026-12-20T10:00:00+00:00"},
        {**base, "id": "c", "tmdb_id": 102, "title": "Alt", "status": "watched", "season": 1, "episode": 3},
    ]
    hass_storage["watchlist"] = {"version": 2, "data": {"titles": old}}
    entry = MockConfigEntry(domain=DOMAIN, data={"api_key": API_KEY})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    library = entry.runtime_data
    dark, lost, seen = library.titles
    assert (dark.status, dark.position, dark.last_watched) == ("watching", (1, 2), None)
    assert dark.status_changed == base["status_changed"]
    assert seen.hint == "new_season"  # der Hinweis bleibt nach dem Update stehen
    # Der Sensor zeigt weiter die wirklich geschaute Serie, nicht den Nachtrag
    assert library.current_series("u") == lost


async def test_continuing_a_new_season_by_hand(hass, tmdb, entry, freezer):
    await add_series(hass, "watched")
    seasons = [*series()["seasons"], {"season_number": 3, "episode_count": 4}]
    answer(tmdb, seasons=seasons, last_episode_to_air={"season_number": 3, "episode_number": 4})
    await pass_time(hass, freezer, timedelta(days=8))
    assert entry.runtime_data.titles[0].hint == "new_season"
    title = await call(hass, "set_progress", title="Dark", season=3, episode=1)
    assert (title["status"], title["hint"]) == ("watched", None)


async def test_update_from_0_5_0(hass, tmdb, hass_storage):
    """Zurückgestellte Serien ziehen um, Staffelnamen werden nachgeladen."""
    base = {
        **{"user_id": "u", "media_type": "tv", "status": "watched", "series_status": "ended"},
        **{"seasons": [[1, 3], [2, 2]], "last_aired": [2, 2], "providers": [], "ended": True},
        "refreshed": dt_util.utcnow().isoformat(),
    }
    part = {"season": 1, "episode": 3, "incomplete": True, "watched": "2020-01-01", "rating": 5}
    titles = [
        {**base, "id": "a", "tmdb_id": 100, "title": "Dark", **part},
        {**base, "id": "b", "tmdb_id": 101, "title": "Fertig", "season": 2, "episode": 2},
    ]
    hass_storage["watchlist"] = {"version": 2, "data": {"titles": titles}}
    names = ("Extras", "Staffel 1", "Zeit")
    seasons = [{**s, "name": n} for s, n in zip(series()["seasons"], names, strict=True)]
    tmdb.clear_requests()
    tmdb.get(f"{TMDB_API_URL}/tv/100", json=series(seasons=seasons))
    tmdb.get(f"{TMDB_API_URL}/tv/101", status=404)
    mock_seasons(tmdb)
    entry = MockConfigEntry(domain=DOMAIN, data={"api_key": API_KEY})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    library = entry.runtime_data
    dark, done = library.titles
    assert (dark.status, dark.position, dark.rating) == ("watching", (1, 3), 5)
    assert (dark.watched, dark.earlier) == (None, ["2020-01-01"])
    assert done.status == "watched"
    assert (dark.season_names, done.season_names) == ({"2": "Zeit"}, {})
    assert (dark.vote_average, dark.vote_count, done.vote_count) == (8.4, 7000, 0)
    assert library.due_for_refresh(dt_util.utcnow()) == []


async def test_search_details(tmdb, entry):
    """Treffer mit Genres und TMDB-Note. Fehlen die Genre-Namen, geht die Suche trotzdem."""
    client = entry.runtime_data.client
    dark, _, film = await client.async_search("Dark")
    assert (dark.genres, dark.vote_average, dark.vote_count) == (["Drama"], 8.4, 7000)
    assert (film.genres, film.vote_average, film.vote_count) == ([], 0, 0)
    await client.async_search("Dark")
    asked = [str(call[1].path) for call in tmdb.mock_calls]
    assert asked.count("/3/genre/tv/list") == 1  # gemerkt
    assert asked.count("/3/genre/movie/list") == 2  # nach einem Fehler neu versucht


async def test_notes_and_reading_titles(hass, entry, people):
    me, anna, _ = people
    await add_series(hass, "watched")
    await call(hass, "set_watched_date", title="Dark", date="")
    await call(hass, "add_title", tmdb_id=200, media_type="movie")
    library = entry.runtime_data
    library.set_companions(library.titles[0], [anna])
    assert (await call(hass, "set_notes", title="Dark", notes="Bis\nzum Ende"))["notes"] == "Bis\nzum Ende"
    assert library.get_tmdb(anna, "tv", 100).notes == ""

    async def read(**data):
        result = await hass.services.async_call(
            DOMAIN,
            "get_titles",
            data,
            blocking=True,
            return_response=True,
            context=Context(user_id=me),
        )
        return result["titles"]

    before = library._data_to_save()
    dark, boat = await read()
    assert dark == {
        **{"id": library.titles[0].id, "tmdb_id": 100, "media_type": "tv", "title": "Dark"},
        **{"year": 2017, "status": "watched", "season": 2, "episode": 2, "rating": None},
        **{"watched": None, "last_seen": None, "notes": "Bis\nzum Ende", "tags": []},
    }
    assert await read(status="watchlist") == await read(media_type="movie") == [boat]
    assert await read(status="dropped") == []
    assert library._data_to_save() == before
    assert (await call(hass, "set_notes", title="Dark", notes=""))["notes"] == ""


async def test_season_names(hass, tmdb, entry):
    names = ["Staffel 1", "Staffel 2: Delicate", "Season 3", "Asylum", "", "Staffellauf"]
    seasons = [{"season_number": i, "episode_count": 1, "name": n} for i, n in enumerate(names, 1)]
    answer(tmdb, seasons=seasons)
    details = await entry.runtime_data.client.async_details("tv", 100)
    assert details.season_names == {"2": "Delicate", "4": "Asylum", "6": "Staffellauf"}


async def test_undo_next_episode(hass, entry, freezer, people, hass_ws_client):
    client = await hass_ws_client(hass)
    me, anna, _ = people
    library = entry.runtime_data
    freezer.move_to("2026-05-01 12:00:00")
    await add_series(hass)
    await call(hass, "set_progress", title="Dark", season=2, episode=1)
    mine = library.titles[0]
    library.set_companions(mine, [anna])
    hers = library.get_tmdb(anna, "tv", 100)
    before = [library.as_json(t) for t in (mine, hers)]

    async def send(command):
        await client.send_json_auto_id({"type": f"watchlist/{command}", "title_id": mine.id})
        return await client.receive_json()

    freezer.move_to("2026-05-02 12:00:00")
    await send("next_episode")
    assert (mine.status, hers.status, hers.watched) == ("watched", "watched", "2026-05-02")
    assert (await send("undo_next_episode"))["success"]
    assert [library.as_json(t) for t in (mine, hers)] == before
    assert not (await send("undo_next_episode"))["success"]  # nur einmal

    # Wer inzwischen selbst etwas geändert hat, behält es
    await send("next_episode")
    library.set_watched_date(hers, "2026-04-30")
    library.set_watched_date(mine, "2026-05-02")
    assert mine.watched == hers.watched == "2026-05-02"
    library.set_progress(hers, 1, 1)
    assert (await send("undo_next_episode"))["success"]
    assert (mine.position, hers.position) == ((2, 1), (1, 1))
    await send("next_episode")
    library.set_progress(mine, 1, 2)
    assert not (await send("undo_next_episode"))["success"]
    assert mine.position == (1, 2)


async def test_companions_of_series_with_missing_season(hass, entry, people):
    me, anna, ben = people
    library = entry.runtime_data
    await add_series(hass, "watched")
    mine = library.titles[0]
    library.set_companions(mine, [anna])
    hers = library.get_tmdb(anna, "tv", 100)
    library.set_progress(mine, 1, 3)  # gilt nur für mich
    assert (hers.position, hers.status) == ((2, 2), "watched")
    library.set_companions(mine, [ben])
    his = library.get_tmdb(ben, "tv", 100)
    # Meine Serie steht angefangen unter „Gesehen“, für Ben läuft sie
    assert (mine.status, his.position, his.status) == ("watched", (1, 3), "watching")

    # Die Wahl der Liste gilt nur für einen selbst, Weiterschauen für alle
    library.set_status(his, "watchlist")
    assert (mine.status, his.status) == ("watched", "watchlist")
    library.advance(his)
    assert (mine.status, mine.position, his.status) == ("watching", (2, 1), "watching")
    library.advance(his)
    assert (mine.status, his.status) == ("watched", "watched")

    # Von Hand vorgestellt: Der Stand gilt für alle, die Liste nicht
    library.set_progress(mine, 1, 1)
    library.set_progress(his, 1, 2)
    library.set_status(his, "watching")
    library.set_progress(his, 1, 3)
    assert (mine.status, mine.position) == ("watched", (1, 3))


@pytest.mark.parametrize(
    ("typed", "sent"),
    [
        ("Tote Mäd", "Tote Mad"),
        ("Großstadtrev", "Grossstadtrev"),
        ("Ma\u0308d", "Mad"),
        ("が й", "が й"),
    ],
)
async def test_search_without_accents(hass, tmdb, entry, typed, sent):
    await entry.runtime_data.client.async_search(typed)
    assert {call[1].query["query"] for call in tmdb.mock_calls if "search" in call[1].path} == {sent}


async def test_running_series_from_0_3_0_start_with_date(hass, tmdb, hass_storage):
    old = {
        **{"id": "a", "user_id": "u", "tmdb_id": 100, "media_type": "tv", "title": "Dark"},
        **{"status": "watching", "season": 1, "episode": 1, "series_status": "ended"},
        "progress_changed": "2026-05-01T23:30:00+00:00",
    }
    hass_storage["watchlist"] = {"version": 2, "data": {"titles": [old]}}
    await hass.config.async_set_time_zone("Europe/Berlin")
    entry = MockConfigEntry(domain=DOMAIN, data={"api_key": API_KEY})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert [t.last_seen for t in entry.runtime_data.recent("u")] == ["2026-05-02"]


async def test_finishing_new_season_at_once_counts_again(hass, tmdb, entry, freezer):
    freezer.move_to("2025-03-01 12:00:00")
    await add_series(hass, "watched")
    answer(
        tmdb,
        seasons=series()["seasons"] + [{"season_number": 3, "episode_count": 1}],
        last_episode_to_air={"season_number": 3, "episode_number": 1},
    )
    freezer.move_to("2026-05-01 12:00:00")
    await pass_time(hass, freezer, timedelta(hours=1))
    title = await call(hass, "next_episode", title="Dark")
    assert (title["status"], title["finished"]) == ("watched", ["2025-03-01", "2026-05-01"])


@pytest.fixture
async def people(hass, entry):
    """Der Benutzer der Tests und zwei weitere mit Person."""
    ids = [(await admin(hass)).id]
    for name in ("Anna", "Ben"):
        user = await hass.auth.async_create_user(name)
        await hass.auth.async_create_refresh_token(user, "http://client")
        hass.states.async_set(
            f"person.{name.lower()}", "home", {"user_id": user.id, "friendly_name": name}
        )
        ids.append(user.id)
    mqtt = await hass.auth.async_create_user("MQTT")
    hass.states.async_set("person.mqtt", "unknown", {"user_id": mqtt.id})
    return ids


async def test_lists_are_separate(hass, entry, people, hass_ws_client):
    me, anna, _ = people
    library = entry.runtime_data
    title = await add_series(hass, "watched")
    other = await call(hass, "add_title", tmdb_id=100, media_type="tv", person="person.anna")
    assert (title["user_id"], other["user_id"], other["status"]) == (me, anna, "watchlist")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("sensor.sofaschaf_anna_merkliste").state == "1"
    assert hass.states.get("sensor.sofaschaf_mock_user_merkliste").state == "0"

    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "watchlist/subscribe"})
    assert (await ws.receive_json())["success"]
    snapshot = (await ws.receive_json())["event"]
    assert [t["id"] for t in snapshot["titles"]] == [title["id"]]
    assert [p["name"] for p in snapshot["people"]] == ["Anna", "Ben"]  # ohne MQTT
    # An fremde Titel kommt niemand heran
    await ws.send_json({"id": 2, "type": "watchlist/delete", "title_id": other["id"]})
    assert (await ws.receive_json())["error"]["code"] == "title_not_found"
    await ws.send_json(
        {"id": 3, "type": "watchlist/update", "title_id": title["id"], "companions": ["x"]}
    )
    assert (await ws.receive_json())["error"]["code"] == "person_unknown"

    # Automationen haben keine Anmeldung und müssen die Person nennen
    data = {"title": "Dark", "rating": 3}
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "rate", data, blocking=True)
    await hass.services.async_call(DOMAIN, "rate", {**data, "person": "person.anna"}, blocking=True)
    assert [t.rating for t in library.titles] == [None, 3]


async def test_watching_series_together(hass, entry, people):
    me, anna, ben = people
    library = entry.runtime_data
    await add_series(hass)
    await call(hass, "set_progress", title="Dark", season=1, episode=2)
    mine = library.titles[0]
    library.rate(mine, 5)
    library.set_companions(mine, [anna, ben])
    hers = library.get_tmdb(anna, "tv", 100)
    his = library.get_tmdb(ben, "tv", 100)
    assert (hers.status, hers.position, hers.rating) == ("watching", (1, 2), None)
    assert set(hers.companions) == {me, ben}

    library.advance(hers)  # egal, wer tippt
    assert mine.position == his.position == (1, 3)
    assert mine.last_watched == his.last_watched == hers.last_watched is not None
    library.set_progress(mine, 1, 1)  # niemand wird zurückgesetzt
    assert (hers.position, his.position) == ((1, 3), (1, 3))
    library.set_progress(mine, 2, 2)
    assert {t.status for t in (mine, hers, his)} == {"watching"}
    assert hers.position == his.position == (2, 2)
    library.set_status(mine, "watched")
    assert {t.status for t in (mine, hers, his)} == {"watched"}
    assert hers.watched == mine.watched is not None

    library.set_companions(mine, [ben])
    assert (mine.companions, his.companions, hers.companions) == ([ben], [me], [])
    library.set_progress(mine, 0, 0)
    library.remove(mine)
    assert his.companions == []
    assert len(library.titles) == 2


async def test_last_watched_date(hass, entry, people, freezer):
    """„Zuletzt gesehen am“ bei laufenden Serien, auch von Hand und bei den Mitschauenden."""
    me, anna, ben = people
    library = entry.runtime_data
    freezer.move_to("2026-05-01 12:00:00")
    await add_series(hass)
    with pytest.raises(ServiceValidationError):  # Merkliste
        await call(hass, "set_watched_date", title="Dark", date="2026-04-30")
    title = await call(hass, "set_progress", title="Dark", season=1, episode=1)
    assert title["last_seen"] is None
    mine = library.titles[0]
    library.set_companions(mine, [anna, ben])
    hers, his = (library.get_tmdb(u, "tv", 100) for u in (anna, ben))
    library.set_progress(his, 1, 1)
    his.companions = [me, anna]

    title = await call(hass, "set_watched_date", title="Dark", date="2026-04-20")
    assert (title["last_seen"], title["watched"], title["status"]) == ("2026-04-20", None, "watching")
    assert hers.last_seen == his.last_seen == "2026-04-20"
    library.set_watched_date(hers, "2026-04-18")  # Korrektur gilt für alle
    assert mine.last_seen == his.last_seen == "2026-04-18"
    his.last_watched = "2026-04-25T10:00:00+00:00"
    library.set_watched_date(mine, "2026-04-19")  # ein neueres eigenes Datum bleibt
    assert (hers.last_seen, his.last_seen) == ("2026-04-19", "2026-04-25")
    with pytest.raises(ServiceValidationError):
        await call(hass, "set_watched_date", title="Dark", date="2026-05-02")
    assert library.watched_in_year(me, 2026, "tv") == []

    library.advance(mine)
    moment = mine.last_watched
    assert mine.last_seen == "2026-05-01"
    library.set_watched_date(mine, "2026-05-01")  # derselbe Tag ändert nichts
    assert mine.last_watched == moment
    library.set_watched_date(mine, "")
    assert (mine.last_seen, hers.last_seen) == (None, None)


async def test_date_of_dropped_titles(hass, entry, people):
    """„Zuletzt gesehen am“ unter „Abgebrochen“, nur für einen selbst."""
    me, anna, _ = people
    library = entry.runtime_data
    await add_series(hass)
    await call(hass, "set_progress", title="Dark", season=1, episode=1)
    mine = library.titles[0]
    library.set_companions(mine, [anna])
    hers = library.get_tmdb(anna, "tv", 100)
    library.set_watched_date(mine, "2026-04-20")
    assert library.recent(me) == [mine]
    library.set_status(mine, "dropped")
    assert mine.last_seen == "2026-04-20"  # bleibt beim Abbrechen stehen
    title = await call(hass, "set_watched_date", title="Dark", date="2026-04-22")
    assert (title["last_seen"], title["watched"], title["status"]) == ("2026-04-22", None, "dropped")
    assert hers.last_seen == "2026-04-20"
    assert library.recent(me) == library.watched_in_year(me, 2026, "tv") == []
    library.set_status(mine, "watching")
    assert mine.last_seen == "2026-04-22"

    film = await call(hass, "add_title", tmdb_id=200, media_type="movie", status="dropped")
    assert film["last_seen"] is None
    film = await call(hass, "set_watched_date", title="Das Boot", date="2026-04-01")
    assert (film["last_seen"], film["finished"]) == ("2026-04-01", [])


async def test_watching_film_together(hass, entry, people, freezer):
    me, anna, _ = people
    library = entry.runtime_data
    freezer.move_to("2025-03-01 12:00:00")
    await call(
        hass, "add_title", tmdb_id=200, media_type="movie", status="watched", person="person.anna"
    )
    hers = library.titles[0]
    freezer.move_to("2026-05-01 12:00:00")
    await call(hass, "add_title", tmdb_id=200, media_type="movie", status="watched")
    mine = library.get_tmdb(me, "movie", 200)
    library.set_companions(mine, [anna])
    assert hers.finished == ["2025-03-01", "2026-05-01"]
    assert mine.finished == ["2026-05-01"]
    library.set_watched_date(mine, "2026-04-30")
    assert hers.finished == ["2025-03-01", "2026-04-30"]


async def test_sensors_keep_their_ids(hass, tmdb, hass_storage, hass_owner_user):
    """Die Sensoren aus 0.2.0 gehen mit Entitäts-ID an den Besitzer über."""
    owner = await hass.auth.async_get_owner()
    old = {"id": "a", "tmdb_id": 100, "media_type": "tv", "title": "Dark", "status": "watchlist"}
    hass_storage["watchlist"] = {"version": 1, "data": {"titles": [old]}}
    entry = MockConfigEntry(domain=DOMAIN, title="Sofaschaf", data={"api_key": API_KEY})
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, entry.entry_id)}, name="Sofaschaf"
    )
    entities = er.async_get(hass)
    entities.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{entry.entry_id}_watchlist",
        suggested_object_id="kino_merkliste",
        config_entry=entry,
        device_id=device.id,
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("sensor.kino_merkliste").state == "1"
    assert len(er.async_entries_for_config_entry(entities, entry.entry_id)) == 4
    assert [d.id for d in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)] == [
        device.id
    ]
    await hass.config_entries.async_unload(entry.entry_id)
    saved = hass_storage["watchlist"]
    assert (saved["version"], saved["data"]["titles"][0]["user_id"]) == (2, owner.id)


async def test_config_flow(hass, aioclient_mock):
    url = f"{TMDB_API_URL}/configuration"
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    for mock, error in (({"status": 401}, "invalid_auth"), ({"status": 500}, "cannot_connect")):
        aioclient_mock.clear_requests()
        aioclient_mock.get(url, **mock)
        flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"api_key": "x"})
        assert flow["errors"] == {"base": error}
    aioclient_mock.clear_requests()
    aioclient_mock.get(url, json={})
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"api_key": " key "})
    assert flow["type"] == "create_entry"
    assert flow["data"] == {"api_key": "key"}
    await hass.async_block_till_done(wait_background_tasks=True)

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"api_key": "eyJtoken"})
    assert flow["reason"] == "reconfigure_successful"
    assert entry.data["api_key"] == "eyJtoken"
    assert aioclient_mock.mock_calls[-1][3]["Authorization"] == "Bearer eyJtoken"
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_tags(hass, entry, people, hass_ws_client):
    client = await hass_ws_client(hass)
    me, anna, _ = people
    library = entry.runtime_data
    await add_series(hass)
    await call(hass, "add_title", tmdb_id=200, media_type="movie")
    dark, boat = library.titles
    library.set_companions(dark, [anna])
    assert library.tags_of(me) == ["Nochmal schauen", "Top-Serie"]

    # Schreibweise des vorhandenen Tags gilt, neue werden angelegt
    title = await call(hass, "change_tags", title="Dark", add=[" top-serie", "Zeitreise", "zeitreise"])
    assert title["tags"] == ["Top-Serie", "Zeitreise"]
    await call(hass, "change_tags", title=boat.id, add="Top-Serie")
    assert library.tags_of(me) == ["Nochmal schauen", "Top-Serie", "Zeitreise"]
    assert library.get_tmdb(anna, "tv", 100).tags == []
    assert library.tags_of(anna) == ["Nochmal schauen", "Top-Serie"]
    title = await call(hass, "change_tags", title="Dark", add="Krimi", remove=["ZEITREISE", "Gibt es nicht"])
    assert title["tags"] == ["Krimi", "Top-Serie"]
    for bad in (" ", "x" * 41):
        with pytest.raises(ServiceValidationError):
            await call(hass, "change_tags", title="Dark", add=bad)

    async def send(command, **data):
        await client.send_json_auto_id({"type": f"watchlist/{command}", **data})
        return await client.receive_json()

    result = await send("update", title_id=dark.id, add_tag="Familie")
    assert result["result"]["title"]["tags"] == ["Familie", "Krimi", "Top-Serie"]
    result = await send("update", title_id=dark.id, remove_tag="Familie")
    assert result["result"]["title"]["tags"] == ["Krimi", "Top-Serie"]

    # Umbenennen gilt überall, ein vorhandener Name führt beide zusammen
    assert (await send("rename_tag", tag="Top-Serie", name="top-serie"))["success"]
    assert (dark.tags, boat.tags) == (["Krimi", "top-serie"], ["top-serie"])
    assert (await send("rename_tag", tag="Krimi", name="Top-Serie"))["success"]
    assert dark.tags == ["top-serie"]
    assert library.tags_of(me) == ["Familie", "Nochmal schauen", "top-serie", "Zeitreise"]
    assert (await send("rename_tag", tag="Weg", name="Da"))["error"]["code"] == "tag_unknown"

    for tag in library.tags_of(me):
        assert (await send("delete_tag", tag=tag))["success"]
    assert (dark.tags, boat.tags, library.tags_of(me)) == ([], [], [])
    assert library.tags_of(anna) == ["Nochmal schauen", "Top-Serie"]

    # Auch die gelöschten Vorschläge bleiben nach einem Neustart weg
    library.change_tags(dark, add=["Neu"])
    await library.async_flush()
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert entry.runtime_data.tags_of(me) == entry.runtime_data.get_tmdb(me, "tv", 100).tags == ["Neu"]
