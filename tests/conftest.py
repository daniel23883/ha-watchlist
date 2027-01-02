"""Fixtures."""

import re

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.watchlist.const import DOMAIN, TMDB_API_URL

API_KEY = "geheimer-schluessel"


def series(**changes):
    """TMDB-Antwort für eine Serie: S1 mit 3 Folgen, S2 mit 2 Folgen, beendet."""
    return {
        "id": 100,
        "name": "Dark",
        "original_name": "Dark",
        "first_air_date": "2017-12-01",
        "overview": "Vier Familien in Winden.",
        "poster_path": "/dark.jpg",
        "genres": [{"id": 1, "name": "Drama"}],
        "vote_average": 8.4,
        "vote_count": 7000,
        "status": "Ended",
        "seasons": [
            {"season_number": 0, "episode_count": 4, "air_date": "2017-01-01"},
            {"season_number": 1, "episode_count": 3, "air_date": "2017-12-01"},
            {"season_number": 2, "episode_count": 2, "air_date": "2019-06-21"},
        ],
        "last_episode_to_air": {"season_number": 2, "episode_number": 2},
        "next_episode_to_air": None,
        **changes,
    }


MOVIE = {
    "id": 200,
    "title": "Das Boot",
    "original_title": "Das Boot",
    "release_date": "1981-09-17",
    "overview": "",
    "poster_path": None,
    "runtime": 149,
    "genres": [],
    "translations": {
        "translations": [{"iso_639_1": "en", "data": {"overview": "A submarine."}}]
    },
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Custom Integrations erlauben."""
    return


@pytest.fixture(autouse=True)
def no_pause(monkeypatch):
    """Mit angehaltener Uhr würde die Pause nie enden."""
    monkeypatch.setattr("custom_components.watchlist.REFRESH_PAUSE", 0)


def mock_seasons(aioclient_mock):
    """Folgentitel: Die zweite Folge hat bei TMDB nur einen Platzhalter."""
    aioclient_mock.get(
        re.compile(rf"{re.escape(TMDB_API_URL)}/tv/\d+/season/\d+"),
        json={"episodes": [{"name": "Geheimnisse"}, {"name": "Folge 2"}, {"name": "Lügen"}]},
    )


@pytest.fixture
def tmdb(aioclient_mock):
    """TMDB mit einer Serie und einem Film."""
    aioclient_mock.get(f"{TMDB_API_URL}/tv/100", json=series())
    aioclient_mock.get(f"{TMDB_API_URL}/movie/200", json=MOVIE)
    aioclient_mock.get(
        f"{TMDB_API_URL}/search/tv",
        json={
            "results": [
                {"id": 101, "name": "Das Boot – Die Serie"},
                {"id": 100, "name": "Dark", "genre_ids": [1, 9], "vote_average": 8.4, "vote_count": 7000},
            ]
        },
    )
    aioclient_mock.get(
        f"{TMDB_API_URL}/genre/tv/list", json={"genres": [{"id": 1, "name": "Drama"}]}
    )
    aioclient_mock.get(f"{TMDB_API_URL}/genre/movie/list", status=500)
    aioclient_mock.get(
        f"{TMDB_API_URL}/search/movie", json={"results": [{"id": 200, "title": "Das Boot"}]}
    )
    mock_seasons(aioclient_mock)
    return aioclient_mock


@pytest.fixture
async def entry(hass, tmdb, hass_admin_user):
    """Integration einrichten."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    hass.config.language = "de"
    entry = MockConfigEntry(domain=DOMAIN, title="Sofaschaf", data={"api_key": API_KEY})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry
