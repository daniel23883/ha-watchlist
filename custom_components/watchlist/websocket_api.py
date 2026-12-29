"""WebSocket-Befehle für das Panel."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import asdict
from functools import wraps
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import DOMAIN, MEDIA_TYPES, SIGNAL_UPDATED, STATUSES
from .library import Title, WatchLibrary, get_library
from .people import async_get_people
from .tmdb import TmdbAuthError, TmdbError

type _Handler = Callable[
    [HomeAssistant, WatchLibrary, websocket_api.ActiveConnection, dict[str, Any]],
    Awaitable[Any],
]


@callback
def async_setup(hass: HomeAssistant) -> None:
    """Befehle registrieren."""
    for command in (
        ws_subscribe,
        ws_search,
        ws_details,
        ws_season,
        ws_add,
        ws_update,
        ws_next,
        ws_undo_next,
        ws_delete,
        ws_rename_tag,
        ws_delete_tag,
    ):
        websocket_api.async_register_command(hass, command)


def _command(func: _Handler):
    """Bibliothek bereitstellen, Ergebnis senden und Fehler verständlich melden."""

    @websocket_api.async_response
    @wraps(func)
    async def wrapper(
        hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
    ) -> None:
        try:
            result = await func(hass, get_library(hass), connection, msg)
        except TmdbAuthError:
            connection.send_error(
                msg["id"],
                "invalid_auth",
                "TMDB lehnt den API-Schlüssel ab. Du kannst ihn unter Einstellungen → "
                "Geräte & Dienste → Sofaschaf neu eintragen.",
            )
        except TmdbError:
            connection.send_error(
                msg["id"],
                "tmdb_failed",
                "TMDB ist gerade nicht erreichbar. Bitte später noch einmal versuchen.",
            )
        except HomeAssistantError as err:
            connection.send_error(
                msg["id"],
                err.translation_key or "failed",
                str(err),
                translation_key=err.translation_key,
                translation_domain=err.translation_domain,
                translation_placeholders=err.translation_placeholders,
            )
        else:
            connection.send_result(msg["id"], result)

    return wrapper


def _snapshot(library: WatchLibrary, user_id: str, people: dict[str, str]) -> dict[str, Any]:
    return {
        "titles": [library.as_json(title) for title in library.titles_of(user_id)],
        "recent": [title.id for title in library.recent(user_id)],
        "unfinished": [title.id for title in library.unfinished(user_id)],
        "tags": library.tags_of(user_id),
        "people": [{"id": key, "name": name} for key, name in people.items() if key != user_id],
    }


async def _check_companions(hass: HomeAssistant, library: WatchLibrary, ids: list[str]) -> None:
    if ids and not set(ids) <= set(await async_get_people(hass, library)):
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="person_unknown")


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/subscribe"})
@websocket_api.async_response
async def ws_subscribe(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Die eigenen Titel liefern, danach bei jeder Änderung erneut."""
    try:
        library = get_library(hass)
    except HomeAssistantError:
        connection.send_error(msg["id"], "not_loaded", "Das Sofaschaf ist nicht geladen.")
        return
    user_id = connection.user.id
    people = await async_get_people(hass, library)

    @callback
    def forward() -> None:
        try:
            snapshot = _snapshot(get_library(hass), user_id, people)
        except HomeAssistantError:
            return
        connection.send_message(websocket_api.event_message(msg["id"], snapshot))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(
        hass, SIGNAL_UPDATED, forward
    )
    connection.send_result(msg["id"])
    connection.send_message(
        websocket_api.event_message(msg["id"], _snapshot(library, user_id, people))
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/search",
        vol.Required("query"): vol.All(str, vol.Length(min=1, max=200)),
        vol.Optional("media_type"): vol.In(MEDIA_TYPES),
    }
)
@_command
async def ws_search(hass, library, connection, msg) -> dict[str, Any]:
    """Bei TMDB suchen."""
    results = await library.client.async_search(msg["query"], msg.get("media_type"))
    return {"results": [asdict(result) for result in results]}


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/details",
        vol.Required("tmdb_id"): vol.All(int, vol.Range(min=1)),
        vol.Required("media_type"): vol.In(MEDIA_TYPES),
    }
)
@_command
async def ws_details(hass, library, connection, msg) -> dict[str, Any]:
    """Angaben zu einem Suchtreffer, ohne ihn zu speichern."""
    details = await library.client.async_details(msg["media_type"], msg["tmdb_id"])
    return {"title": library.as_json(Title(**asdict(details)))}


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/season",
        vol.Required("tmdb_id"): vol.All(int, vol.Range(min=1)),
        vol.Required("season"): vol.All(int, vol.Range(min=1)),
    }
)
@_command
async def ws_season(hass, library, connection, msg) -> dict[str, Any]:
    """Folgentitel einer Staffel für die Auswahl."""
    return {"names": await library.async_season_names(msg["tmdb_id"], msg["season"])}


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/add",
        vol.Required("tmdb_id"): vol.All(int, vol.Range(min=1)),
        vol.Required("media_type"): vol.In(MEDIA_TYPES),
        vol.Required("status"): vol.In(STATUSES),
        vol.Inclusive("season", "progress"): vol.All(int, vol.Range(min=1)),
        vol.Inclusive("episode", "progress"): vol.All(int, vol.Range(min=1)),
        vol.Optional("rating", default=0): vol.All(int, vol.Range(min=0, max=5)),
        vol.Optional("watched", default=""): vol.All(str, vol.Length(max=10)),
        vol.Optional("notes", default=""): vol.All(str, vol.Length(max=10000)),
        vol.Optional("companions", default=list): [str],
    }
)
@_command
async def ws_add(hass, library, connection, msg) -> dict[str, Any]:
    """Einen Titel mit den Angaben aus dem Dialog hinzufügen."""
    await _check_companions(hass, library, msg["companions"])
    details = await library.client.async_details(msg["media_type"], msg["tmdb_id"])
    title = library.add(
        connection.user.id,
        details,
        msg["status"],
        progress=(msg["season"], msg["episode"]) if "season" in msg else None,
        watched=msg["watched"],
        rating=msg["rating"] or None,
        notes=msg["notes"],
        companions=msg["companions"],
    )
    return {"title": library.as_json(title)}


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/update",
        vol.Required("title_id"): str,
        vol.Optional("status"): vol.In(STATUSES),
        vol.Inclusive("season", "progress"): vol.All(int, vol.Range(min=0)),
        vol.Inclusive("episode", "progress"): vol.All(int, vol.Range(min=0)),
        vol.Optional("rating"): vol.All(int, vol.Range(min=0, max=5)),
        vol.Optional("watched"): vol.All(str, vol.Length(max=10)),
        vol.Optional("watched_again"): True,
        vol.Optional("remove_earlier"): str,
        vol.Optional("companions"): [str],
        vol.Optional("notes"): vol.All(str, vol.Length(max=10000)),
        vol.Optional("add_tag"): str,
        vol.Optional("remove_tag"): str,
    }
)
@_command
async def ws_update(hass, library, connection, msg) -> dict[str, Any]:
    """Liste, Fortschritt, Bewertung, Datum, Notizen oder Tags ändern."""
    title = library.find(connection.user.id, msg["title_id"])
    if "companions" in msg:
        await _check_companions(hass, library, msg["companions"])
        library.set_companions(title, msg["companions"])
    if "status" in msg:
        library.set_status(title, msg["status"])
    if "season" in msg:
        library.set_progress(title, msg["season"], msg["episode"])
    if "watched" in msg:
        library.set_watched_date(title, msg["watched"])
    if "watched_again" in msg:
        library.watch_again(title)
    if "remove_earlier" in msg:
        library.remove_earlier(title, msg["remove_earlier"])
    if "rating" in msg:
        library.rate(title, msg["rating"] or None)
    if "notes" in msg:
        library.set_notes(title, msg["notes"])
    if "add_tag" in msg:
        library.change_tags(title, add=[msg["add_tag"]])
    if "remove_tag" in msg:
        library.change_tags(title, remove=[msg["remove_tag"]])
    return {"title": library.as_json(title)}


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/next_episode", vol.Required("title_id"): str}
)
@_command
async def ws_next(hass, library, connection, msg) -> dict[str, Any]:
    """Eine Folge weiter."""
    title = library.find(connection.user.id, msg["title_id"])
    library.advance(title)
    return {"title": library.as_json(title)}


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/undo_next_episode", vol.Required("title_id"): str}
)
@_command
async def ws_undo_next(hass, library, connection, msg) -> dict[str, Any]:
    """„Eine Folge weiter“ zurücknehmen."""
    title = library.find(connection.user.id, msg["title_id"])
    library.undo_advance(title)
    return {"title": library.as_json(title)}


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/delete", vol.Required("title_id"): str}
)
@_command
async def ws_delete(hass, library, connection, msg) -> None:
    """Einen Titel löschen."""
    library.remove(library.find(connection.user.id, msg["title_id"]))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/rename_tag",
        vol.Required("tag"): str,
        vol.Required("name"): str,
    }
)
@_command
async def ws_rename_tag(hass, library, connection, msg) -> None:
    """Einen eigenen Tag umbenennen."""
    library.rename_tag(connection.user.id, msg["tag"], msg["name"])


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/delete_tag", vol.Required("tag"): str}
)
@_command
async def ws_delete_tag(hass, library, connection, msg) -> None:
    """Einen eigenen Tag löschen."""
    library.delete_tag(connection.user.id, msg["tag"])
