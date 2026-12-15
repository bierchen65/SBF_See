# SBF See Quiz offline auf dem iPhone

Die App gibt es in zwei Versionen:

| | Flask-Version (`app.py`) | Offline-App / PWA (`docs/`) |
|---|---|---|
| Läuft auf | PC, mit `python app.py` | iPhone, iPad und jedem Browser, auch im Flugmodus |
| Lernstand | `user_stats.json` / `exam_results.json` | im Speicher des Geräts (Safari) |
| Wird erzeugt | – | mit `build_pwa.py` aus den Templates und JSONs |

Die Flask-Version bleibt die Quelle. Die PWA ist eine Kopie, die `build_pwa.py` daraus baut.

## 1. Einmalig: GitHub Pages einschalten

1. Den Ordner `docs/` committen und auf GitHub pushen.
2. Auf github.com im Repo **Settings → Pages** öffnen.
3. Unter *Build and deployment* einstellen:
   - **Source:** Deploy from a branch
   - **Branch:** `main`, Ordner **`/docs`**
   - auf **Save** klicken.
4. Nach etwa 1–2 Minuten ist die App erreichbar unter
   **https://bierchen65.github.io/SBF_See/**

> GitHub Pages ist bei kostenlosen Konten nur für **öffentliche** Repos verfügbar.
> Die Seite ist dann für jeden erreichbar, der den Link kennt.

## 2. Auf dem iPhone installieren

1. Die Adresse oben in **Safari** öffnen. Andere Browser auf dem iPhone können keine Web-Apps installieren.
2. Unten auf **Teilen** (Quadrat mit Pfeil) tippen und **„Zum Home-Bildschirm“** wählen.
3. Die App einmal **mit Internet** über das neue Icon öffnen und kurz warten. Dabei speichert sie alle Fragen und Bilder (ca. 1,2 MB) auf dem iPhone.
4. Ab jetzt funktioniert sie **auch offline**, zum Beispiel im Flugmodus oder auf dem Boot.

## 3. Lernstand zwischen PC und iPhone übertragen

Der Lernstand wird pro Gerät gespeichert. Um ihn zu übertragen:

1. Auf dem einen Gerät **Statistiken → „⬇️ Lernstand exportieren“** wählen. Auf dem iPhone öffnet sich das Teilen-Menü, zum Beispiel für „In Dateien sichern“, AirDrop oder Mail.
2. Auf dem anderen Gerät **Statistiken → „⬆️ Lernstand importieren“** wählen und die Datei auswählen.

Achtung: Der Import **ersetzt** den Lernstand auf dem Zielgerät, er wird nicht zusammengeführt.

Tipp: Exportiere ab und zu eine Sicherung. iOS kann die Daten von Web-Apps löschen, die lange nicht geöffnet wurden. Liegt die App auf dem Home-Bildschirm, passiert das normalerweise nicht.

## 4. Nach Änderungen an Fragen, Keywords oder Seiten

Die PWA aktualisiert sich nicht von selbst aus den JSONs. Nach jeder Änderung so neu bauen:

```
uv run --no-project --with flask --with truststore python build_pwa.py
```

Danach `docs/` committen und pushen. Das iPhone holt sich die neue Version beim nächsten Öffnen mit Internet. Manchmal muss man die App dafür einmal schließen und neu öffnen.

`build_pwa.py` lädt die Bilder von elwis.de einmalig nach `docs/images/` herunter. Schon vorhandene Bilder lädt es nicht erneut.
