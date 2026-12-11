# 🐸 Frog Jump

> In meiner Grundschule standen drei Computer, und auf ihnen lief ein kleines Spiel namens **Frog Jump**:
> Ein Frosch hüpfte von Seerose zu Seerose, die Blätter versanken nach und nach, und irgendwann kamen Bienen dazu.
> Kaufen konnte man es nirgends, und nach der Grundschulzeit war es verschwunden.
> Über die Jahre habe ich immer wieder danach gesucht, aber nie wiedergefunden.
>
> Auf der Spurensuche stellte sich heraus, dass es ein Nachbau des DOS-Klassikers *Perestroika* (auch *Toppler*, 1990) war.
> Das Original habe ich zwar gefunden, „mein“ Frog Jump aber nicht. Also habe ich es aus der Erinnerung nachgebaut.

Hüpf von Seerose zu Seerose bis zum Stern, bevor die Blätter versinken, und weich den Bienen aus.

**▶ Jetzt spielen:** https://agenticbas.github.io/FrogJump/

![Frog Jump](thumb.jpg)

## Installieren

Frog Jump ist eine Web-App: einfach den Link öffnen und spielen, oder mit einem Klick als App installieren
(eigenes Symbol, eigenes Fenster ohne Browserleisten, läuft auch offline).

**Installations-Link zum Weitergeben:** https://agenticbas.github.io/FrogJump/?installieren
öffnet direkt die Installations-Hilfe für das jeweilige Gerät.

| Gerät | So geht's |
|---|---|
| **PC / Laptop** (Chrome, Edge) | Link öffnen → auf der Startseite **„Als App installieren“** → **Installieren**. Oder das Installieren-Symbol rechts in der Adressleiste. |
| **Android** (Chrome, Samsung Internet) | Link öffnen → **„Als App installieren“** → **Installieren**. |
| **iPhone / iPad** | Link in **Safari** öffnen → **Teilen** (ab iOS 26 erst „…“) → **„Zum Home-Bildschirm“**. |
| **Mac** (Safari) | **Ablage** → **„Zum Dock hinzufügen“**. |

## Spielmodi

- **Wachsend:** 25 Level, das Feld wird von Level zu Level größer. Ab Level 8 genau mit den Werten des Windows-Remakes von 2005.
- **Klassisch:** immer 11 × 7 Felder. Ab Level 3 jagen dich Bienen, es werden mehr und sie werden mit jedem Level schneller.

Steuerung: Pfeiltasten oder WASD, am Handy wischen oder das Steuerkreuz benutzen.

## Projektaufbau

| Pfad | Inhalt |
|---|---|
| `index.html` | Das komplette Spiel (eine Datei, kein Framework) |
| `manifest.webmanifest`, `sw.js`, `icons/` | Web-App: Home-Bildschirm-Symbol und Offline-Modus |
| `FrogJump.apk` | Ältere Android-App (wird nicht mehr angeboten, die Web-App ersetzt sie) |
| `tools/build_apk.py` | Baut die APK ohne Android-SDK (danach mit `jarsigner` signieren) |
| `android/` | Klassisches Android-Studio-Projekt (WebView), alternativ zum Skript |
| `tools/test/` | Rauchtest und Schwierigkeits-Bot (Python + Playwright) |
| `CLAUDE.md` | Projektkontext für die Weiterentwicklung mit Claude |

## Entstehung und Dank

Entwickelt zusammen mit **Claude** (KI von Anthropic). Code, Grafik und Töne sind neu geschrieben;
aus anderen Projekten wurden keine Bilder, Töne oder Programmteile übernommen.

- **Perestroika** (1990) von Nikita Skripkin, Aleksander Okrug und Dmitry Chikin (Locis, Moskau): das Original-Spielprinzip.
- **Toppler** (2005) von René Puschinger: Windows-Remake, dessen Spielregeln und Schwierigkeitswerte als Vorlage dienten
  (Level-Tabelle ab Level 8 im Modus „Wachsend“). Vielen Dank!

## Rechtliches

[Impressum](https://agenticbas.github.io/FrogJump/impressum.html) · [Datenschutz](https://agenticbas.github.io/FrogJump/datenschutz.html)

Der Code steht unter der [MIT-Lizenz](LICENSE).
