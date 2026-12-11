# Frog Jump – Projektkontext für Claude

Lies diese Datei vor jeder Änderung. Sie beschreibt Aufbau, Arbeitsweise, getroffene
Entscheidungen und geplante Erweiterungen.

## Der Mensch hinter dem Projekt

- Sebastian Asen, GitHub `sebastianasen`; das Projekt liegt in der Organisation `AgenticBas`.
- Kommunikation **auf Deutsch**, oft vom Handy aus: kurze Antworten, Ergebnis zuerst.
- Spiel-Texte auf Deutsch. Code-Kommentare und Commit-Nachrichten auf Englisch.
- Herkunft: Erinnerung an ein Spiel „Frog Jump“ auf drei Grundschul-PCs (~2006/2007),
  ein Nachbau des DOS-Spiels *Perestroika*/*Toppler* (1990). Der Modus „Klassisch“ soll sich
  wie diese Erinnerung anfühlen: rechteckiges Feld, Bienen ausweichen, Bienen werden schneller.

## Links

- Spiel (GitHub Pages): https://agenticbas.github.io/FrogJump/
- Repo: https://github.com/AgenticBas/FrogJump
- Zusätzlich gibt es eine ältere Kopie als Claude-Artefakt (Slug `28b1b33a-a665-4648-8658-a1307f60365a`).
  Solange es öffentlich geteilt ist, kann eine Sitzung ohne Netzwerkzugang es nicht ändern; der Nutzer muss
  es dafür kurz auf „Nur du“ stellen. Maßgeblich ist das Repo.

## Aufbau

| Pfad | Inhalt |
|---|---|
| `index.html` | Das komplette Spiel, Vanilla JS + Canvas, keine Abhängigkeiten, ~1500 Zeilen, inkl. `window.FJ` (Mehrspieler-Hooks) |
| `mp/config.js` | Supabase-URL und anon key (leer = Mehrspieler „noch nicht eingerichtet“) |
| `mp/net.js` | `window.FJNet`: Lobby, Räume, Presence, Host-Wahl; Transport Supabase Realtime (Phoenix-Websocket, ohne Bibliothek) oder `local` (BroadcastChannel, für Tests) |
| `mp/ui.js` | Mehrspieler-Oberfläche und Ablauf (Raumliste, Warteraum, Mini-Rangliste, Geister, Rundenende) |
| `mp/leaderboard.js` | `window.FJBoard`: Online-Rangliste über Supabase-RPC (fetch, ohne Bibliothek) |
| `supabase/migrations/` | Datenbank-Schema der Online-Rangliste (Tabellen, Namensfilter, Funktionen) |
| `docs/rangliste.md` | Online-Rangliste: Regeln, Namensfilter, Moderation im Dashboard, Ideen |
| `docs/feedback.md` | Feedback-Formular (Tabelle `fj_feedback`, nur schreibbar) und wie Sebastian es liest |
| `docs/profil.md` | „Mein Profil“: ein Name pro Gerät, Erfolge (lokal), Profil per Code auf ein anderes Gerät übertragen |
| `docs/mp-wertung.md` | Mehrspieler-Wertung: Elo, Monats-Saisons, Stufen, Abzeichen, Ablauf und Schutz |
| `docs/mp-gesamtranking.md` | Notiz: Möglichkeiten für ein Mehrspieler-Gesamt-Ranking (Raum-Wertung, Supabase, Elo/OpenSkill, Saisons) |
| `docs/ux-desktop.md` | UI/UX-Review der großen Desktop-Ansicht: Befunde, Umsetzung, offene Ideen |
| `docs/unterstuetzen.md` | Bewertung „Spenden“-Knopf (Impressum, Steuer, GitHub Sponsors) – noch nicht umgesetzt |
| `docs/multiplayer-konzept.md`, `docs/mp-contract.md` | Abgestimmtes Konzept und Schnittstellen zwischen Kern, Netz und Oberfläche |
| `manifest.webmanifest`, `sw.js`, `icons/`, `screenshots/` | Web-App (Home-Bildschirm, offline). Bei jeder Änderung an gecachten Dateien `CACHE` in `sw.js` hochzählen (`frogjump-vN`) |
| `impressum.html`, `datenschutz.html` | Rechtliches (siehe unten) |
| `robots.txt` + `<meta name="robots" content="noindex">` | Bewusst nicht für Suchmaschinen freigegeben; Startseite und `thumb.jpg` bleiben für Link-Vorschauen (Teams, WhatsApp) erreichbar, `og:image` mit absoluter URL |
| `FrogJump.apk` | Ältere Android-App (WebView mit `assets/index.html`). **Wird seit 11. Dezember 2026 nicht mehr angeboten** (Wunsch des Nutzers): Installation nur noch als Web-App, Datei bleibt im Repo |
| `tools/build_apk.py`, `tools/icons/` | Baut die APK **ohne Android-SDK** (binäres Manifest, handgeschriebene `classes.dex`, `resources.arsc` mit Icon) |
| `android/` | Klassisches Gradle-Projekt (Alternative, nicht verwendet). `android/app/src/main/assets/index.html` = Kopie von `index.html` |
| `tools/test/smoke.py` | Rauchtest mit Playwright (keine JS-Fehler, beide Modi, alle Level, Service Worker) |
| `tools/test/balance.py` | Schwierigkeits-Bot: Erfolgsquote, Todesursachen, Bedeckung je Level |
| `tools/test/ghost_buzz.py` | Simulation: wie stark summende Geister den Führenden stören, je Abklingzeit-Regel und Geisterzahl |
| `tools/test/feedback.py` | Test des Feedback-Formulars mit nachgebautem Supabase |
| `tools/test/rename.py` | Test Namensänderung: Anzeige (Menü-Chip, Kopfzeile, Seitenleiste), Umbenennen lokal und online (`fj_rename_player`), Offline-Nachholen, Game Over |
| `tools/test/daily.py` | Test Tageskarte und Garderobe: Zählen beim Öffnen, Karte einmal pro Tag, Serie, Dezember-Hut, Einladungslink, Hut wählen, alle Hüte und Muster zeichnen |
| `tools/test/profile.py` | Test „Mein Profil“: Name überall, Erfolge, Hinweis, Übertragungs-Code zwischen zwei Browser-Kontexten (nachgebautes Supabase) |
| `tools/test/intro.py` | Test Einführung: automatisch beim ersten Öffnen (`?intro=1`), alle Mini-Filme zeichnen, zweiter Besuch → Menü, Kurzfassung im Warteraum per Einladungslink |
| `tools/test/board.py` | Test der Online-Rangliste mit nachgebautem Supabase (Eintragen, Namensfehler, Reiter, Melden, kein HTML in Namen) |
| `tools/test/mp/` | Mehrspieler-Tests: `flow.py` (3 Spieler, kompletter Ablauf, `--land` für Querformat), `shared.py` (gemeinsame Teiche), `sync.py` (Modus „Zusammen“), `load8.py` (Nachrichten-Budget mit 8 Spielern), `rating.py` (Elo-Wertung), `ghost_pc.py` (Geister-Steuerung am PC), `invite.py` (Einladungslink), `net_local.py`, `net_supabase.py` (gegen nachgebauten Server) |

`index.html` (+ `mp/*.js`) ist die einzige Quelle für das Spiel. Dieselbe Datei läuft im Browser, als Web-App und in der APK:
Service Worker, Install-Knopf und Impressum-Links schalten sich nur ein, wenn die Seite über http(s) kommt und
die Dateien daneben liegen (HEAD-Abfrage). In der APK (`file://`) bleiben sie unsichtbar.

## Spiel-Logik (in `index.html`)

- Feste Simulation mit 60 Ticks/s (`TICK`), Rendering per `requestAnimationFrame`.
- Objekte: `store` (localStorage, Präfix `frogjump.`), `Sound` (WebAudio-Synth, keine Audiodateien),
  `pond` (Feld, Blätter, Bienen, Käfer, Bonusse), `game` (Zustände, Punkte, Leben, Level), `view` (Animationen/Effekte),
  danach Zeichenfunktionen (`drawLily`, `drawFrog`, `drawBee`, `drawBug`, `drawStar`, …), HUD/UI, Eingabe.
- Zustände von `game.state`: `menu`, `banner`, `play`, `dying`, `clear`, `paused`, `over`, `win`.
- Blatt-Lebenszyklus: `status` wächst von `startSize*DENS` um `decay` pro Tick; ab `DEAD` versunken (Ringe),
  ab `MAXS` unsichtbar, nach `wait` Ticks taucht es neu auf. Bienen/Käfer betreten nur Blätter unter `SAFE`.
- `LEVELS`: Tabelle mit 25 Zeilen, je 16 Werte (Feldgröße, Startgröße, Zerfall, Wiederkehr-Verzögerung,
  Bonus-Chancen, Bienen-/Käfer-Chancen). **Level 1–7 sind eigens abgestimmt**, ab Level 8 stammen die Werte
  aus Toppler (2005, René Puschinger).
- `levelFor(n)` liefert die Werte je Modus:
  - **Wachsend** (`grow`): Tabelle wie sie ist. Obergrenze der Bedeckung 80 % nur in Level 1–7 (`CAP_LEVELS`, `CAP_PLAY`).
  - **Klassisch** (`fixed`): immer 11 × 7 (`FIXED_COLS/ROWS`), Blätter starten in voller Größe (Zerfall entsprechend
    schneller), Obergrenze 80 % in allen Leveln, eigener Bienenplan `classicBees` (1. Biene L3, 2. L8, 3. L15, 4. L22)
    und Tempo `classicBeeSpeed` (+3,5 % je Level).
- Bestenliste und „Weiter“-Spielstand je Modus getrennt: `scores` / `scores.fixed`, `save` / `save.fixed`.
- Online-Rangliste (Dezember 2026, siehe `docs/rangliste.md`): Häkchen beim Game Over (vorausgewählt; Lauf schlechter als der heutige Bestwert → kein Häkchen, Hinweis `#onlineBest`), Reiter Gerät/Heute/Woche/Gesamt,
  Sieger gestern/letzte Woche, ⚑ Melden. **Zielzeile im Einzelspiel** (8.12.2026, Objekt `goals`): Abstand zu eigenem Rekord, Tagessieg und Gesamtsieg (einmal pro Spiel ohne Geräte-Kennung geladen, `goals.dayBoard` teilt die Tagesliste mit der Seitenleiste); Handy/kleine Bildschirme `#goalLine` unter der Kopfzeile mit dem nächsten Ziel, PC-Seitenleiste `#sideTargets` mit allen drei plus nächstem Platz heute (ersetzt im Lauf die Kachel `#sideGoal`, `#side.targets`). **Reihenfolge überall: erst Level, dann Punkte** (`byRank` im Spiel, `fj_board` in der Datenbank). `game.playTicks` zählt die Spielzeit (auch im Spielstand) für die Plausibilitätsprüfung.
  Supabase-Funktionen `fj_submit_score`, `fj_leaderboard`, `fj_champions`, `fj_report_score`; Tabellen nur über diese erreichbar.
  Sperrwörter stehen nur in der Tabelle `fj_banned_words`, nicht im Repo. Schema-Änderungen als neue Datei in `supabase/migrations/`
  und per Supabase-MCP (`apply_migration`) einspielen.
- **Mein Profil** (Menü „👤 Profil“, siehe `docs/profil.md`): ein Name pro Gerät (`frogjump.name`, Kopie in `frogjump.mpname`, `window.FJProfile`),
  Name sichtbar im Menü-Chip (Desktop: Kopfzeile und Seitenleiste, `updateWho()`), Umbenennen zieht Online-Einträge und Elo mit (`profile.rename`, `fj_rename_player`, Datenschutz Punkt 6), 50 Erfolge in Stufen Bronze/Silber/Gold/Diamant (36 Einzelspiel, 14 Mehrspieler über `FJ.achRound`), Frosch-Rang aus Teichpunkten und wählbarer Titel (`ach.rank()`, `ach.title()`, `FJProfile.badge()`, im Mehrspieler als Presence `badge`), **Tageskarte** beim ersten Öffnen am Tag (`daily`, `#ovDaily`, der Tag zählt beim Öffnen) und **Garderobe** mit 16 Hüten und 11 Mustern (`HATS`, `PATS`, `wardrobe`, `drawHat`, `drawPattern`, `frogjump.wardrobe`; Hut und Muster auch im Mehrspieler sichtbar, Führender mit goldenem Ring statt Krone) (`ACH`, `ach`, `frogjump.achievements`, Statistik `frogjump.stats`; Feier `celebrate()`, „Neu freigeschaltet“ beim Game Over, „Nächstes Ziel“ im Menü und in der Seitenleiste), Elo/Abzeichen mit Supabase; Gerätewechsel per 10-Minuten-Code
  (`fj_profile_code_create`/`fj_profile_code_redeem`, übernimmt die Geräte-Kennung). Datenschutz Punkt 6b.
- Feedback (Menü „💬 Feedback geben“, nur mit Supabase-Konfiguration): Art + Text + Version/Plattform/grobes Gerät → `fj_submit_feedback`. Siehe `docs/feedback.md`.
- **Design-Umbau Paket 1** (7. Dezember 2026, Plan im Claude-Doc „FrogJump: Design-Review und Umbauplan“): Kopfzeile mit Level/Punkten/Leben/Pause nur im Spiel (`body.inmenu`, im Menü schwebt die Kopfzeile nur mit Ton und Spieler-Chip); Enter/Leertaste auf einem Knopf = dieser Knopf, Escape = Zurück (`escBack`); Game Over zeigt den Profilnamen (`#nameAs`, „ändern“ öffnet `#name`) und hat „Nochmal“ (`#bOverAgain`), „Bestenliste“ (`#bOverOk`), „Menü“ (`#bOverMenu`), `finishOver(next)`; Mehrspieler überspringt den Namensschritt mit gültigem Profilnamen („Name ändern“ in der Raumliste; Tests löschen den Namen vor `#bMp`, weil Tabs denselben Speicher teilen); Karten mit fester Fußzeile `.card-foot` (nicht bei Höhe ≤ 520 px); Warteraum: Gäste sehen eine Zusammenfassung statt der Host-Schalter (`#ovMpRoom.guest`, `.mp-hostset`), Start/Verlassen nebeneinander unten; große Bildschirme: `#app` bis `max(1320px, 170vh)`, Seitenleiste `--side-w` (270/310/360 px), ab 2200×1300 größere Karten und Kopfzeile. **Paket 2**: Startseite = Titel, Spieler-Chip, zwei Kacheln „Einzelspiel“ (`#bSolo` → `#ovSolo` mit Modus-Karten `[data-mode]`, Rekord je Modus, `#bContinue`/`#bPlay`, `renderSolo()`) und „Mehrspieler“ (`#bMp`, von `mp/ui.js` in `#menuTiles` gesetzt), nächstes Ziel, Symbolzeile Profil/Bestenliste/So geht's/Optionen; `#ovSettings` mit Ton-Schalter (`#bSoundSet`), App installieren, Feedback, Impressum/Datenschutz, Version (`data-close="ovSettings"` führt dorthin zurück); Designsystem-Tokens in `:root` (`--surface-*`, `--line*`, `--r-*`, `--fs-*`, `--font` ohne Trebuchet) und gemeinsame Regeln für Beschriftungen, Felder, Fokus-Rahmen; Profil mit Reitern Ich/Erfolge/Mehr (`#pfTabs`, `pfTab()`, Sektionen `data-pftab`; „Mehr“ nur mit Supabase); Desktop ab 1200 px: Seitenleiste auch neben der Startseite (oben ausgerichtet, ohne Kopfzeilen-Chip); Handy quer: kompakte Startseite. **Paket 3**: „So geht's“ als Seiten (`#hpTrack`, `.hp-page`, Objekt `hp`; seit 8. Dezember 2026 5 Seiten mit Mini-Filmen, siehe unten); Bestenliste mit Umschalter Einzelspiel/Mehrspieler (`#hsKind`, Mehrspieler = Elo) und Modus (`#hsModes`); PC ab 1200 px im Spiel linke Spalte `#status` (Level, Modus, Punkte, Leben, Steuerung; `order:-1`, gefüllt in `hud()`), Kopfzeilen-Werte dort ausgeblendet; Touch-Ziele ≥ 36 px in der Bestenliste.
- **Einführung mit Mini-Filmen** (8. Dezember 2026, Wunsch: Neulinge verstehen das Spiel beim ersten Mal nicht): jede „So geht's“-Seite zeigt eine
  kurze Endlos-Szene, gezeichnet mit der echten Spielgrafik (`FILM_SCENES`, `filmDraw`, eine Animationsschleife `film`; tauscht kurz `ctx`/`cell`/`W`/`H`/`view.time`
  wie `drawFrogInto`), keine Videodateien. Szenen: zum Stern hüpfen (mit Wisch-/Pfeiltasten-Hinweis), Blatt versinkt (Countdown-Ring), Biene jagt und
  verschwindet mit ❔, Punkte und Käfer, Mehrspieler-Geistbiene (Frosch fällt ins Wasser → Geist „Du“, Pfeil zum Führenden, blauen Punkt wegfressen, im Kreis erschrecken mit 🐝-Knopf/Leertaste; nutzt `drawGhost`, `drawFrogMP`). Ganz neue Spieler (`intro.fresh`: noch kein Tag und kein Sprung gezählt) bekommen sie beim ersten Öffnen automatisch
  („Willkommen!“, Überspringen / Los geht's!); gesehen = `frogjump.intro`. Kommt ein neuer Spieler über einen Einladungslink, läuft stattdessen eine Kurzfassung
  im Warteraum (`introStrip()`, `FJ.introStrip`, `#hpStrip`, von `mp/ui.js` in `openRoom` eingesetzt, wechselt nach jeder Szene, ✕ blendet aus).
  Automatisierte Browser (`navigator.webdriver`, also alle Tests) überspringen das automatische Zeigen, außer mit `?intro=1`. Test: `tools/test/intro.py`.
- Desktop (ohne Touch, ab 1000×600): zentrierte Fläche, Tastenleiste in der Kopfzeile, Mausklick springt Richtung Klick, ab 1200 px Seitenleiste `#side` (Rekord, Heute online, nächstes Ziel; Objekt `side`). Siehe `docs/ux-desktop.md`.
- **Installation als Web-App statt APK** (11. Dezember 2026, Wunsch: APK-Weg vorerst ruhen lassen, Leute sollen den Browser-Link möglichst automatisch installieren können, besonders am Desktop): Objekt `install` in `index.html`. Chrome/Edge/Samsung liefern `beforeinstallprompt`, das wird aufgehoben (`install.deferred`) und per eigenem Knopf ausgelöst (ein Klick öffnet den Installationsdialog des Browsers; ganz ohne Klick erlauben Browser es nicht). Startseite: Leiste `#installBar` „Als App installieren“ nur mit Prompt oder auf iPhone/iPad (Safari); ✕ blendet sie 14 Tage aus (`frogjump.installHide`); nicht in automatisierten Browsern. Optionen: „📲 Als App installieren“ (`#bInstall`) überall im Browser-Tab. Karte `#ovInstall` zeigt „Jetzt installieren“ oder die Schritte für dieses Gerät (`install.kind()`, `install.STEPS`: iOS, Android Chrome/Samsung/Firefox, Chrome, Edge, Mac-Safari „Zum Dock hinzufügen“, Firefox-PC → Chrome/Edge empfehlen) plus aufklappbar alle anderen, und „Installations-Link teilen“. Link `?installieren` öffnet die Karte direkt beim Start. Nichts davon erscheint in der installierten App (`display-mode` standalone/fullscreen/minimal-ui) oder in der APK. Manifest mit `id`, `screenshots` (wide/narrow, `screenshots/*.jpg`, für den größeren Installationsdialog in Chrome), `categories`. Neue Screenshots mit Name „Frosch“ erzeugen, nie mit echtem Spielernamen.
- **Vollbild auf dem Handy** (11. Dezember 2026, Anlass: Chromes neue untere Leiste mit Home/Neuer Tab/Tabs blieb im Spiel stehen und überdeckte den Teich, weil sie nur beim Scrollen verschwindet und das Spiel nie scrollt): Objekt `fullscreen` fordert Vollbild an beim Tippen auf die Kacheln Einzelspiel/Mehrspieler, in `#ovSolo`, im Mehrspieler-Warteraum und bei `game.newGame` – nicht mehr während eines Levels (Chromes Hinweis „Ziehe zum Beenden…“ lag sonst über dem Steuerkreuz). Im Vollbild (Hochformat) bleibt unter dem Steuerkreuz immer ~104 px frei (`body.fs-on`), genau dort erscheint Chromes Hinweis; so verschiebt sich während eines Levels nichts, egal wie lange der Hinweis steht (Nutzerwunsch: kein Layout-Wechsel im Spiel). Der obere Sicherheitsabstand (Kamera-Ausschnitt) liegt in der Kopfzeile statt in `#app`, damit er nicht als leerer Streifen erscheint. Nur Touch-Geräte im Browser-Tab (nicht installierte Web-App, nicht APK). Abschaltbar in Optionen „⛶ Vollbild beim Spielen“ (`frogjump.fullscreen`, `#fsRow`/`#bFullSet`). Zusätzlich `layout()` bei `visualViewport`-Resize und `fullscreenchange`.
- Versionsnummer `APP_VERSION` steht unten im Menü. Übernimmt ein neuer Service Worker, erscheint „Neue Version verfügbar“
  mit Knopf zum Neuladen (`#updateNote`). Vibration (`vibrate()`) beim Sterben und beim Gesummt-Werden (nur Android).
- Zufall: `mulberry32` mit String-Seed; pro Level zwei Ströme (`pond.rp` Blätter/Stern, `pond.ra` Tiere/Überraschungen),
  jedes Blatt hat zusätzlich einen eigenen Generator. Einzelspiel: neuer zufälliger Seed je Levelstart.

### Mehrspieler (umgesetzt, Supabase-Projekt eingerichtet)

- Ablauf und Regeln: `docs/multiplayer-konzept.md`; Schnittstellen und Nachrichten: `docs/mp-contract.md`.
- Host-Einstellung **Teiche**: „Jeder eigener“ (jeder spielt seinen Teich mit Seed `seed:level`) oder „Gemeinsam“
  (alle im selben Level auf einem Teich; ein Gerät pro Level rechnet und schickt Snapshots, die anderen folgen, Übergabe beim Verlassen)
  oder „Zusammen“ (`sync`: ein Teich, wer den Stern hat, wartet eingefroren am Start des nächsten Levels und schaut den anderen zu;
  weiter geht es erst, wenn alle Aktiven das Level geschafft haben, `FJ.waiting()`/`FJ.releaseLevel()`, Test `tools/test/mp/sync.py`).
  Spiel-Zustände `ghost` (tot, zuschauen) und `done` (L25 geschafft).
- **Andere Frösche** (gemeinsame Teiche, Wunsch nach Spieler-Feedback 7. Dezember 2026): Sichtbarkeit pro Gerät wählbar
  (`frogjump.peerLook`: `full` 70 % / `light` 40 %, Standard / `faint` 18 %; `PEER_LOOKS`, `FJ.peerLook()`), im Warteraum unter „Andere Frösche“
  und in der Runde per 👁-Knopf in der Leiste. Der eigene Frosch bekommt bei anderen Fröschen auf dem Teich einen weißen Ring und ein „Du“-Schild (`drawOwnMark`).
- **Froschfarben**: 10 Farben (`FROG_COLORS` in `index.html`), Auswahl im Warteraum, jede Farbe nur einmal pro Raum
  (Lieblingsfarbe in `frogjump.mpColor`), Farbpunkte in Spielerliste und Mini-Rangliste.
- **Nachrichten-Budget** (Supabase Free: 100 Events/s pro Projekt, jede Zustellung zählt → eine Nachricht kostet n Events):
  `mp/net.js` bündelt wartende Nachrichten (`_b`), wichtige (`act`, `buzzed`, `end`, `start`, `pop`) gehen sofort; `mp/ui.js` (`shareBudget`)
  teilt 70 Events/s auf: Führender/Teich-Besitzer ×6, Geister ×2, übrige ×1. Test: `tools/test/mp/load8.py [--shared]` (8 Spieler ≈ 72 Events/s).
- Geister: Einführungskarte beim Ausscheiden (`#mpGhostIntro`), gestrichelter Erschreck-Kreis um den Führenden, gelber Pfeil zu ihm, eigener Geist „Du“. Fressen automatisch beim Überfliegen blauer Punkte (kein Knopf); Rückmeldung für Geister bei Treffern (`buzzed`/`ate` mit `by`, `FJ.ghostFeedback`).
- **Mehrspieler-Wertung (Elo)**: Häkchen im Warteraum (vorausgewählt, Herausnehmen wird gemerkt); jedes Gerät meldet am Rundenende die Reihenfolge, gewertet ab 2 übereinstimmenden Meldungen; Monats-Saisons, Stufen, Abzeichen; Reiter „🏅 Elo“ in der Bestenliste. Siehe `docs/mp-wertung.md`.
- Geister nur beim Führenden (gewollt, gegen Mobbing), max. 5 gleichzeitig, 4,5 Felder/s, Erschrecken (intern „buzz“) nur bis 1,5 Felder vom Frosch des Führenden, Abklingzeit −5 % je weiterem Geist (simuliert mit `tools/test/ghost_buzz.py`, Optionen `--smart`, `--range=`, `--speed=`).
- Supabase-Projekt `FrogJump` (Ref `gypcyqancymdgqzbqjdg`, Region EU), Publishable key in `mp/config.js` (öffentlich gedacht).
  Ohne Werte zeigt „Mehrspieler“ einen Hinweis. `?mp=local` erzwingt immer den lokalen Test-Transport (mehrere Tabs).
  Verbindung zu Supabase erst beim Öffnen von „Mehrspieler“, nie beim Laden des Spiels.
- Einladungslink `?raum=CODE` (Knopf „Freunde einladen“, Web-Share oder Zwischenablage; aus der APK mit der GitHub-Pages-Adresse):
  öffnet direkt die Namenseingabe und tritt danach dem Raum bei. Vor jeder Runde Countdown 3‑2‑1 (`COUNTDOWN_MS`).
- Supabase-Teil nur gegen einen nachgebauten Server getestet; die offenen Protokoll-Annahmen stehen oben in `mp/net.js`.
  Beim ersten echten Test mit Supabase-Projekt (Region EU Frankfurt, Realtime öffentliche Kanäle erlauben) prüfen.

### Abstimmung, die der Nutzer so gewollt hat (nicht ohne Rückfrage ändern)

- Keine langen Wartezeiten am Anfang, aber auch nicht trivial.
- Das Feld ist in Level 1–7 (bzw. im Klassisch-Modus immer) **nie ganz voll** (max. 80 %), schwankt aber natürlich.
- Bienen ab Level 3; im Klassisch-Modus geht es vor allem ums Ausweichen.
- Vor und nach Änderungen an der Schwierigkeit `tools/test/balance.py` laufen lassen und die Zahlen vergleichen.

## Arbeitsablauf

1. Repo klonen (Ordner nicht `frogjump` nennen, falls der lokal schon belegt ist).
2. Ändern, dann `python3 tools/test/smoke.py` (muss „errors: none“ melden). Bei Balancing zusätzlich `balance.py`.
3. Gecachte Dateien geändert → `CACHE` in `sw.js` hochzählen (zuletzt v51). `index.html`/`mp/*.js` geändert → nach `android/app/src/main/assets/` kopieren.
   Mehrspieler geändert → zusätzlich `tools/test/mp/flow.py`, `shared.py`, `sync.py`, `ghost_pc.py`, `net_local.py` und `invite.py` laufen lassen.
   Bestenliste geändert → `tools/test/board.py`; Feedback geändert → `tools/test/feedback.py`; Profil/Erfolge geändert → `tools/test/profile.py`, `tools/test/rename.py` und `tools/test/daily.py`; „So geht's“/Einführung geändert → `tools/test/intro.py`.
4. Neue APK nötig → siehe unten.
5. Commit (Englisch) und direkt auf `main` pushen; GitHub Pages ist 1–2 Minuten später aktuell.
   Diese Sitzungen können **keine Branches auf GitHub löschen** (Proxy). Branches also vermeiden oder den Nutzer
   bitten, sie zu löschen.

### APK bauen

```
python3 tools/build_apk.py index.html tools/icons unsigned.apk
cp unsigned.apk FrogJump.apk
jarsigner -keystore frog.keystore -digestalg SHA-256 -sigalg SHA256withRSA FrogJump.apk frog
```

- `versionCode`/`versionName` in `tools/build_apk.py` (Funktion `build_manifest`) vor jedem Release erhöhen (zuletzt 7 / 1.6; dazu `APP_VERSION` in `index.html` gleich halten).
- Der **Signierschlüssel ist nicht im Repo** (und darf nie hinein, `.gitignore` sperrt `*.keystore`). Sebastian hat ihn in
  `FrogJump-Android.zip` (Ordner `signing/`, dort steht auch das Passwort). Ohne denselben Schlüssel lässt sich ein Update
  nicht über die alte App installieren. Fehlt er: nachfragen, nicht einfach einen neuen erzeugen.
- Die APK zielt auf `targetSdk 28`, `minSdk 24`, v1-Signatur, nur Berechtigung `INTERNET` (für Mehrspieler). Wer `targetSdk ≥ 30` will, braucht
  APK-Signatur v2 und ausgerichtete Ressourcen (zipalign) – dann besser das Android-SDK/Gradle-Projekt verwenden.
- Prüfen ohne Gerät: die APK mit einem Parser auslesen (z. B. androguard 3.3.5), `jarsigner -verify`.

## Rechtliches (Stand Dezember 2026)

- **Impressum ohne Anschrift**: bewusste Entscheidung des Nutzers. Begründung „privates, nicht kommerzielles
  Hobbyprojekt für Familie und Freunde“; dazu passen `noindex`/`robots.txt` und kein öffentliches Bewerben.
  Nicht stillschweigend „korrigieren“; bei Bedarf den Nutzer auf das Restrisiko hinweisen (c/o-Adresse als Ausweg).
- **Datenschutzerklärung** beschreibt den jetzigen Stand: Einzelspiel sammelt nichts, GitHub protokolliert IP-Adressen;
  localStorage bleibt auf dem Gerät; Mehrspieler ohne Speicherung; Feedback (Punkt 7, Art. 6 Abs. 1 lit. f, Löschung nach spätestens 12 Monaten); Mehrspieler-Wertung (Punkt 6a, Häkchen, lit. b, Rundenmeldungen ≤ 30 Tage); Profil-Übertragung (Punkt 6b, Code 10 Minuten, einmalig, lit. b); Online-Rangliste (Punkt 6) speichert Spitzname, Ergebnis und
  zufällige Geräte-Kennung, wenn der Spieler das Häkchen setzt (Rechtsgrundlage Art. 6 Abs. 1 lit. b, keine Einwilligung), Löschung per E-Mail; APK mit Internet-Berechtigung (Mehrspieler und Rangliste). **Jede neue Funktion, die Daten verarbeitet
  oder übers Netz geht, muss im selben Commit in `datenschutz.html` beschrieben werden.**
- Keine externen Ressourcen (Schriften, CDNs, Analytics) einbinden, sonst stimmt die Datenschutzerklärung nicht mehr.
- Lizenz: MIT, Copyright Sebastian Asen. Dank an Perestroika (Locis, 1990) und Toppler (René Puschinger, 2005) in der README.
- Grafik und Töne sind selbst gemacht; keine fremden Assets übernehmen.

## Geplante Erweiterungen (Reihenfolge mit dem Nutzer abgestimmt)

1. **Partymodus (2–10 Spieler, ein Gerät, reihum)**: Namen eingeben, alle spielen dasselbe Level mit gleichem Zufall
   (der seedbare Zufall existiert seit dem Mehrspieler-Umbau), Rangliste nach jeder Runde,
   Sieger nach z. B. 5 Runden. Keine Daten, keine Änderung an der Datenschutzerklärung nötig.
2. **Online-Rangliste**: **umgesetzt** (Dezember 2026), Datenbank eingespielt, Datenschutzerklärung erweitert.
   Läuft auf GitHub Pages sofort; die APK braucht dafür einen Neubau (Signierschlüssel vom Nutzer).
   Ideen und Moderation: `docs/rangliste.md`.
3. **Online-Multiplayer (bis 10 Spieler, eigene Handys)**: **umgesetzt** (Dezember 2026), Supabase eingerichtet,
   wartet auf den ersten Test mit echten Geräten. Einladungslink und Countdown sind drin. Weitere Ideen: Wiedereinstieg als Geist,
   Zuschauen in laufenden Runden, Emoji-Reaktionen, Spieler entfernen. Konzept siehe
   **`docs/multiplayer-konzept.md`** (Raumliste + Code, Host-Einstellungen, jeder auf eigenem Teich mit gleichem Seed,
   Bienen-Geist beim Führenden mit Bonus-Fressen und Summen, Supabase Realtime in der EU).
   Ebenfalls in der Datenschutzerklärung beschreiben.
4. Ideen ohne Termin: Modus „Frosch gegen Biene“ (ein Spieler steuert die Biene), Koop-Modus.

## Bekannte Grenzen

- Kein echtes Gerät zum Testen: APK und iOS-Web-App nur strukturell bzw. im Headless-Chromium geprüft.
- iPhone: keine native App ohne Mac und Apple-Developer-Account; nur Web-App über Safari „Zum Home-Bildschirm“.
- Online-Rangliste: Schummeln lässt sich in einem reinen Browserspiel nicht ganz verhindern (nur Plausibilitätsprüfung + Melden).
- APK 1.6 enthält die Online-Rangliste noch nicht (Neubau nötig).
- Mehrspieler: Supabase-Transport nie gegen einen echten Server getestet; Wiedereinstieg nach Verbindungsabbruch fehlt noch.
