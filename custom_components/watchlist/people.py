"""Personen, die das Sofaschaf nutzen."""

from __future__ import annotations

from collections.abc import Iterable

from homeassistant.auth.models import TOKEN_TYPE_NORMAL
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError

from .const import DOMAIN
from .library import WatchLibrary


@callback
def _linked(hass: HomeAssistant) -> dict[str, str]:
    """Benutzer, die zu einer Person gehören, mit deren Namen."""
    return {
        user_id: state.name
        for state in hass.states.async_all("person")
        if (user_id := state.attributes.get("user_id"))
    }


async def async_get_names(hass: HomeAssistant) -> dict[str, str]:
    """Namen aller Benutzer, bevorzugt der Name der Person."""
    linked = _linked(hass)
    return {
        user.id: linked.get(user.id) or user.name or "Unbekannt"
        for user in await hass.auth.async_get_users()
        if not user.system_generated
    }


async def async_get_people(hass: HomeAssistant, library: WatchLibrary) -> dict[str, str]:
    """Wer mitschauen kann: Personen, die sich schon angemeldet haben oder Listen besitzen.

    Technische Benutzer, etwa für MQTT, melden sich nie an der Oberfläche an.
    """
    linked = _linked(hass)
    names = await async_get_names(hass)
    return {
        user.id: names[user.id]
        for user in await hass.auth.async_get_users()
        if user.id in names
        and user.is_active
        and (
            user.id in library.users
            or (
                user.id in linked
                and any(t.token_type == TOKEN_TYPE_NORMAL for t in user.refresh_tokens.values())
            )
        )
    }


async def async_check_companions(
    hass: HomeAssistant, library: WatchLibrary, ids: Iterable[str]
) -> None:
    """Nur wer mitschauen kann, darf unter „Zusammen mit“ stehen."""
    if (wanted := set(ids)) and not wanted <= set(await async_get_people(hass, library)):
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="person_unknown")


def user_of(hass: HomeAssistant, person: str) -> str:
    """Benutzer zu einer Person."""
    state = hass.states.get(person)
    if user_id := state and state.attributes.get("user_id"):
        return user_id
    raise ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="person_without_login",
        translation_placeholders={"person": person},
    )


async def async_resolve_companions(
    hass: HomeAssistant, library: WatchLibrary, persons: Iterable[str]
) -> list[str]:
    """Benutzer zu Personen, die mitschauen sollen."""
    ids = [user_of(hass, person) for person in persons]
    await async_check_companions(hass, library, ids)
    return ids


async def async_resolve_user(
    hass: HomeAssistant, library: WatchLibrary, person: str | None, context: Context
) -> str:
    """Wessen Listen eine Aktion meint.

    Ohne Angabe zählt, wer die Aktion ausführt. Automationen und Add-ons laufen ohne eigene
    Anmeldung, dann genügt es, wenn nur eine Person Listen hat.
    """
    if person:
        return user_of(hass, person)
    user = await hass.auth.async_get_user(context.user_id) if context.user_id else None
    if user and not user.system_generated:
        return user.id
    if len(library.users) == 1:
        return library.users[0]
    raise ServiceValidationError(translation_domain=DOMAIN, translation_key="person_missing")
