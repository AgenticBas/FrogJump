# Mehrspieler-Wertung: Elo, Saisons, Abzeichen (Dezember 2026)

Schema: `supabase/migrations/20261207120000_mp_rating.sql`. Client: `mp/leaderboard.js` (`mpSubmit`, `mpFinalize`, `mpBoard`,
`mpProfile`, `tier`, `badge`), Ablauf in `mp/ui.js` (`showEnd`, `submitRating`), Reiter „🏅 Elo“ in der Bestenliste (`renderElo` in `index.html`).
Test: `tools/test/mp/rating.py` (3 Spieler, nachgebauter Server).

## Ablauf
1. Häkchen „In die Mehrspieler-Wertung (Elo) eintragen“ im Warteraum (seit 8.12.2026 vorausgewählt: ohne gespeicherte Wahl ist es an, "0" = bewusst aus; mit der ersten gewerteten Runde wird "1" gespeichert, damit `profile.hasOnline()` Bescheid weiß).
2. Der Host schickt mit `start` eine Runden-ID (`rid`).
3. Am Rundenende meldet **jedes** teilnehmende Gerät seine Sicht der Reihenfolge (Sitzungs-IDs; weicht die Liste des Hosts von der
   eigenen ab, die eigene) plus eigene Werte (Level, Punkte, Erschreck-Treffer, gefressene Punkte) → `fj_mp_submit`.
4. `fj_mp_finalize` (alle fragen nach 3,5 s, 7 s, 12 s, 20 s): gewertet wird, sobald **mindestens 2 Meldungen übereinstimmen** und
   alle gemeldet haben oder 5 s vergangen sind. Nur übereinstimmende Melder werden gewertet. Danach ist die Runde abgeschlossen.
5. Endbildschirm: neue Wertung mit +/−, Stufe, neue Abzeichen.

## Rechnung
- Elo paarweise: jeder gegen jeden der Runde, Ergebnis 1/0 (gleicher Platz 0,5), `Δ = K · Σ(Ergebnis − Erwartung) / (m − 1)`.
- K = 48 in den ersten 10 Runden einer Saison, danach 32. Start 1000.
- Saison = Kalendermonat (deutsche Zeit). Neue Saison startet bei `1000 + (alte Wertung − 1000) / 2`.
- In der Saisonliste erst ab 3 Runden („🐣 Neuling“ davor).
- Stufen: 🥉 Bronze < 1000 · 🥈 Silber 1000 · 🥇 Gold 1100 · 💎 Diamant 1200 · 👑 Meister 1300.

## Abzeichen
| ID | Abzeichen | Bedingung | gilt |
|---|---|---|---|
| `first_win` | 🏆 Erster Sieg | erste gewertete gewonnene Runde | einmalig |
| `streak3` | 🔥 3 Siege in Folge | Siegesserie ≥ 3 | je Saison |
| `giant` | 🗡️ Riesentöter | vor jemandem mit ≥ 150 mehr Wertung | je Saison |
| `regular10` | 📅 Stammgast | 10 gewertete Runden | je Saison |
| `bigwin` | 🎉 Sieg gegen 5+ Gegner | gewonnen mit ≥ 6 gewerteten Spielern | je Saison |
| `ghostmaster` | 👻 Geister-Meister | ≥ 3 Erschreck-Treffer in einer Runde | je Saison |
| `glutton` | 🔵 Vielfraß | ≥ 5 gefressene Punkte in einer Runde | je Saison |
| `champion` | 👑 Saison-Champion | Platz 1 der Vorsaison (vergeben beim ersten Abruf der neuen Saison) | je Saison |

## Schutz / Grenzen
- Ein Einzelner (auch der Host) kann die Reihenfolge nicht fälschen; zwei Geräte derselben Person könnten Wertung „schieben“.
  Bremse: max. 50 gewertete Runden pro Gerät und Tag, Runde ≥ 30 s. Erschreck-/Fress-Zahlen sind selbst gemeldet (nur für Abzeichen).
- Moderation wie bei der Rangliste: Namen mit Sperrwörtern werden zu „Frosch“; Einträge in `fj_mp_ratings` lassen sich im Dashboard löschen.

## Ideen
- Saison-Rückblick (eigene Bestwertung, Platz), Abzeichen-Seite mit allen noch fehlenden Abzeichen, Raum-Gesamtwertung über mehrere Runden.
