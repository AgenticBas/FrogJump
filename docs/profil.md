# Mein Profil: Name, Erfolge, Gerätewechsel (Dezember 2026)

Menü → „👤 Profil“ (Overlay `#ovProfile` in `index.html`, Objekte `profile`, `ach`, `pf`).
Test: `tools/test/profile.py` (nachgebautes Supabase, zwei Browser-Kontexte). Schema der Übertragung:
`supabase/migrations/20261207150000_profile_transfer.sql`.

## Stufe 1: Profil auf dem Gerät (ohne Konto)
- **Ein Name pro Gerät** für Game Over, Online-Rangliste, Mehrspieler und Elo-Wertung: `frogjump.name` (über `store`).
  `frogjump.mpname` bleibt als Kopie für `mp/ui.js`. Ältere Geräte: beim Laden wird übernommen, was es gibt (`profile.migrate`).
- Prüfung wie bei der Rangliste: 2–12 Zeichen, Buchstaben (auch Umlaute), Ziffern, Leerzeichen, `-`, `_`, keine 5 Ziffern am Stück
  (`profile.check`, im Mehrspieler über `window.FJProfile`). Game Over speichert den Namen nur, wenn er gültig ist.
- **Erfolge** nur im Einzelspiel (`mp.active` aus), nur auf dem Gerät: `frogjump.achievements` = `{ id: Zeitstempel }`,
  Zähler in `frogjump.stats` (`jumps`, `bugs`). Beim Freischalten kurzer Hinweis oben („🏅 Erfolg: …“, `toast()`), nie im Mehrspieler.
- Schwierigkeit/Balancing unverändert: nur kleine Aufrufe `ach.*` in `game` (newGame, startLevel, addScore, surprise, die, tick, checkClear, gameOver).
- Mit Supabase zeigt das Profil zusätzlich die Elo-Karte (`FJBoard.mpBoard().mine`, `FJBoard.tier`) und die Mehrspieler-Abzeichen (`FJBoard.mpProfile`, `FJBoard.badge`).

| ID | Erfolg | Bedingung |
|---|---|---|
| `lvl5` | 🐸 Level 5 | Level 5 geschafft (Stern erreicht), egal welcher Modus |
| `lvl10` | 🌿 Level 10 | Level 10 geschafft |
| `lvl15` | 🌸 Level 15 | Level 15 geschafft |
| `win` | 🏆 Alle 25 Level | Level 25 geschafft |
| `classic10` | 🐝 Klassiker | Level 10 im Modus Klassisch |
| `clean1` | 💚 Ohne Kratzer | ein Level ohne Lebensverlust |
| `clean3` | ✨ Dreimal sauber | 3 Level hintereinander ohne Lebensverlust (Serie endet bei jedem verlorenen Leben und bei neuem Spiel) |
| `allblue` | 🔵 Alles abgeräumt | beim Erreichen des Sterns kein blauer Punkt mehr im Teich und mind. 3 selbst eingesammelt (seit dem letzten Start des Teichs) |
| `bugs10` | 🐞 Käferjäger | insgesamt 10 Käfer gefangen |
| `jumps1000` | 🦘 Sprungprofi | insgesamt 1000 Sprünge |
| `score50k` | 💰 50.000 Punkte | 50.000 Punkte in einem Spiel |
| `surprise` | 🎁 Überraschung! (geheim) | ❔ mit Punkte-Bonus erwischt |

## Stufe 2: Profil auf ein anderes Gerät mitnehmen (nur mit Supabase)
1. Altes Gerät: „📤 Auf anderes Gerät übertragen“ → `FJBoard.profileCreate(payload)` → `fj_profile_code_create`.
   Payload: `{ v, name, achievements, stats, scores: { grow, fixed }, onlineEntry }` (max. 16 KB).
   Anzeige: Code `XXXX-XXXX` (Alphabet ohne 0/O/1/I) mit Countdown 10 Minuten.
2. Neues Gerät: „📥 Profil von anderem Gerät übernehmen“ → Code eingeben → erster Tipp zeigt die Warnung
   „Dein bisheriges Profil auf diesem Gerät wird ersetzt …“, erst der zweite Tipp schickt `fj_profile_code_redeem`.
3. Erfolg: `frogjump.device` = Geräte-Kennung des alten Geräts (`FJBoard.setDevice`), damit Namensreservierung der Rangliste,
   Elo und Abzeichen mitkommen; Name übernommen; Erfolge vereinigt (früheres Datum gewinnt); Zähler = Maximum; Bestenlisten zusammengelegt (Top 10).
   Beide Geräte haben danach dieselbe Kennung.

Server (`SECURITY DEFINER`, `search_path = ''`, Tabellen ohne Rechte für `anon`/`authenticated`):
- `fj_profile_codes` (Code, Gerät, Payload, Zeit, `used`): ein offener Code pro Gerät, Payload wird beim Einlösen auf `null` gesetzt,
  abgelaufene Codes werden beim nächsten Erstellen gelöscht.
- `fj_profile_attempts`: Protokoll für die Bremsen (1 Tag): max. 5 Codes pro Gerät und Stunde, 500 insgesamt;
  max. 10 Einlöse-Versuche pro Gerät und Stunde, 300 Fehlversuche insgesamt (gegen Durchprobieren; 32⁸ ≈ 10¹² Codes).
- Fehlercodes: `invalid`, `too_big`, `rate`, `not_found`, `same_device` (Texte in `PF_ERRORS`).

Datenschutz: Punkt 4 (lokal) und Punkt 6b (Übertragung) in `datenschutz.html`.

## Erweitern
- Neuer Erfolg: Eintrag in `ACH` (id, icon, t, hint, optional `secret`) und an passender Stelle `ach.unlock("id")` (nur über eine `ach.*`-Methode, die `ach.on()` prüft).
  Test in `tools/test/profile.py` ergänzen (Anzahl der Kacheln anpassen).
- Neue Profil-Daten für die Übertragung: in `profilePayload()` aufnehmen, in `applyProfile()` zusammenführen, Datenschutz Punkt 6b ergänzen.
- Ideen: Erfolge im Mehrspieler, Fortschrittsbalken für Zähler-Erfolge, „Profil auf diesem Gerät zurücksetzen“.
