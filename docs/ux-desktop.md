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

## Ideen für später
- Kopfzeile im Mehrspieler: als Geist statt leerer „Leben“-Anzeige „👻 Geist“ zeigen.
- Kopfzeile zeigt im Warteraum noch Werte des letzten Einzelspiels – im Warteraum ausblenden.
- Breite Bildschirme im Einzelspiel: freie Fläche rechts für Bestenliste „Heute“ oder nächstes Ziel nutzen.
- Maus-Steuerung (Klick auf Nachbarblatt) als Alternative zur Tastatur.
