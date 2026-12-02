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
- **Führender**: lebender Spieler auf Platz 1, mit Krone markiert. Wechselt die Führung, folgen die Geister automatisch.
- **Mini-Rangliste am Rand** für alle: Name, Level, Punkte, Krone beim Führenden, Geist-Symbol bei Toten.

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
