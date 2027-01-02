# Sofaschaf für Home Assistant

<img src="custom_components/watchlist/brand/icon.png" alt="Sofaschaf: Schaf in einer Decke mit Popcorn vor dem Fernseher" width="160">

Das **Sofaschaf** merkt sich in Home Assistant, welche Serien und Filme du gesehen hast, bei welcher
Folge du gerade bist und was du noch sehen möchtest. Es bringt eine eigene Seite in der Seitenleiste
mit. Titel, deutsche Beschreibungen und Poster kommen von
[The Movie Database (TMDB)](https://www.themoviedb.org). Deine Listen liegen lokal in Home Assistant.

Es ist das Geschwisterchen vom [Bücherschaf](https://github.com/daniel23883/ha-books).

## Funktionen

- **Vier Listen:** „Schaue ich gerade“, „Merkliste“, „Gesehen“ und „Abgebrochen“.
- **Filtern und sortieren:** nach Serien oder Filmen, Genres, Streaming-Anbietern, Tags, deinen Sternen und
  Personen, mit denen du schaust. Je Filter gehen mehrere zugleich. Große Anbieter
  stehen oben, die übrigen findest du über das Suchfeld. Sortiert wird auf Wunsch von A bis Z, nach Sternen oder
  zuletzt hinzugefügt.
- **Eigene Listen für jede Person**, passend zur Anmeldung in Home Assistant.
- **Zusammen schauen:** Einer trägt ein, bei allen Mitschauenden stimmt der Stand.
- **Zuletzt geschaut** und **Noch nicht zu Ende:** oben stehen die drei Titel mit dem neuesten Datum und
  daneben angefangene Serien, von denen dir erschienene Folgen fehlen.
- **Fortschritt bei Serien:** zuletzt gesehene Staffel und Folge, mit einem Tipp eine Folge weiter,
  dazu Staffelnamen, Folgentitel, das Datum der nächsten Folge und ob die Serie läuft, beendet oder abgesetzt ist.
- **Bewertung** mit 1 bis 5 Sternen für die ganze Serie oder den Film, dazu Notizen und, wenn du magst, das Datum.
- **Eigene Tags** wie „Top-Serie“: im Titel vergeben, neue eintippen, umbenennen oder löschen. Jede Person hat eigene.
- **Suche in deinen Listen:** ein paar Buchstaben zeigen, ob und wo ein Titel schon eingetragen ist.
- **Suche** bei TMDB über Serien und Filme zusammen. Ein Tipp auf einen Treffer öffnet den Dialog,
  in dem du Liste, Folge, Bewertung, Datum und Notizen einträgst. Beschreibung, Genres und TMDB-Note helfen bei
  gleichnamigen Titeln.
- **TMDB-Note:** Durchschnitt und Anzahl der Stimmen stehen oben im Titel.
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

Die Liste wählst du selbst. Von allein wechselt eine Serie nur in diesen Fällen:

- Mit der ersten eingetragenen Folge kommt sie von der Merkliste zu „Schaue ich gerade“.
- Mit „Eine Folge weiter“ kommt sie nach der letzten erschienenen Folge zu „Gesehen“. Erscheinen in der
  laufenden Staffel noch Folgen, bleibt sie bis zum Staffelende unter „Schaue ich gerade“.
- Tippst du unter „Gesehen“ oder „Abgebrochen“ auf „Eine Folge weiter“, schaust du sie wieder gerade.

Wählst du „Gesehen“, springt der Fortschritt auf die letzte Folge. Stellst du danach eine frühere Folge
ein, bleibt die Serie trotzdem unter „Gesehen“. Kommt später eine neue Staffel, bekommt sie dort einen Hinweis.

Unter „Abgebrochen“ steht, was du bewusst nicht weiterschauen willst. Der Fortschritt bleibt stehen, und
die Serie erscheint nicht mehr unter „Noch nicht zu Ende“. „Schaue ich gerade“ zeigt die zuletzt
geschaute Serie zuerst.

„Eine Folge weiter“ kannst du direkt nach dem Tippen
rückgängig machen, das gilt dann auch bei den Mitschauenden. Du findest es als Häkchen unter
„Zuletzt geschaut“ und im Dialog jeder Serie.

Unter „Zuletzt geschaut“ zählt bei Filmen und fertigen Serien „Gesehen am“, bei laufenden Serien
„Zuletzt gesehen am“. Das füllt „Eine Folge weiter“ selbst aus, und du kannst es im Titel ändern.
Nachträge ohne Datum und Abgebrochenes erscheinen dort nicht. Auch unter „Abgebrochen“ kannst du
eintragen, wann du zuletzt etwas davon gesehen hast.

Ein „Gesehen am“ geht dabei nicht verloren: Frühere Daten bleiben gespeichert, und die Statistik zählt
den Titel in jedem Jahr, in dem du ihn beendet hast. Wechselst du noch am selben Tag zurück, gilt das
als Versehen und das Datum verfällt.

## Mehrere Personen

Die Listen hängen am Benutzer, der in Home Assistant angemeldet ist. Neue Personen starten mit leeren
Listen. Einträge aus Version 0.2.0 und älter gehören nach dem Update dem Besitzer der
Home-Assistant-Installation.

Im Dialog eines Titels legst du unter **Zusammen mit** fest, wer mitschaut. Dort stehen alle Personen
mit eigener Anmeldung, die sich schon einmal angemeldet haben.

- Jede eingetragene Folge, „Gesehen“ und das Datum gelten bei allen Mitschauenden, egal wer tippt.
- Sterne, Notizen und Tags bleiben persönlich, ebenso die Merkliste, „Abgebrochen“ und ein
  zurückgestellter Fortschritt. Tippt einer auf „Eine Folge weiter“, steht die Serie wieder bei allen unter
  „Schaue ich gerade“, außer bei denen, die sie abgebrochen haben.
- Fehlt der Titel bei jemandem, kommt er dort dazu. Wer schon weiter ist, wird nicht zurückgesetzt.
- Person abwählen, und ab dann laufen die Listen wieder getrennt.

## Sensoren

Jede Person bekommt eigene Sensoren, sobald sie den ersten Titel hat. Sie sind wie alle Entitäten für
alle Benutzer von Home Assistant sichtbar.

| Sensor | Bedeutung |
| --- | --- |
| Aktuelle Serie | Die Serie, die du zuletzt weitergeschaut hast |
| Merkliste | Anzahl der Titel auf der Merkliste |
| Serien dieses Jahr | In diesem Jahr gesehene Serien |
| Filme dieses Jahr | In diesem Jahr gesehene Filme |

## Aktionen

| Aktion | Zweck |
| --- | --- |
| `watchlist.add_title` | Titel bei TMDB suchen und aufnehmen, auf Wunsch gleich „Zusammen mit“ (`companions`) |
| `watchlist.set_status` | Titel auf eine andere Liste setzen |
| `watchlist.set_progress` | Zuletzt gesehene Staffel und Folge eintragen |
| `watchlist.next_episode` | Eine Folge weiter |
| `watchlist.rate` | 1 bis 5 Sterne vergeben, 0 entfernt die Bewertung |
| `watchlist.set_watched_date` | „Gesehen am“ eintragen, bei laufenden Serien und Abgebrochenem „Zuletzt gesehen am“ |
| `watchlist.set_notes` | Notizen schreiben, ein leerer Text löscht sie |
| `watchlist.change_tags` | Tags vergeben (`add`) und entfernen (`remove`), neue werden angelegt |
| `watchlist.change_companions` | „Zusammen mit“ setzen: Personen hinzufügen (`add`) und entfernen (`remove`) |
| `watchlist.get_titles` | Alle Titel einer Person auslesen, auf Wunsch nur eine Liste oder Art |

Alle Aktionen haben das Feld `person`. Ohne Angabe gelten sie für den, der sie ausführt. Automationen
laufen ohne Anmeldung und brauchen das Feld, sobald mehrere Personen Listen haben.

```yaml
action: watchlist.next_episode
data:
  title: Dark
  person: person.anna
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
