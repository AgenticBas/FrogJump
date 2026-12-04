# UI/UX-Review große Desktop-Ansicht (Dezember 2026)

Geprüft mit Screenshots bei 1920×1080 und 1366×768 (Menü, Spiel, Game Over, Bestenliste, Warteraum, Mehrspieler als Führender und als Geist).
Gilt nur für Geräte ohne Touch ab 1000×600 px (`body:not(.touch)` + Media Query); Handy/Tablet bleiben unverändert.

## Befunde und Umsetzung
| Befund | Umsetzung |
|---|---|
| Inhalte über die ganze Breite verstreut (Werte ganz links, Ton-Knopf ganz rechts, viel Leere) | Spiel in einer zentrierten Fläche von max. 1320 px |
| Level/Punkte/Leben winzig | größere Werte (26 px), größere Knöpfe |
| Keine Steuerungshilfe am PC | Tastenleiste in der Kopfzeile während des Spiels: Pfeile/WASD, P Pause, M Ton (neu: M schaltet den Ton) |
| Fenster (Menü, Game Over …) wirken klein | ab 860 px Höhe 15 % größer |
| Warteraum sehr lang, Start-Knopf unten abgeschnitten | zwei Spalten: Spieler + Farbe links, Einstellungen + Start rechts |
| Mehrspieler: Rangliste und Verlassen-Knopf winzig am Rand | breitere Spalte (240 px), größere Einträge, Knopf „🚪 Verlassen“ |
| Geister-Hinweis klein unten links, getrennt von den Knöpfen | Hinweis in kurzen Zeilen direkt über „Erschrecken“/„Fressen“ |

## Zweite Runde (umgesetzt)
- Kopfzeile als Geist: „👻 Geist“ statt leerer Leben-Anzeige.
- Warteraum/Lobby: Werte des letzten Einzelspiels in der Kopfzeile ausgeblendet.
- Einzelspiel ab 1200 px Breite: Seitenleiste rechts mit eigenem Rekord (noch x bis zum Rekord), „Heute online“ (Top 5, einmal pro
  Spiel geladen) bzw. „Auf diesem Gerät“ und nächstem Ziel („Noch 2.000 Punkte bis Platz 2“); der Teich bleibt mittig.
- Maus: Klick auf den Teich springt ein Feld Richtung Klick (Mauszeiger als Hand); Hinweis in Kopfzeile und „So geht's“.

## Ideen für später
- Seitenleiste auch im Mehrspieler (z. B. Level-Fortschritt aller als Balken).
- Tastenkürzel-Übersicht mit „?“.
- Hover-Hervorhebung des Zielblatts unter der Maus.
