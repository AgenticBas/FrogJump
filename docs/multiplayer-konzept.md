# Multiplayer-Konzept (abgestimmt am 2. Dezember 2026, noch nicht umgesetzt)

## Spielidee in einem Satz
Bis zu 10 Spieler starten gleichzeitig, jeder auf seinem eigenen Teich; wer stirbt, wird zum Bienen-Geist
und ärgert den Führenden; die Runde endet, wenn alle tot sind.

## Ablauf
1. Menü → **„Mehrspieler“** → Spitzname eingeben (Hinweis: kein voller echter Name).
2. **Raumliste**: offene Räume mit Name, Spielerzahl (x/10) und Status („wartet“/„läuft“).
   Knöpfe **„Raum erstellen“** und **„Mit Code beitreten“**.
3. **Warteraum**: Spielerliste. Wer den Raum erstellt, ist **Host** und stellt ein:
   - Leben: **1 oder 3**
   - Modus: **Wachsend oder Klassisch** (Feldgröße wie im Einzelspiel)
   - Summen der Geister: **Aus / Sanft / Normal**
   - Raum **öffentlich** (in der Liste) oder **privat** (nur per Code)
   Der Host drückt **„Start“**.
4. **Runde**: Alle starten gleichzeitig in Level 1. **Jeder spielt seine eigenen Level** auf seinem eigenen
   Teich: Wer den Stern erreicht, ist sofort im nächsten Level, unabhängig von den anderen.
5. **Tod** (alle Leben verbraucht) → **Bienen-Geist** über dem Teich des Führenden.
6. **Rundenende**, wenn alle tot sind (oder alle Level geschafft haben) → **Rangliste** → Host: **„Neue Runde“**.

## Regeln
- **Fairness**: Alle bekommen im selben Level dieselbe Startaufstellung und dasselbe Zufallsmuster der Blätter
  (Seed pro Runde und Level). Bienen reagieren auf den eigenen Frosch und laufen daher je Spieler anders.
- **Rangliste**: erst nach erreichtem **Level**, dann nach **Punkten**.
- **Führender**: lebender Spieler auf Platz 1, mit goldenem Ring (Teich) bzw. 🏆 (Listen) markiert (bis Dezember 2026 Krone; die ist jetzt ein Hut der Garderobe). Wechselt die Führung, folgen die Geister automatisch.
- **Mini-Rangliste am Rand** für alle: Name, Level, Punkte, 🏆 beim Führenden, Geist-Symbol bei Toten.

## Bienen-Geist
- Fliegt frei über den Teich des Führenden (Wischen/Pfeiltasten), durchscheinend. **Der Führende sieht die Geister.**
- **Blaue Bonuspunkte (+300) wegessen**: immer erlaubt.
- **Summen**: Der Frosch unter dem Geist kann kurz nicht springen.
  **Eine gemeinsame Abklingzeit für alle Geister** (egal wie viele). Host-Einstellung:
  - Aus: kein Summen
  - Sanft: ca. 0,6 s nicht springen, Abklingzeit ca. 8 s
  - Normal: ca. 1 s nicht springen, Abklingzeit ca. 5 s
  (Werte beim Testen abstimmen.)
- Geister können **nie** direkt töten. Geister bekommen **keine Punkte**, es ist nur Spaß.

## Annahmen (vom Konzept offen gelassen, so vorgeschlagen)
- Beitreten nur im Warteraum; laufende Räume zeigen „läuft“. Wer während der Runde die Verbindung verliert,
  zählt als tot (Geist), kann aber wieder als Geist einsteigen.
- Verlässt der Host den Raum, wird der am längsten anwesende Spieler Host.
- Privat-Code: 4 Zeichen. Maximal 10 Spieler pro Raum.

## Technik
- **Supabase Realtime** (Projekt im EU-Rechenzentrum Frankfurt), kein eigener Server:
  - *Presence* für Raumliste und Spieler im Raum.
  - *Broadcast* je Raum für: Start (Seed + Einstellungen), Fortschritt jedes Spielers (Level, Punkte, lebt) ca. 1×/s,
    Teich-Zustand des Führenden ca. 5–10×/s für die Geister (Blätter, Bonusse, Frosch, Bienen, kompakt),
    Aktionen der Geister (Bonus fressen an Feld x/y, Summen).
  - Die App des Führenden prüft Geister-Aktionen (Abklingzeit, Feld gültig) und wendet sie an.
- Jeder Spieler simuliert seinen Teich selbst. Dafür in `pond` einen **seedbaren Zufallsgenerator** statt `Math.random`.
- Läuft auf GitHub Pages und in der APK (dort `INTERNET`-Berechtigung ergänzen), **nicht** im Claude-Artefakt.
- Supabase-URL und anon key liefert Sebastian; Zugriffsregeln so, dass nur Realtime-Kanäle genutzt werden.

## Gemeinsame Teiche (Host-Einstellung „Teiche“, Dezember 2026)
- „Jeder eigener“ (Standard): wie oben, jeder auf seinem eigenen Teich mit gleichem Seed.
- „Gemeinsam“: Alle im selben Level hüpfen auf **einem** Teich und sehen sich (halbdurchsichtige Frösche mit Namen,
  mehrere auf einem Blatt werden aufgefächert). Wer ein Level nicht schafft, bleibt dort; wer weiterkommt, trifft
  die, die schon im nächsten Level sind.
- Ein Gerät pro Level rechnet („Besitzer“ = wer zuerst dort ist, bei Gleichstand kleinere ID). Es schickt ca. 8×/s den
  Teich; die anderen („Folgende“) spielen darauf, prüfen Tod/Stern selbst und melden Änderungen (Bonus genommen,
  Käfer gefressen, Falle, Überraschungen, Wiedereinstieg am Startblatt) an den Besitzer.
- Bienen jagen den nächsten Frosch, Käfer fliehen vor dem nächsten, der Stern weicht dem nächsten aus.
- Verlässt der Besitzer das Level (Stern, Tod, Verbindung weg), übernimmt der Folgende mit der kleinsten ID mit
  seiner Kopie des Teichs (Blattgrößen leicht gerundet, kaum sichtbar).
- Ein verlorenes Leben bringt einen zurück aufs Startblatt **desselben** Teichs (frisches Startblatt), solange noch andere dort sind.
- Damit man sich nicht verliert: Die anderen Frösche sind standardmäßig durchsichtig (40 %). Jeder stellt für sich ein,
  wie stark („Normal“ 70 %, „Durchsichtig“ 40 %, „Kaum sichtbar“ 18 %): im Warteraum oder in der Runde mit 👁 (wechselt reihum).
  Der eigene Frosch hat einen weißen Ring und ein „Du“-Schild in seiner Farbe, sobald andere Frösche auf dem Teich sind.
- „Zusammen“ (Wunsch von Sebastian, 7. Dezember 2026): wie „Gemeinsam“, aber alle bleiben im selben Level. Wer den Stern
  erreicht, steht am Start des nächsten Levels und **wartet** (Teich eingefroren, kein Sprung). Solange schaut er den anderen
  im alten Level zu; unten steht „⏳ Level x geschafft! Warte auf: …“, in der Mini-Rangliste eine Sanduhr. Erst wenn alle,
  die noch im Spiel sind, das Level geschafft haben, startet das nächste für alle gleichzeitig (kurzes Banner „Alle da“).
  Ausgeschiedene (Geister) und Spieler ohne Verbindung werden nicht abgewartet. Wartende führen nicht, solange noch jemand
  spielt (Krone und Geister bleiben bei denen, die noch hüpfen). Test: `tools/test/mp/sync.py`.

## Geister (Anpassung Dezember 2026, Wunsch von Sebastian)
- Im Spiel heißt „Summen“ jetzt **„Erschrecken“** (selbsterklärender); der Hinweistext erklärt kurz: ganz nah dran → x s kein Sprung;
  Fressen schnappt blaue Punkte weg. Am Handy liegen die Knöpfe in den unteren Ecken des Steuerkreuzes (Erschrecken links, Fressen rechts).
- Geister ärgern weiterhin nur den Führenden (bei gemeinsamen Teichen: in dessen Level) – sonst könnte man Einzelne gezielt mobben;
  durch das Level des Führenden müssen früher oder später alle.
- Höchstens **5 Geister gleichzeitig** (die zuerst Ausgeschiedenen); weitere schauen nur zu.
- Geister fliegen langsamer (4,5 statt 7 Felder/s).
- Abklingzeit beim Summen **sinkt** leicht mit der Zahl der Geister: −5 % je weiterem Geist (Normal 5 s → 4 s bei 5, Sanft 8 s → 6,4 s).
  Simulation (`tools/test/ghost_buzz.py --smart`): Eine steigende Abklingzeit (zuerst +30 %) hätte das Summen mit mehr Geistern
  *seltener* gemacht (Normal 9,8 → 6,3/min). Mit −5 % steigt es moderat von ~10 auf ~14/min (16 % → 24 % der Zeit kein Sprung).
  Mehr Geister reagieren schneller, deshalb steigt die Rate auch bei gleicher Abklingzeit etwas.
- **Summen nur in der Nähe**: Der Geist muss höchstens 1,5 Felder vom Frosch des Führenden entfernt sein (Knopf zeigt sonst
  „Näher ran“; der Führende prüft mit 0,75 Feldern Spielraum wegen Verzögerung). Simulation mit fliegenden, ungenau steuernden
  Geistern (`--range=1.5`, auch mit 3 statt 4,5 Feldern/s): Die Häufigkeit ändert sich kaum (Normal ~10 → ~15/min bei 1 → 5 Geistern),
  weil ein Geist den Frosch während der Abklingzeit einholt – aber es braucht Geschick, und der Führende sieht die Geister kommen.

## Datenschutz (im selben Schritt umsetzen)
- Neu: Spitzname, Raumname/-code, Spielstände der Runde und Verbindungsdaten (IP) bei Supabase, nur für die Dauer
  der Runde, nichts dauerhaft gespeichert.
- `datenschutz.html` ergänzen (Daten, Zweck, Rechtsgrundlage, Empfänger Supabase EU, keine Speicherung über die Runde hinaus).
- Den AVV (Data Processing Addendum) akzeptiert Sebastian mit den Supabase-Nutzungsbedingungen; Projekt-Region EU (Frankfurt) wählen.

## Etappen
1. Raumliste, Warteraum, Host-Einstellungen, gemeinsamer Start, Mini-Rangliste, Rundenende mit Rangliste.
2. Bienen-Geist: Zuschauen beim Führenden, Bonus fressen, Summen mit gemeinsamer Abklingzeit, Host-Option.
3. Feinschliff: Host-Wechsel, Wiederverbinden, Balancing, Test mit mehreren Geräten.

## Voraussetzungen von Sebastian
- Supabase-Konto, Projekt in der Region EU (Frankfurt), URL + anon key.
- AVV bei Supabase abschließen.
- Zum Testen: mehrere Geräte bzw. Freunde.
