# Multiplayer – Schnittstellen-Vertrag

Grundlage: `docs/multiplayer-konzept.md`. Dieser Vertrag legt fest, wie Spielkern, Netzwerk und Oberfläche
zusammenspielen, damit sie getrennt gebaut werden können. Sprache der Spieltexte: Deutsch. Kommentare: Englisch.

## Dateien und Zuständigkeit

| Datei | Inhalt | Zuständig |
|---|---|---|
| `index.html` | Spielkern + `window.FJ` (Hooks unten). Lädt am Ende `mp/config.js`, `mp/net.js`, `mp/ui.js` per `<script src>` | Agent A (Kern); das Einbinden der Script-Tags macht die Integration |
| `mp/net.js` | `window.FJNet`: Transport, Lobby, Räume, Presence, Host-Wahl. Kein Spielwissen | Agent B |
| `mp/ui.js` | Mehrspieler-Oberfläche und Spielablauf, nutzt nur `FJ` und `FJNet`. Bringt eigenes CSS mit (per JS in `<head>` einfügen) | Agent C |
| `mp/config.js` | `window.FJ_CONFIG = { supabaseUrl: "", supabaseAnonKey: "" }` (leer = nicht eingerichtet) | Integration |

Alle Dateien ohne externe Abhängigkeiten, kein Build-Schritt, kein CDN (Datenschutz!).
Alles muss im Browser per `file://` nicht abstürzen (APK) und über http(s) laufen.

## 1. Spielkern: `window.FJ` (in `index.html`)

```js
FJ.version                         // 1
FJ.startMultiplayer({
  seed,                            // string, gleich für alle Spieler der Runde
  mode,                            // "grow" | "fixed"
  lives,                           // 1 | 3
  onProgress(p),                   // bei jeder Änderung: { level, score, lives, alive, finished }
                                   //   level: 1..25 (aktuelles Level), finished: alle 25 geschafft
  onDead(),                        // alle Leben verbraucht -> Spieler wird Geist
  onFinished(),                    // Level 25 geschafft
})
FJ.stopMultiplayer()               // zurück ins Menü, Spielzustand verwerfen
FJ.isMultiplayer()                 // true während einer MP-Runde (auch als Geist)
```

Verhalten im Mehrspielermodus:
- Kein Eintrag in die lokale Bestenliste, kein „Weiter“-Spielstand, Moduswahl aus dem Menü wird nicht verändert.
- Pause-Overlay und Auto-Pause bei verstecktem Tab sind aus (das Spiel läuft weiter).
- Nach dem letzten Tod kein Game-Over-Dialog; stattdessen `onDead()`. Der Teich bleibt sichtbar, bis `FJ.showSpectator` kommt.
- **Seed**: zwei Zufallsströme pro Level, beide aus `seed + ":" + level` abgeleitet (z. B. mulberry32 über einen String-Hash):
  - `rngPond`: Blätter (Anfangszustand, Zerfall, Wiederkehr), Bonusse auf Blättern, Stern-Wechsel.
    Verbrauch nur in fester Reihenfolge pro Tick, damit alle Spieler im selben Level dieselben Blätter sehen.
  - `rngAnimals`: Bienen, Käfer, Überraschungen (hängen vom Frosch ab und dürfen abweichen).
  - Im Einzelspiel bleibt alles wie bisher (Seed zufällig bzw. `Math.random`), Verhalten und Schwierigkeit unverändert.
  - Rein optische Zufälle (Wasser, Drehung der Blätter, Animationsphasen) dürfen `Math.random` bleiben.

Zuschauen und Geister:
```js
FJ.snapshot()                      // kompakter Zustand des eigenen Teichs, JSON-fähig, < 2 KB bei 19x18:
                                   // { cols, rows, level, star:[x,y], frog:[x,y,dir], hop:0..1,
                                   //   cells: string,             // pro Feld 1 Zeichen Größe (siehe unten)
                                   //   bonus: string,             // pro Feld 1 Zeichen: "-" kein, "s","b","n","a"
                                   //   bees:[[x,y,face]], bugs:[[x,y]], buzzUntil: ms|0 }
                                   // Größe: "." unsichtbar, "0".."9","A".."J" für Index 0..19, "r" versinkt (Ringe)
FJ.showSpectator(snapshot, ghosts) // zeichnet statt des eigenen Teichs den Snapshot (Leinwand passt sich cols/rows an)
                                   // ghosts: [{ id, name, x, y, me }]; x,y in Feldkoordinaten (Kommazahlen erlaubt)
FJ.hideSpectator()
FJ.setGhosts(ghosts)               // beim Führenden: Geister über dem eigenen Teich zeichnen (gleiche Form)
FJ.applyGhostAction(action)        // beim Führenden, gibt true zurück, wenn etwas passiert ist:
                                   //   { type: "eat", x, y }   -> entfernt blauen Bonus (+300) auf diesem Feld
                                   //   { type: "buzz", ms }    -> Frosch kann ms Millisekunden nicht springen,
                                   //                              mit sichtbarem/hörbarem Hinweis
FJ.setLeader(isLeader)             // goldenen Ring um den eigenen Frosch zeigen (früher Krone; die Krone ist jetzt ein Hut)
```
Geister werden als halbdurchsichtige Bienen in Grau/Lila gezeichnet, der eigene Geist hervorgehoben, Name klein darüber.

Froschfarben: `FJ.frogColors()` liefert die 10 Farben (`{ name, body, dark, belly }`), `startMultiplayer({ color })` setzt
die eigene, `FJ.setFrogColor(i)` ändert sie; Snapshots enthalten `color` (Frosch des Führenden), Peers `color`.
Netz: `net.setColor(i)` schickt die Farbe mit der Presence (wie den Namen); `room.players()` enthält `color` (-1 = noch keine).

Erfolge Stufe 2 (Frosch-Rang, Titel, Mehrspieler-Erfolge):
- `window.FJProfile.badge()` → `{ icon, rank, title }` (Rang-Symbol, Rang-Name, gewählter Titel oder `""`).
  `mp/ui.js` schickt daraus `{ i: icon, t: title }` mit `net.setBadge(b)` in der Presence (wie Name/Farbe, beim Namen-Bestätigen,
  Betreten des Raums und Rundenstart). `room.players()` enthält `badge` (`{ i ≤ 4 Zeichen, t ≤ 20 Zeichen }` oder `null`, bereinigt in
  `net.js` und `ui.js`, ohne `<`, `>` und Steuerzeichen; Anzeige nur per `textContent`). Rang-Symbol vor dem Namen, Titel klein dahinter:
  Warteraum, Mini-Rangliste (Titel nur am PC), Rangliste am Rundenende.
- Garderobe (Dezember 2026): `badge()` liefert zusätzlich `hat` (Hut-ID aus `HATS` oder `""`) und `pat` (Muster-ID aus `PATS` oder `""`),
  `ui.js` schickt sie als `h` und `p` (`/^[a-z]{2,12}$/`, sonst `""`) mit. Peers (`setPeers`) bekommen `hat`/`pat` aus `badge.h`/`badge.p`,
  Snapshots enthalten `hat` und `pat` (Frosch des Führenden); `index.html` zeichnet nur bekannte IDs (`HATS_BY`, `PATS_BY`). Der Führende ist auf dem Teich mit goldenem Ring markiert, in Listen mit 🏆.
- `FJ.achRound({ players, place, host, ghostHits, ate })` → neu freigeschaltete Erfolge `[{ icon, t, tier }]`. Jedes Gerät ruft es
  genau einmal pro Runde in `showEnd` auf (auch Geister); `ghostHits`/`ate` = eigene Erschreck-Treffer/gefressene Punkte der Runde
  (dieselben Zähler wie bei der Elo-Meldung).
Jede Farbe nur einmal pro Raum; wählen zwei gleichzeitig dieselbe, behält sie, wer zuerst im Raum war.

Gemeinsame Teiche (`startMultiplayer({ shared: true, pondRole(level) -> "owner"|"follower", onPondOp(op) })`):
```js
FJ.role()                          // "owner" | "follower" | null (nicht gemeinsam)
FJ.setPondRole(role)               // Laufzeit-Wechsel; "owner" rechnet ab dem jetzigen Teich weiter
FJ.frog()                          // { level, x, y, dir, on }  eigener Frosch für die anderen
FJ.setPeers([{ id, name, x, y, dir, crown }])   // andere Frösche auf meinem Teich (zeichnen + Bienen-Ziel)
FJ.applyPondSnap(snapshot)         // Folgender: Teich des Besitzers übernehmen (gleiches Level)
FJ.applyPondOp(op)                 // Besitzer: { level, t: "bonus"|"sink"|"bug"|"addBee"|"addBug"|"killBee"|"spawn", x, y }
```
- Modus „Zusammen“ (`ponds: "sync"`): `startMultiplayer({ shared: true, sync: true, … })`. Nach dem Stern hält der Kern
  das neue Level im Banner fest (`FJ.waiting()` → Levelnummer, sonst 0; Fortschritt mit `wait: true`, `frog().on = false`).
  `FJ.releaseLevel(n)` startet es, sobald alle Aktiven mindestens Level n erreicht haben (jedes Gerät prüft selbst).
- Fortschritt enthält zusätzlich `own` (ich rechne mein Level) und `outAt` (Zeitpunkt des Ausscheidens, für die 5 aktiven Geister).
- Snapshot-Tiere zusätzlich mit Index und Tempo: `bees: [[x, y, face, index, speed]]`, `bugs: [[x, y, index, speed]]`.
- `snapshot.noFrog`: Zuschauer zeichnen den Frosch des Snapshots nicht (bei gemeinsamen Teichen kommen alle Frösche als Peers).

## 2. Netzwerk: `window.FJNet` (in `mp/net.js`)

```js
const net = FJNet.create({ transport: "auto" | "supabase" | "local", supabaseUrl, supabaseAnonKey })
// "auto": supabase, wenn URL+Key gesetzt; sonst null zurückgeben (UI zeigt „noch nicht eingerichtet“)
// "local": BroadcastChannel (mehrere Tabs desselben Browsers), für Tests und Entwicklung
net.id                             // zufällige Spieler-ID dieser Sitzung (kein Konto)
net.setName(name)

net.watchLobby(cb)                 // cb(rooms) bei Änderung; gibt unsubscribe() zurück
                                   // room: { code, name, hostName, count, max: 10, status: "waiting"|"running", public }
                                   // private Räume erscheinen nicht in der Liste
await net.createRoom({ name, public })        // -> Room; Ersteller ist Host
await net.joinRoom(code)                      // -> Room; wirft Error mit .code "notfound" | "full" | "running"

room.code, room.name
room.players()                     // [{ id, name, isHost, joinedAt }], Host = ältester joinedAt
room.isHost()
room.on(event, cb)                 // cb(payload, fromId)
                                   // eingebaute Events: "players" (Liste geändert), "host" (ich bin jetzt Host)
room.send(event, payload)          // an alle anderen im Raum (nicht an mich selbst)
room.setStatus("waiting"|"running")  // nur Host; aktualisiert die Lobby-Liste
room.leave()
```
- Lobby über einen gemeinsamen Kanal (z. B. `frogjump-lobby`), in dem jeder Host seinen Raum per Presence meldet.
- Raum über Kanal `frogjump-room-<code>`; Spieler per Presence, Spielnachrichten per Broadcast.
- Codes: 4 Zeichen aus `ABCDEFGHJKLMNPQRSTUVWXYZ23456789`.
- Max. 10 Spieler; Beitritt nur bei Status "waiting".
- Supabase-Transport ohne Bibliothek: Realtime-Websocket (Phoenix-Protokoll, `vsn=1.0.0`), Heartbeat, Presence (track/state/diff),
  Broadcast; automatisches Wiederverbinden. Keine Datenbanktabellen nötig.
- Nachrichten-Rate begrenzen (max. ~15 Nachrichten/s je Client).

## 3. Spielnachrichten (definiert und genutzt von `mp/ui.js`)

| Event | Von | Payload |
|---|---|---|
| `settings` | Host | `{ lives, mode, buzz: "off"|"soft"|"normal", ponds: "own"|"shared"|"sync" }` (bei jeder Änderung und für Neue) |
| `start` | Host | `{ seed, settings, round }` |
| `progress` | jeder | `{ level, score, lives, alive, finished }` (bei Änderung, höchstens 2×/s) |
| `snap` | Führender bzw. Besitzer | `FJ.snapshot()` (ca. 8×/s): eigene Teiche: Führender, wenn es Geister gibt; gemeinsame Teiche: Besitzer eines Levels, wenn dort andere Frösche sind oder der Führende dort ist und es Geister gibt |
| `frog` | jeder (gemeinsame Teiche) | `FJ.frog()` bei Änderung, sonst 1×/s |
| `pop` | Folgender | Teich-Änderung `{ level, t, x, y }` an den Besitzer des Levels |
| `ghost` | Geist | `{ x, y }` (höchstens 10×/s) |
| `act` | Geist | `{ type: "eat", x, y }` oder `{ type: "buzz", x, y }` (Erschrecken („buzz“) nur bis 1,5 Felder vom Frosch des Führenden; er prüft mit +0,75) |
| `buzzed` | Führender | `{ until, left }` (Ende der gemeinsamen Abklingzeit; `left` = verbleibende ms, bevorzugt wegen abweichender Geräte-Uhren) |
| `end` | Host | `{ ranking: [{ id, name, level, score }] }` |
| `lobby` | Host | `{ round }` „Neue Runde“: alle zurück in den Warteraum |
| `ach` | jeder | `{ round, list: [{ icon, t, tier }] }` (max. 5) einmal am Rundenende, nur wenn `FJ.achRound` etwas Neues meldet; alle zeigen „🎉 Neu freigeschaltet“ am Rundenende („Name: Symbol Erfolg · Stufe“, eigene als „Du“). Sofort gesendet (`PRIO` in `net.js`) |

Der Host sendet `start` 1,5 s nach dem Start ein zweites Mal (doppelte Runden werden ignoriert).
Nach `start` zeigt jeder Client 3 s Countdown, erst dann `FJ.startMultiplayer`. Einladungslink: `?raum=CODE`.
Zusätzlich in `net.js`: Event `connection` `{connected}`, Fehlercode `network`, `room.status`, `room.public`, `net.close()`.
Snapshot-Felder `cells`/`bonus` sind zeilenweise (Index = y*cols + x).

Regeln in `mp/ui.js`:
- Führender = lebender Spieler mit höchstem Level, dann höchsten Punkten (Gleichstand: kleinere ID).
- Erschrecken (intern „buzz“, früher „Summen“): gemeinsame Abklingzeit, geprüft vom Führenden. off = aus; soft = 600 ms, Abklingzeit 8 s; normal = 1000 ms, 5 s;
  Abklingzeit −5 % je weiterem aktiven Geist. Höchstens 5 aktive Geister (früheste `outAt`), weitere schauen nur zu.
- Fressen prüft, wer den Teich des Führenden rechnet (eigene Teiche: der Führende; gemeinsame: Besitzer seines Levels).
- Rundenende: Host erkennt, wenn alle tot oder fertig sind, und sendet `end`. Rangliste: Level absteigend, dann Punkte.
- Verbindung verloren / Raum verlassen während der Runde = tot.
