# Sofaschaf für Home Assistant

<img src="custom_components/watchlist/brand/icon.png" alt="Sofaschaf: Schaf in einer Decke mit Popcorn vor dem Fernseher" width="160">

Das **Sofaschaf** merkt sich in Home Assistant, welche Serien und Filme du gesehen hast, bei welcher
Folge du gerade bist und was du noch sehen möchtest. Es bringt eine eigene Seite in der Seitenleiste
mit. Titel, deutsche Beschreibungen und Poster kommen von
[The Movie Database (TMDB)](https://www.themoviedb.org). Deine Listen liegen lokal in Home Assistant.

Es ist das Geschwisterchen vom [Bücherschaf](https://github.com/daniel23883/ha-books).

## Funktionen

- **Drei Listen:** „Schaue ich gerade“, „Merkliste“ und „Gesehen“, filterbar nach Serien, Filmen und Genre.
- **Fortschritt bei Serien:** zuletzt gesehene Staffel und Folge, mit einem Tipp eine Folge weiter.
- **Bewertung** mit 1 bis 5 Sternen für die ganze Serie oder den Film, dazu Notizen und, wenn du magst, das Datum.
- **Suche** bei TMDB über Serien und Filme zusammen. Ein Tipp auf einen Treffer öffnet den Dialog,
  in dem du Liste, Folge, Bewertung oder Datum einträgst.
- **Streaming-Anbieter:** bei welchen Diensten ein Titel in Deutschland im Abo läuft.
- **Link „Mehr auf TMDB“** zur zuletzt gesehenen Folge.
- **Statistik:** Gesehenes pro Monat oder Jahr und die Verteilung der Bewertungen.
- **Sensoren und Aktionen** für Automationen.

## Installation

Voraussetzung ist Home Assistant 2025.8.0 oder neuer und ein kostenloser API-Schlüssel aus dem
[TMDB-Konto](https://www.themoviedb.org/settings/api).

1. In HACS **⋮ → Benutzerdefinierte Repositories** öffnen.
2. `https://github.com/daniel23883/ha-watchlist` eintragen, Kategorie **Integration**.
3. „Sofaschaf“ herunterladen und Home Assistant neu starten.
4. **Einstellungen → Geräte & Dienste → Integration hinzufügen → Sofaschaf** wählen und den
   TMDB-Schlüssel eintragen.

Ohne HACS: den Ordner `custom_components/watchlist` nach `config/custom_components/` kopieren und
Home Assistant neu starten.

## So wechseln Serien die Liste

- Mit der ersten eingetragenen Folge kommt eine Serie zu „Schaue ich gerade“.
- Nach der letzten erschienenen Folge kommt sie zu „Gesehen“. Erscheinen in der laufenden Staffel
  noch Folgen, bleibt sie bis zum Staffelende unter „Schaue ich gerade“.
- Gibt es später eine neue Staffel, bleibt die Serie unter „Gesehen“ und bekommt einen Hinweis.
  Erst wenn du weiterschaust, wechselt sie zurück. Die Bewertung bleibt erhalten.

Die Liste lässt sich jederzeit auch von Hand ändern.

## Sensoren

| Sensor | Bedeutung |
| --- | --- |
| Aktuelle Serie | Die Serie, die du zuletzt weitergeschaut hast |
| Merkliste | Anzahl der Titel auf der Merkliste |
| Serien dieses Jahr | In diesem Jahr gesehene Serien |
| Filme dieses Jahr | In diesem Jahr gesehene Filme |

## Aktionen

| Aktion | Zweck |
| --- | --- |
| `watchlist.add_title` | Titel bei TMDB suchen und aufnehmen |
| `watchlist.set_status` | Titel auf eine andere Liste setzen |
| `watchlist.set_progress` | Zuletzt gesehene Staffel und Folge eintragen |
| `watchlist.next_episode` | Eine Folge weiter |
| `watchlist.rate` | 1 bis 5 Sterne vergeben, 0 entfernt die Bewertung |
| `watchlist.set_watched_date` | „Gesehen am“ eintragen |

```yaml
action: watchlist.next_episode
data:
  title: Dark
```

## Daten

Deine Listen stehen in `config/.storage/watchlist` und sind in den Sicherungen von Home Assistant
enthalten. An TMDB gehen nur Suchbegriffe und die Nummern der Titel, nicht deine Bewertungen oder
Notizen. Poster und Anbieter-Logos lädt dein Browser direkt von TMDB. Serien werden täglich, beendete
Serien und Filme wöchentlich mit TMDB abgeglichen.

## Hinweis zu TMDB und JustWatch

This product uses the TMDB API but is not endorsed or certified by TMDB.

Die Angaben zu Streaming-Anbietern stammen von [JustWatch](https://www.justwatch.com/de) und kommen
über TMDB.
