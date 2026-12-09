# Online-Rangliste

Stand: Dezember 2026. Datenbank: Supabase-Projekt `FrogJump` (Ref `gypcyqancymdgqzbqjdg`, Region EU).
Schema: `supabase/migrations/20261203120000_leaderboard.sql`. Client: `mp/leaderboard.js` + Bestenliste in `index.html`.

## Was Spieler sehen

- Nach einem Spiel (Punkte > 0) erscheint das Häkchen **„In die Online-Rangliste eintragen“** (seit 8.12.2026 jedes Mal vorausgewählt, Wunsch von Sebastian; Herausnehmen gilt nur für diesen Lauf).
  Hat das Gerät schon einen Eintrag (`frogjump.onlineEntry`), fragt das Game Over die eigenen Bestwerte Heute/Woche/Gesamt ab (`checkOnlineBest`, `#onlineBest`):
  Ist der Lauf nicht besser als der heutige Bestwert, verschwindet das Häkchen und ein Hinweis erklärt, warum nichts eingetragen wird; sonst steht da „Neuer Tages-/Wochen-Bestwert“ bzw. „Neuer persönlicher Rekord“.
  Rechtlich ist das keine Einwilligung, sondern die Bitte des Spielers, eingetragen zu werden (Art. 6 Abs. 1 lit. b DSGVO); daneben steht nur ein Hinweis.
- Bestenliste mit Reitern **Gerät · Heute · Woche · Gesamt**, je Modus (Wachsend/Klassisch) getrennt.
  - Pro Gerät zählt nur das beste Ergebnis im Zeitraum. Reihenfolge: **Level, dann Punkte**, dann wer zuerst da war
    (seit 4.12.2026, Migration `20261204120000_rank_by_level.sql`; gilt auch für die Liste auf dem Gerät und die Seitenleiste).
  - Oben: **🏆 Sieger gestern** und **🏆 Sieger letzte Woche** (Zeitzone Europe/Berlin, Woche ab Montag).
  - Der eigene Platz ist gelb; steht man nicht in den Top 20, wird er unten angehängt.
  - **⚑** neben fremden Namen (nur wer selbst online eingetragen ist): zweimal tippen meldet den Namen.
- Ohne Supabase-Konfiguration oder offline: nur die lokale Liste bzw. „Keine Verbindung“.

## Schutz gegen Quatsch- und verbotene Namen

Mehrere Ebenen, alle auf dem Server (der Client prüft nur Zeichen vorab, damit die Rückmeldung schnell kommt):

1. **Zeichen:** 2–16 Zeichen (im Spiel max. 12), nur Buchstaben inkl. Umlaute, Ziffern, Leerzeichen, `-` und `_`.
   Kein Punkt, kein `@`, kein `/` → keine Links und E-Mail-Adressen. Höchstens 4 Ziffern am Stück (keine Telefonnummern).
2. **Sperrliste** `fj_banned_words` (nur im Dashboard, bewusst nicht im öffentlichen Repo). Vor dem Vergleich wird der Name
   normalisiert: klein, Akzente/Umlaute weg, `ae/oe/ue` → `a/o/u`, Leetspeak (`0→o 1→i 3→e 4→a 5→s 7→t 8→b @→a $→s`),
   alles außer a–z entfernt, doppelte Buchstaben zusammengezogen. So fallen auch `F1ckk3r`, `N 4 Z I` oder `Sch3iße` auf.
   - `contains`: Wort darf nirgends im Namen vorkommen (nur für Wörter, die normalisiert ≥ 3 Buchstaben haben).
   - `exact`: nur der ganze Name ist gesperrt (für kurze oder mehrdeutige Wörter wie `ss`, `dick`, `anal`).
3. **Namensschutz:** Ein Name gehört 30 Tage lang dem Gerät, das ihn zuletzt benutzt hat (gegen „Ich trag mich als Sebastian ein“).
4. **Melden:** Nur Geräte mit eigenem sichtbaren Online-Eintrag dürfen melden (eigene Einträge nicht), jedes Gerät einen Eintrag einmal;
   ab **3 Meldungen** wird er automatisch ausgeblendet (`hidden = true`). Restrisiko: Wer drei Geräte-Kennungen jeweils mit einem echten
   Eintrag anlegt, kann weiterhin ausblenden – dann im Dashboard `hidden = false` setzen.
5. **Bremse:** pro Gerät höchstens 1 Eintrag je 20 s und 40 pro Tag, insgesamt 600 pro Stunde; Meldungen max. 20 pro Gerät und Tag.
6. **Plausibilität:** Level 1–25, höchstens 60 000 Punkte je Level, mindestens ~5 s Spielzeit je Level, „gewonnen“ nur mit Level 25.

Grenzen: Ein reines Browserspiel kann Schummeln nicht völlig verhindern (wer will, kann Anfragen fälschen).
Die Plausibilitätsprüfung fängt grobe Ausreißer; den Rest erledigen Melden und Löschen. Harmlose Fantasienamen („asdf“) lässt der Filter durch.

## Moderation (Sebastian, im Supabase-Dashboard)

Table Editor → Schema `public`:

- **Eintrag ausblenden:** in `fj_scores` beim Eintrag `hidden` auf `true` setzen (reversibel).
- **Eintrag löschen:** Zeile in `fj_scores` löschen (Meldungen in `fj_reports` verschwinden mit).
- **Gemeldete prüfen:** in `fj_scores` nach `reports` absteigend sortieren. Ist ein ausgeblendeter Eintrag doch okay: `hidden = false`.
- **Wort sperren:** Zeile in `fj_banned_words` anlegen (`word` normal schreiben, `match` = `contains` oder `exact`). Gilt sofort für neue Einträge;
  bestehende Einträge mit dem Wort danach ausblenden oder löschen.
- **Löschanfrage per Mail:** in `fj_scores` nach `name` filtern und die Zeilen löschen (gleiche `device` = gleiches Gerät).

Nützliche SQL-Abfragen (SQL Editor):

```sql
-- zuletzt eingetragen
select id, name, score, level, mode, reports, hidden, created_at from fj_scores order by created_at desc limit 50;
-- alles eines Geräts ausblenden
update fj_scores set hidden = true where device = '<uuid>';
-- bestehende Einträge gegen die aktuelle Sperrliste prüfen
select s.id, s.name from fj_scores s join fj_banned_words b
  on (b.match = 'contains' and char_length(fj_normalize(b.word)) >= 3 and position(fj_normalize(b.word) in s.name_norm) > 0)
  or (b.match = 'exact' and fj_normalize(b.word) = s.name_norm);
```

Wird der Publishable Key missbraucht: im Dashboard unter Settings → API Keys einen neuen erzeugen und in `mp/config.js` eintragen.

## Sicherheit

- RLS ist auf allen drei Tabellen an, ohne Policies; `anon`/`authenticated` haben keine Tabellenrechte.
- Von außen aufrufbar sind nur `fj_submit_score`, `fj_leaderboard`, `fj_champions`, `fj_report_score` (SECURITY DEFINER, `search_path = ''`).
  Die Warnungen des Supabase-Advisors dazu sind gewollt. Die Geräte-Kennung anderer Spieler wird nie ausgeliefert.

## Ideen für später

- Sperrliste mit einer großen öffentlichen Liste ergänzen (z. B. „List of Dirty, Naughty, Obscene and Otherwise Bad Words“, de + en) – in die Tabelle importieren, nicht ins Repo.
- Automatisches Aufräumen per `pg_cron` (z. B. Einträge > 12 Monate außerhalb der Top 100 löschen) – dann Datenschutzerklärung anpassen.
- Monats-Rangliste, „Sieger des Monats“, Abzeichen für Tagessieger.
- Freigabe vor Anzeige (Namen erst nach Prüfung sichtbar), falls Melden nicht reicht.
- Mehrspieler-Runden als eigene Rangliste.

## Zielzeile im Spiel (8. Dezember 2026)

Während eines Einzelspiels zeigt das Spiel, wie viel bis zum nächsten Ziel fehlt: eigener Rekord (Gerät, je Modus),
Tagessieg (Platz 1 heute online) und Gesamtsieg (`fj_champions` → `all_time`). Geladen einmal pro Spiel ohne Geräte-Kennung
(Objekt `goals` in `index.html`). Handy: schmale Zeile `#goalLine` unter der Kopfzeile mit dem schwächsten noch offenen Ziel
(„Tagessieg: noch 2.300 Punkte“ bzw. „Level 9 erreichen“), sie blinkt kurz, wenn ein Ziel geschafft ist.
PC mit Seitenleiste: Kasten „Ziele in diesem Lauf“ (`#sideTargets`) mit allen drei und dem nächsten Platz heute; er ersetzt im Lauf die Kachel „🎯 Noch … bis Platz …“ (`#sideGoal`). Im Mehrspieler aus. Test: `tools/test/board.py`.
