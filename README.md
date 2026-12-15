# SBF See Quiz

Lern-App für die Theorieprüfung zum **Sportbootführerschein See (SBF See)**: alle 285 Fragen des amtlichen Fragenkatalogs, Lernen nach Themen, Wackelkandidaten, die 15 amtlichen Prüfungsbögen und eine Statistik zum Lernfortschritt.

Es gibt zwei Versionen:

- **Flask-App** (`app.py`): läuft auf dem PC im Browser.
- **Offline-App / PWA** (`docs/`): läuft auf iPhone, iPad und Android, auch ohne Internet. Sie wird aus der Flask-App gebaut.

## Funktionen

- **Lernen nach Katalog oder Thema**: alle Fragen, Basisfragen (72), Spezifische Fragen See (213) oder eines von 10 Themen:

  | Thema | Fragen | Thema | Fragen |
  |---|---|---|---|
  | Recht & Definitionen | 27 | Fahr- und Ausweichregeln | 34 |
  | Schifffahrtszeichen & Schallsignale | 44 | Lichterführung & Signalkörper | 41 |
  | Wetter - Natur - Umweltschutz | 33 | Betonnung | 15 |
  | Seemannschaft & Motorkunde | 21 | Leuchtfeuer | 19 |
  | Sicherheit & Notfall | 34 | Navigation | 17 |

- **Antworten werden gemischt**, damit man sich nicht die Position merkt.
- **Hervorgehobene Schlüsselwörter** (`highlighted_keywords`): Bei langen, ähnlichen Antworten wird der entscheidende Teil der richtigen Antwort markiert.
- **Wackelkandidaten**: Fragen, die öfter falsch als richtig beantwortet wurden, lassen sich gezielt üben.
- **Prüfungsmodus**: die 15 festen amtlichen Fragebögen mit je 30 Fragen (7 Basis + 23 See) in fester Reihenfolge, 60-Minuten-Timer und echter Bestehensregel (mindestens 5/7 Basis **und** mindestens 18/23 See). Anschließend gibt es eine Auswertung mit den richtigen Antworten.
- **Statistik**: Lernstand pro Katalog und Thema (neu, in Arbeit, sicher, Wackelkandidat) sowie die Ergebnisse jedes Prüfungsbogens. Beides lässt sich einzeln zurücksetzen.
- **Lernstand exportieren/importieren**: als JSON-Datei, zum Übertragen zwischen PC und Handy.
- **Fragenübersicht**: alle Fragen mit richtiger Antwort, filterbar nach Katalog und Thema, mit Suche.

## Flask-App starten (PC)

Voraussetzung ist Python 3.10 oder neuer.

```powershell
pip install -r requirements.txt
python app.py
```

Danach <http://127.0.0.1:5000> im Browser öffnen. Einen anderen Port wählt man mit der Umgebungsvariable `PORT`.

Mit [uv](https://docs.astral.sh/uv/) geht es auch ohne Installation:

```powershell
uv run --no-project --with flask python app.py
```

Der Lernstand wird in `user_stats.json` gespeichert, die Prüfungsergebnisse in `exam_results.json`.

> Die App läuft ohne Debug-Modus. Nach Änderungen an `app.py` oder an den Templates muss der Server neu gestartet werden.

## Offline-App fürs Handy (PWA)

Die PWA ist dieselbe App ohne Server: `pwa/api.js` beantwortet die API-Aufrufe der Seiten direkt im Browser. Den Lernstand speichert sie im Speicher des Geräts. Ein Service Worker hält alle Seiten, Fragen und Bilder (ca. 1,5 MB) offline vor.

### Bauen

```powershell
uv run --no-project --with flask --with truststore --with cryptography python build_pwa.py
```

`build_pwa.py` fragt nach dem **Passwort für die App** (mindestens 8 Zeichen, zweimal eingeben) und erzeugt den Ordner `docs/` aus den Templates, den Fragen-JSONs, `pruefungsboegen.json` und `static/style.css`. Die Bilder lädt es einmalig von elwis.de in den Cache `.pwa_cache/images/`.

Statt der Eingabe kann das Passwort auch in der Umgebungsvariable `SBF_PWA_PASSWORD` stehen.

### Passwortschutz

Die Handy-App ist durch ein Passwort geschützt:

- Fragen, Prüfungsbögen und Bilder liegen in `docs/` **nur verschlüsselt** vor (`data/app.enc.json`, AES-256-GCM, Schlüssel per PBKDF2-SHA256 mit 600.000 Runden). Ohne Passwort ist die App nicht nutzbar.
- Beim ersten Öffnen erscheint die Anmeldeseite. Danach merkt sich das Gerät den Schlüssel, nicht das Passwort. Die App startet dann ohne erneute Eingabe, auch offline.
- Abmelden geht über „🔒 Abmelden“ unten auf der Startseite. Der Lernstand bleibt dabei erhalten.
- **Passwort ändern:** einfach mit neuem Passwort neu bauen und `docs/` pushen. Alle Geräte müssen sich danach neu anmelden.
- Das Passwort wird nirgends gespeichert. Wer es vergisst, baut einfach mit einem neuen.

Was der Schutz **nicht** abdeckt: Die Seiten selbst und der Code sind sichtbar. Und bei öffentlichem Repo kann jeder die Fragen-JSONs im Repo ansehen. Ein starkes Passwort ist wichtig, weil die verschlüsselte Datei öffentlich herunterladbar ist und Angreifer Passwörter offline durchprobieren können.

**Nach jeder Änderung an Fragen, Keywords oder Seiten neu bauen** und `docs/` committen. Sonst zeigt die Handy-App den alten Stand.

### Veröffentlichen

`docs/` ist eine rein statische Website und lässt sich auf jedem Webspace betreiben:

- **GitHub Pages** (nur bei öffentlichem Repo kostenlos): *Settings → Pages → Deploy from a branch → `main` / `/docs`*.
  Die App ist dann unter `https://<benutzername>.github.io/SBF_See/` erreichbar.
- **Netlify Drop**: den Ordner `docs` auf <https://app.netlify.com/drop> ziehen. Das funktioniert auch bei privatem Repo.

### Auf dem iPhone installieren

1. Die Adresse in **Safari** öffnen. Andere Browser auf dem iPhone können keine Web-Apps installieren.
2. **Teilen → „Zum Home-Bildschirm“** wählen.
3. Die App einmal **mit Internet** öffnen und ein paar Sekunden warten. Danach funktioniert sie auch im Flugmodus.

Den Lernstand vom PC übernimmst du so: am PC unter *Statistiken* auf „Lernstand exportieren“ klicken, die Datei aufs iPhone schicken und dort „Lernstand importieren“ wählen. Achtung: Der Import **ersetzt** den Lernstand auf dem Zielgerät.

## Projektstruktur

```
app.py                        Flask-App: Seiten, API, Prüfungsmodus
basisfragen.json              72 Basisfragen (Nr. 1–72)
Spezifische Fragen See.json   213 spezifische Fragen See (Nr. 73–285)
pruefungsboegen.json          die 15 amtlichen Prüfungsbögen
templates/                    Seiten der Flask-App
static/style.css              gemeinsames Stylesheet
user_stats.json               Lernstand (wird von der App geschrieben)
exam_results.json             Prüfungsergebnisse (wird von der App geschrieben)

build_pwa.py                  baut die Offline-App nach docs/
pwa/                          Quellen nur für die Offline-App
  api.js                        API der Flask-App in JavaScript (Lernstand im Browser)
  sw.js                         Service Worker (Offline-Speicher)
  results.html                  Ergebnisseite ohne Server-Rendering
  login.html                    Anmeldeseite (Passwortschutz)
  salt.txt                      Salt für die Schlüsselableitung (nicht geheim, bitte nicht löschen)
  manifest.webmanifest, icons/  App-Name und Icons für den Home-Bildschirm
docs/                         fertige Offline-App, verschlüsselt (generiert, nicht von Hand ändern)

praser.py                     liest die Fragen aus den ELWIS-HTML-Seiten ein
basisfragen.html              ELWIS-Seite der Basisfragen (Eingabe für praser.py)
Spezifische Fragen See.html   ELWIS-Seite der spezifischen Fragen (Eingabe für praser.py)
```

### Aufbau einer Frage

```json
{
  "id": 47,
  "question": "Was bedeutet ...?",
  "category": "basisfragen",
  "subcategory": "lichter",
  "images": [{"url": "https://www.elwis.de/...", "title": "..."}],
  "answers": [
    {"letter": "a", "text": "Richtige Antwort ...", "highlighted_keywords": ["entscheidendes Wort"]},
    {"letter": "b", "text": "..."},
    {"letter": "c", "text": "..."},
    {"letter": "d", "text": "..."}
  ]
}
```

- Die **richtige Antwort ist immer `a`**, so wie im amtlichen Katalog. Die App mischt die Antworten beim Anzeigen.
- `highlighted_keywords` sind Textstellen der richtigen Antwort, die markiert werden. Sie werden als regulärer Ausdruck gesucht. Sonderzeichen wie `( ) [ ] . * + ?` sollten darin deshalb nicht vorkommen.
- `subcategory` ist einer der Themen-Schlüssel aus `SUBCATEGORIES` in `app.py`.

### Fragen neu einlesen (`praser.py`)

`praser.py` erzeugt aus den gespeicherten ELWIS-Seiten neue Fragen-JSONs. Die vorhandenen JSONs enthalten von Hand gepflegte Keywords und Themen. Deshalb **überschreibt der Parser sie nicht**, sondern schreibt nach `*.neu.json`. Nur mit `--force` werden die JSONs ersetzt; vorher wird eine Sicherung `*.json.bak` angelegt.

```powershell
uv run --no-project --with beautifulsoup4 python praser.py
```

## Quellen

- Fragen und Bilder: [Fragenkatalog SBF See, ELWIS](https://www.elwis.de/DE/Sportschifffahrt/Sportbootfuehrerscheine/Fragenkatalog-See/Fragenkatalog-See-node.html) (Wasserstraßen- und Schifffahrtsverwaltung des Bundes)
- Zusammensetzung der 15 Prüfungsbögen: [nautik-trainer.de](https://nautik-trainer.de/sbf-see-fragebogen.php). Für Fragebogen 1 abgeglichen mit der [Leseprobe der Prüfungsbögen von Brackmann](https://www.charter-logbuch.de/pdfs/leseprobe-pdf-pruefungsboegen-sbf-see.pdf).
- Ablauf und Bestehensregeln der Prüfung: [Infoblatt der Nautigo-Bootsschule](https://nautigo.org/wp-content/uploads/2023/03/01-See-Pruefung.pdf)

Die Navigationsaufgabe der Prüfung (Katalog-Nr. 286–300) ist nicht enthalten.
