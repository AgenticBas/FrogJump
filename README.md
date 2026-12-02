# 🐸 Frog Jump

Hüpf von Seerose zu Seerose bis zum Stern, bevor die Blätter versinken, und weich den Bienen aus.
Ein Remake eines Frosch-Hüpfspiels, wie es um 2006 auf Windows-PCs lief, inspiriert vom
DOS-Klassiker *Perestroika* (auch *Toppler*, 1990).

**▶ Jetzt spielen:** https://agenticbas.github.io/FrogJump/

![Frog Jump](thumb.jpg)

## Installieren

| Gerät | So geht's |
|---|---|
| **Browser** (PC, Mac, Handy) | Link öffnen und loslegen. |
| **Android** | [FrogJump.apk](FrogJump.apk) herunterladen, antippen und die Installation erlauben. |
| **iPhone / iPad** | Link in **Safari** öffnen → **Teilen** → **„Zum Home-Bildschirm“**. |

Installiert läuft das Spiel im Vollbild und auch offline.

## Spielmodi

- **Wachsend:** 25 Level, das Feld wird von Level zu Level größer. Ab Level 8 genau mit den Werten des Windows-Remakes von 2005.
- **Klassisch:** immer 11 × 7 Felder. Ab Level 3 jagen dich Bienen, es werden mehr und sie werden mit jedem Level schneller.

Steuerung: Pfeiltasten oder WASD, am Handy wischen oder das Steuerkreuz benutzen.

## Projektaufbau

| Pfad | Inhalt |
|---|---|
| `index.html` | Das komplette Spiel (eine Datei, kein Framework) |
| `manifest.webmanifest`, `sw.js`, `icons/` | Web-App: Home-Bildschirm-Symbol und Offline-Modus |
| `FrogJump.apk` | Fertige Android-App |
| `tools/build_apk.py` | Baut die APK ohne Android-SDK (danach mit `jarsigner` signieren) |
| `android/` | Klassisches Android-Studio-Projekt (WebView), alternativ zum Skript |

## Entstehung

Entwickelt zusammen mit **Claude** (KI von Anthropic): Spielregeln aus dem Code des Windows-Remakes
von 2005 übernommen und neu programmiert, mit eigener Grafik und eigenen Tönen.
