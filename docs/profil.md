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

## Erfolge mit Stufen (Teichbuch, Dezember 2026)

36 Einzelspiel-Erfolge in 18 Kacheln und 5 Kapiteln (dazu 14 Mehrspieler-Erfolge, siehe unten) (`ACH_CATS`). Ähnliche Erfolge bilden eine Gruppe (`group`) mit Stufen
🥉 Bronze → 🥈 Silber → 🥇 Gold → 💎 Diamant (`tier`, Farben in `TIERS_ACH`). Eine Kachel zeigt die höchste erreichte Stufe,
Punkte für alle Stufen und einen Fortschrittsbalken zur nächsten (`stat` + `need`, Wert über `ach.val(stat)`).
Zähler in `frogjump.stats`: `jumps`, `bugs`, `blues` (komplett abgeräumte Level), `days`, `dayStreak`, `lastDay`, `bestScore`,
`bestGrow`, `bestFixed` (bestes geschafftes Level je Modus), `l1deaths`; `v: 2` = Migration erledigt.
Alte IDs bleiben gültig (gespeicherte Daten). Beim ersten Laden der neuen Version werden Bestwerte aus Erfolgen und Bestenlisten
abgeleitet und schon erreichte Stufen still (ohne Feier) freigeschaltet (`migrateStats`).

| Gruppe | Kapitel | Stufen (IDs) | Bedingung |
|---|---|---|---|
| 🐸 Teichwanderer | Abenteuer | `lvl5` `lvl10` `lvl15` `win` | Level 5 / 10 / 15 / 25 geschafft, egal welcher Modus |
| 🐝 Klassiker | Abenteuer | `classic5` `classic10` `classic20` | Level 5 / 10 / 20 im Modus Klassisch |
| 🌈 Allrounder | Abenteuer | `allround` | Level 15 in beiden Modi |
| 💚 Ohne Kratzer | Können | `clean1` `clean3` `clean5` `clean10` | 1 / 3 / 5 / 10 Level hintereinander ohne Lebensverlust (Serie endet bei verlorenem Leben und neuem Spiel) |
| 🔵 Alles abgeräumt | Können | `allblue` `allblue3` `allblue10` | 1 / 3 / 10 Level komplett abgeräumt (kein blauer Punkt mehr, mind. 3 selbst eingesammelt) |
| ⚡ Blitzfrosch | Können | `fast` | ein Level ab Level 5 in unter 20 s |
| 💰 Punktejäger | Können | `score50k` `score100k` `score150k` | 50.000 / 100.000 / 150.000 Punkte in einem Spiel |
| 🐞 Käferjäger | Sammler | `bugs10` `bugs50` `bugs250` | insgesamt 10 / 50 / 250 Käfer |
| 🦘 Sprungprofi | Sammler | `jumps1000` `jumps10k` `jumps50k` | insgesamt 1.000 / 10.000 / 50.000 Sprünge |
| 📅 Stammfrosch | Treue | `days3` `days10` `days30` | an 3 / 10 / 30 verschiedenen Tagen vorbeigeschaut (seit Dezember 2026: App geöffnet, vorher Einzelspiel gestartet) |
| 🔥 Treuer Frosch | Treue | `week` | 7 Tage hintereinander vorbeigeschaut |
| 🎁 Überraschung! | Geheim | `surprise` | ❔ mit Punkte-Bonus erwischt |
| 🦉 Nachteule | Geheim | `night` | Level zwischen 0 und 4 Uhr geschafft |
| ⏱️ Auf den letzten Drücker | Geheim | `lastsec` | Sprung auf den Stern von einem Blatt ab `SAFE` (fast versunken) |
| 🐝 Bienenflüsterer | Geheim | `beeclose` | direkt neben eine Biene gesprungen und 1 s überlebt |
| 🧘 Geduldsfrosch | Geheim | `patient` | 15 s ohne Sprung (`stillTicks` 900) |
| 😅 Pechvogel | Geheim | `unlucky` | dreimal hintereinander in Level 1 ein Leben verloren |
| 🏫 Wie damals | Geheim | `nostalgia` | Klassisch Level 1–7 in einem Spiel ohne Lebensverlust |

**Detailansicht**: Antippen (oder Enter) einer Kachel öffnet `#achDetail` (`showAchDetail(gruppe)`): alle Stufen mit Bedingung, Teichpunkten, Datum oder Fortschritt; geheime, noch nicht erreichte Erfolge zeigen nur eine Andeutung (`tease`). Am Handy als Blatt von unten, am PC mittig.

**Feiermoment**: `celebrate(a)` zeigt oben eine Karte mit Symbol, Stufe und Stufenfarbe, kurzer Ton `Sound.ach(tier)`, Funken am Frosch
(`view.burst`). Nie im Mehrspieler. **Game Over** (`renderOverAch`): „✨ Neu freigeschaltet“ (alle Erfolge dieses Spiels, `ach.fresh`) und
„Fast geschafft“ (nächstes Ziel). **Menü**: `#menuGoal` „🎯 Nächstes Ziel“ (öffnet das Profil). **PC-Seitenleiste**: Box „Nächste Erfolge“
(`#sideAch`, `side.updateAch`) mit 3 Zielen und Balken, live. Nächste Ziele = offene Stufen mit Zähler, sortiert nach Fortschritt (`ach.next`),
ohne Serien und geheime.

## Name ändern und anzeigen (Dezember 2026)
- **Sichtbar:** Chip „👤 Name · ändern“ im Menü (`#bWho`, öffnet das Profil mit dem Namensfeld), am Desktop zusätzlich „Spieler: Name“
  rechts in der Kopfzeile (`#bWhoH`) und die Box „Du spielst als“ oben in der Seitenleiste (`#sideWho`: Name, Erfolge x/12, Elo aus `frogjump.eloCache`).
  Alles über `updateWho()`.
- **Umbenennen** (`profile.rename(name, opts)`): Profilname + `mpname`; die Einträge der Bestenlisten auf dem Gerät, die den alten Namen tragen, heißen danach
  auch neu (beim Game Over mit `{ local: false }`: auf einem geteilten Gerät gehören ältere Einträge evtl. jemand anderem).
- **Online** nur, wenn das Gerät dort etwas hat (`onlineEntry`, `mpRated` oder eine offene Änderung): `FJBoard.rename` → `fj_rename_player(p_device, p_name)`
  (Migration `20261207160000_rename_player.sql`). Gleiche Namensprüfung wie beim Eintragen (`fj_check_name`, auch „Name gehört einem anderen Gerät“);
  dann bekommen alle `fj_scores`-Zeilen und `fj_mp_ratings`-Zeilen des Geräts den neuen Namen, der alte Name ist danach wieder frei.
  Bremse: 10 Änderungen pro Gerät und Tag, 300 pro Stunde insgesamt (`fj_renames`, 2 Tage).
- Namensfehler vom Server (`name_taken`, `name_banned`) verhindern die Änderung. Ohne Verbindung wird lokal gespeichert und `frogjump.nameSync` gesetzt;
  beim nächsten Öffnen des Profils oder vor dem nächsten Online-Eintrag wird es nachgeholt.
- Test: `tools/test/rename.py`.

## Frosch-Rang, Titel, Mehrspieler-Erfolge (Stufe 2, Dezember 2026)

- **Teichpunkte** je Erfolg (`ACH_PTS`): Bronze 10, Silber 20, Gold 40, Diamant 80, ohne Stufe 25; Summe `ach.points()`.
- **Frosch-Rang** (`RANKS`, Schwellen als Anteil aller Punkte `ACH_TOTAL`): 🥚 Laich 0 % · 🐟 Kaulquappe 5 % · 🐸 Laubfrosch 20 % · 🐲 Ochsenfrosch 45 % · 👑 Froschkönig 75 %.
  `ach.rank()` → `{ i, icon, name, pts, next }`. Aufstieg: eigene Feier-Karte „Rang aufgestiegen!“ und Eintrag `rank:i` in `ach.fresh` (Game Over);
  `frogjump.rankSeen` merkt den zuletzt gefeierten Rang (beim ersten Laden still gesetzt).
- **Titel**: im Profil (Abschnitt „Frosch-Rang“, `#pfTitle`) aus allen erreichten Gruppen wählbar, gespeichert als Gruppe in `frogjump.title`;
  Text = Name der Gruppe (`ach.title()`). Anzeige: Menü-Chip (`#whoTitle`, Rang-Symbol statt 👤), Kopfzeile am PC (Rang über dem Namen), Seitenleiste.
- **Mehrspieler**: `window.FJProfile.badge()` → `{ icon, rank, title }`; `mp/ui.js` schickt es als Presence-Feld `badge: { i, t }` (siehe `docs/mp-contract.md`)
  und zeigt Symbol + Titel in Warteraum, Mini-Rangliste und Rundenende.
- **Mehrspieler-Erfolge** (Kapitel 👻, nur lokal): `FJ.achRound({ players, place, host, ghostHits, ate })` einmal pro Runde und Gerät aus `showEnd`;
  zählt `mpRounds`, `mpWins` (Platz 1 bei ≥ 2 Spielern), `ghostHits`, `ate` und gibt die neuen Erfolge zurück. Diese gehen als Nachricht `ach` an den Raum
  und erscheinen bei allen am Rundenende unter „🎉 Neu freigeschaltet“. Während der Runde keine Hinweise.

| Gruppe | Stufen (IDs) | Bedingung |
|---|---|---|
| 🎈 Teichparty | `mp1` `mp10` `mp50` | 1 / 10 / 50 Mehrspieler-Runden zu Ende gespielt |
| 🏆 Rundensieger | `mpwin1` `mpwin5` `mpwin25` | 1 / 5 / 25 Runden gewonnen |
| 👻 Geisterstunde | `ghost1` `ghost10` `ghost50` | insgesamt 1 / 10 / 50 Erschreck-Treffer |
| 🍽️ Vielfraß | `eat5` `eat25` `eat100` | insgesamt 5 / 25 / 100 als Geist gefressene Punkte |
| 🎉 Große Runde | `mpbig` | Runde mit ≥ 5 Spielern |
| 📨 Gastgeber | `mphost` | als Host eine Runde mit ≥ 3 Spielern |

Damit 50 Erfolge in 24 Kacheln und 6 Kapiteln.

## Tägliches Vorbeischauen und Garderobe (Paket 1, Dezember 2026)

Konzept: Claude-Doc „FrogJump: Belohnungen und täglicher Login“. Test: `tools/test/daily.py`.

**Tageskarte** (`daily`, Overlay `#ovDaily`):
- Der Tag zählt beim Öffnen der App (`daily.check()` vor dem ersten Menü, nach `visibilitychange` und in `ach.newGame`), nicht mehr erst beim Spielstart.
  Zähler wie bisher `days`, `dayStreak`, `lastDay`, neu `bestStreak` (beste Serie, für die Hüte; auch in `STAT_KEYS`) und `xmasY`/`xmasN` (Dezember-Tage im Jahr).
- Erfolge, die dabei frei werden (Stammfrosch, Treuer Frosch, Rang), werden still gespeichert (`ach.quiet`) und auf der Karte gezeigt statt als Feier-Karte.
- Die Karte erscheint beim ersten Öffnen eines Kalendertags (Geräte-Uhr) über `showOverlay("ovMenu")`, wenn `daily.pending` gesetzt ist:
  Begrüßung nach Tageszeit, „🔥 Tag N in Folge“, 7 Seerosen der aktuellen Woche, „Heute neu“ (Erfolge, Rang, neue Hüte), nächstes Ziel
  (Weihnachtsmütze im Dezember, nächster Serien-Hut), Knöpfe „Los geht's“ und „Hut anprobieren“ (öffnet die Garderobe). Enter schließt.
- Keine Karte: beim allerersten Start (neue Spieler sehen sofort das Menü), während einer Mehrspieler-Runde, und in den ersten 3 s nach einem
  Einladungslink (`?raum=`, `daily.hold`); dann wartet sie auf den nächsten Besuch im Menü.
- Ein verpasster Tag setzt die Serie auf 1 („Neue Serie“). Joker gibt es noch nicht (Paket 2).

**Garderobe** (`HATS`, `PATS`, `wardrobe`, Abschnitt `#pfWardrobe` im Profil, Reiter Hüte/Muster):
- 16 Hüte, gezeichnet auf dem Canvas (`drawHat`, Brillen `drawEyewear` innerhalb von `drawFrog`), keine Bilddateien. Ob ein Hut gehört, wird
  berechnet (`has()`): Schirmmütze immer; Seerosenblatt/Zylinder/Stierhörner/Goldene Krone ab Rang 1–4; Bienen-Fühler `classic20`,
  Blütenkranz `clean5`, Käferhelm `bugs250`, Partyhut `mp10`, Gespenster-Kapuze `ghost50`, Schlafmütze `night`, Pixelbrille `nostalgia`;
  Sonnenhut/Taucherbrille/Propellermütze ab `bestStreak` 3/7/30; Weihnachtsmütze nach 3 Dezember-Tagen (gespeichert in `got`, tragbar nur im Dezember).
- Gespeichert in `frogjump.wardrobe` = `{ hat, got, seen }`. `seen` = bereits gemeldete Hüte; neue Hüte nach einem Erfolg zeigen eine Feier-Karte
  „Neuer Hut!“ (`wardrobe.announce()` in `ach.unlock`). Erster Start dieser Version an einem schon gezählten Tag: Hinweis „Neu: die Garderobe!“.
- Der Hut sitzt auf dem Kopf und dreht mit der Blickrichtung mit (`drawFrog(…, hat)`), auch bei „Autsch!“. Im Mehrspieler: `FJProfile.badge().hat`
  → Presence `badge.h`, Peers und Snapshots tragen `hat` (siehe `docs/mp-contract.md`). Der Führende hat statt der Krone einen goldenen Ring (`drawLeaderRing`), in Listen 🏆.
- Profil-Übertragung: `wardrobe: { hat, got }` im Payload, `wardrobe.merge()` (Event-Hüte vereinigt, Hut nur übernommen, wenn lokal keiner gewählt ist).
- Hüte mit Verläufen, Glanzlicht und Schatten (Helfer `hatLin`, `hatRad`, `hatShine`, `hatShadow`, `hatFluff`); Fühler, Propeller, Geist, Mützenzipfel bewegen sich leicht.
- **Muster** (Reiter „🎨 Muster“, `PATS`, `drawPattern` in `drawFrog`, auf den Rücken geclippt, Froschfarbe bleibt erhalten, damit man sich im Mehrspieler
  an der Farbe erkennt): Punkte (Standard), Tupfen `jumps1000`, Streifen `lvl10`, Herzchen `days10`, Zebra `classic10`, Sterne `allblue3`,
  Tarnfleck `score100k`, Leopard `fast`, Sternenstaub `mpwin5`, Regenbogen `allround`, Goldglanz `win`. Gewählt in `wardrobe.data.pat`, im Mehrspieler `badge.p`.
- Kacheln zeigen kleine Frösche mit dem jeweiligen Hut/Muster (`drawFrogInto`, tauscht kurz `ctx`/`cell`); gesperrte blass mit 🔒, geheime Hüte bleiben verborgen.
  `seen` enthält Hut-IDs und `p:`-Muster-IDs; mehr als 2 neue Sachen auf einmal → eine Sammel-Karte.
- Neuer Hut/neues Muster: Eintrag in `HATS`/`PATS` (`id` nur a–z, 2–12 Zeichen, sonst filtert der Mehrspieler sie weg) und ein `case` in `drawHat`/`drawPattern`; Test `daily.py` zeichnet alle.

## Stufe 2: Profil auf ein anderes Gerät mitnehmen (nur mit Supabase)
1. Altes Gerät: „📤 Auf anderes Gerät übertragen“ → `FJBoard.profileCreate(payload)` → `fj_profile_code_create`.
   Payload: `{ v, name, achievements, stats, scores: { grow, fixed }, onlineEntry }` (max. 16 KB).
   Anzeige: Code `XXXX-XXXX` (Alphabet ohne 0/O/1/I) mit Countdown 10 Minuten.
2. Neues Gerät: „📥 Profil von anderem Gerät übernehmen“ → Code eingeben → erster Tipp zeigt die Warnung
   „Dein bisheriges Profil auf diesem Gerät wird ersetzt …“, erst der zweite Tipp schickt `fj_profile_code_redeem`.
3. Erfolg: `frogjump.device` = Geräte-Kennung des alten Geräts (`FJBoard.setDevice`), damit Namensreservierung der Rangliste,
   Elo und Abzeichen mitkommen; Name übernommen; Erfolge vereinigt (früheres Datum gewinnt); Zähler = Maximum (`STAT_KEYS`); Bestenlisten zusammengelegt (Top 10).
   Beide Geräte haben danach dieselbe Kennung.

Server (`SECURITY DEFINER`, `search_path = ''`, Tabellen ohne Rechte für `anon`/`authenticated`):
- `fj_profile_codes` (Code, Gerät, Payload, Zeit, `used`): ein offener Code pro Gerät, Payload wird beim Einlösen auf `null` gesetzt,
  abgelaufene Codes werden beim nächsten Erstellen gelöscht.
- `fj_profile_attempts`: Protokoll für die Bremsen (1 Tag): max. 5 Codes pro Gerät und Stunde, 500 insgesamt;
  max. 10 Einlöse-Versuche pro Gerät und Stunde, 300 Fehlversuche insgesamt (gegen Durchprobieren; 32⁸ ≈ 10¹² Codes).
- Fehlercodes: `invalid`, `too_big`, `rate`, `not_found`, `same_device` (Texte in `PF_ERRORS`).

Datenschutz: Punkt 4 (lokal) und Punkt 6b (Übertragung) in `datenschutz.html`.

## Erweitern
- Neuer Erfolg: Eintrag in `ACH` (id, cat, icon, t, hint, optional `group`/`tier`, `stat`/`need`, `secret`) und an passender Stelle `ach.unlock("id")` (nur über eine `ach.*`-Methode, die `ach.on()` prüft).
  Test in `tools/test/profile.py` ergänzen (Anzahl der Kacheln anpassen).
- Neue Profil-Daten für die Übertragung: in `profilePayload()` aufnehmen, in `applyProfile()` zusammenführen, Datenschutz Punkt 6b ergänzen.
- Ideen (Stufe 3 im Konzept): Tagesaufgaben mit Streak, Rang in der Online-Rangliste, Saison-Rückblick, „Profil auf diesem Gerät zurücksetzen“.
