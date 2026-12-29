"""Konstanten für das Sofaschaf."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "watchlist"
APP_NAME: Final = "Sofaschaf"

STORAGE_KEY: Final = DOMAIN
STORAGE_VERSION: Final = 2

STATUS_WATCHLIST: Final = "watchlist"  # Merkliste
STATUS_WATCHING: Final = "watching"  # Schaue ich gerade (nur Serien)
STATUS_WATCHED: Final = "watched"  # Gesehen
STATUS_DROPPED: Final = "dropped"  # Abgebrochen
STATUSES: Final = (STATUS_WATCHLIST, STATUS_WATCHING, STATUS_WATCHED, STATUS_DROPPED)

TYPE_TV: Final = "tv"
TYPE_MOVIE: Final = "movie"
MEDIA_TYPES: Final = (TYPE_TV, TYPE_MOVIE)

SERIES_PLANNED: Final = "planned"
SERIES_RUNNING: Final = "running"
SERIES_ENDED: Final = "ended"
SERIES_CANCELED: Final = "canceled"

ATTR_TITLE: Final = "title"
ATTR_TMDB_ID: Final = "tmdb_id"
ATTR_MEDIA_TYPE: Final = "media_type"
ATTR_STATUS: Final = "status"
ATTR_SEASON: Final = "season"
ATTR_EPISODE: Final = "episode"
ATTR_RATING: Final = "rating"
ATTR_NOTES: Final = "notes"
ATTR_DATE: Final = "date"
ATTR_ADD: Final = "add"
ATTR_REMOVE: Final = "remove"
ATTR_PERSON: Final = "person"
ATTR_COMPANIONS: Final = "companions"

SERVICE_ADD_TITLE: Final = "add_title"
SERVICE_SET_STATUS: Final = "set_status"
SERVICE_SET_PROGRESS: Final = "set_progress"
SERVICE_NEXT_EPISODE: Final = "next_episode"
SERVICE_RATE: Final = "rate"
SERVICE_SET_WATCHED_DATE: Final = "set_watched_date"
SERVICE_SET_NOTES: Final = "set_notes"
SERVICE_CHANGE_TAGS: Final = "change_tags"
SERVICE_CHANGE_COMPANIONS: Final = "change_companions"
SERVICE_GET_TITLES: Final = "get_titles"

# Tags, die jede Person zum Start vorfindet
DEFAULT_TAGS: Final = ("Nochmal schauen", "Top-Serie")
MAX_TAG_LENGTH: Final = 40

SIGNAL_UPDATED: Final = f"{DOMAIN}_updated"
SIGNAL_NEW_USER: Final = f"{DOMAIN}_new_user"

TMDB_API_URL: Final = "https://api.themoviedb.org/3"
TMDB_LANGUAGE: Final = "de-DE"
TMDB_REGION: Final = "DE"  # für die Streaming-Anbieter

# Laufende Serien einmal am Tag abgleichen, beendete und Filme einmal pro Woche
# (gelegentlich kommt doch noch eine Staffel, und die Streaming-Anbieter wechseln).
REFRESH_CHECK_INTERVAL: Final = timedelta(hours=1)
REFRESH_RUNNING: Final = timedelta(hours=23)
REFRESH_ENDED: Final = timedelta(days=7)
REFRESH_PAUSE: Final = 0.25  # Sekunden zwischen zwei Abfragen
