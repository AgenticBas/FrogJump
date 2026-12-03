# Feedback

Menü → „💬 Feedback geben“ (nur sichtbar, wenn Supabase in `mp/config.js` eingetragen ist).
Art (🐞 Fehler, 💡 Idee, 💚 Lob, ✉️ Sonstiges) + Text (3–1000 Zeichen). Mitgeschickt werden automatisch
Spielversion, Plattform (`web`, `webapp`, `apk`), grobe Geräteangabe („Android · Chrome · 390×844“) und die zufällige Geräte-Kennung.
Kein Name, keine E-Mail. Wer eine Antwort will, schreibt an die Impressum-Adresse.

- Datenbank: Tabelle `fj_feedback`, Schema `supabase/migrations/20261203150000_feedback.sql`.
  Spieler können nur schreiben (`fj_submit_feedback`), nichts lesen.
- Bremse: pro Gerät 1 Eintrag je 30 s und 10 pro Tag, insgesamt 200 pro Stunde.
- **Lesen (Sebastian):** Supabase-Dashboard → Table Editor → `fj_feedback`. Erledigtes mit `done = true` abhaken,
  eigene Notizen in `note`. Laut Datenschutzerklärung spätestens nach 12 Monaten löschen:
  `delete from fj_feedback where created_at < now() - interval '12 months';`
- Test: `tools/test/feedback.py`.
