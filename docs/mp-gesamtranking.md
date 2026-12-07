# Mehrspieler: Möglichkeiten für ein Gesamt-Ranking (Notiz, Dezember 2026)

Heute gibt es nur die Rangliste **einer Runde** (Level, dann Punkte). Ideen für eine Wertung über mehrere Runden:

## 1. Raum-Gesamtwertung (ohne Datenbank) – einfachster Schritt
- Solange der Raum besteht, sammelt jeder Spieler Wertungspunkte pro Runde, z. B. nach Platz und Spielerzahl:
  `Punkte = round(10 × (n − Platz) / (n − 1))` (Sieger 10, Letzter 0; fair bei 2 wie bei 10 Spielern).
- Der Host führt die Tabelle und schickt sie mit `end` mit; Anzeige am Rundenende und im Warteraum („Gesamt nach 4 Runden“).
- Optional „Spielabend“: Host stellt z. B. 5 Runden ein, danach Sieger-Ehrung.
- Keine Speicherung, keine Änderung der Datenschutzerklärung. Aufwand: klein.

## 2. Dauerhafte Mehrspieler-Rangliste in Supabase
- Am Rundenende schickt **jeder Spieler sein eigenes** Ergebnis mit Runden-ID (`fj_submit_round`); die Datenbank wertet eine Runde
  erst, wenn mehrere übereinstimmende Meldungen da sind (ein einzelner Host kann so nichts fälschen).
- Anzeige als neuer Reiter „Mehrspieler“ in der Bestenliste: Siege, Runden, Siegquote; Heute / Woche / Gesamt wie im Einzelspiel.
- Identität: die vorhandene zufällige Geräte-Kennung + Spitzname (gleiche Namensprüfung wie bei der Rangliste).
- Datenschutzerklärung erweitern (wie Punkt 6). Aufwand: mittel.

## 3. Spielstärke-Wertung statt bloßer Siege
- **Elo** paarweise (jeder gegen jeden in der Runde) oder **OpenSkill/TrueSkill** (für Spiele mit vielen Spielern gemacht):
  Wer starke Gegner schlägt, steigt mehr; Neue starten mit Unsicherheit und finden schnell ihren Platz.
- Fairer als „meiste Siege“ (wer oft spielt, sammelt sonst automatisch mehr). Anzeige als Zahl oder Stufen (🥉🥈🥇💎).
- Braucht Variante 2 als Unterbau; Berechnung in einer Datenbankfunktion. Aufwand: mittel bis groß.

## 4. Saisons und Abzeichen
- Monats-Saison mit Neustart, „Spieler des Monats“, Abzeichen (z. B. „5 Runden in Folge gewonnen“, „Geister-Meister“ für die meisten
  Erschreck-Treffer). Lässt sich auf 1–3 aufsetzen.

## 5. Gemeinsames Konto über Geräte
- Optionaler „Spieler-Code“ (z. B. 6 Zeichen), mit dem man die Wertung auf ein anderes Gerät mitnimmt – ohne E-Mail/Konto.

## Empfehlung
Zuerst **1** (schnell, ohne Daten, macht Spieleabende spannender). Wenn es gut ankommt: **2 + 3** mit OpenSkill und einem
Reiter „Mehrspieler“ in der Bestenliste, danach Saisons (4).
