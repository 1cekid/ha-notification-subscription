# Architektur & offene Punkte

## Datenmodell → Umsetzung
| Modell | Umsetzung |
|---|---|
| Person | HA-`person`-Entität (nicht dupliziert); Abonnent, sobald sie ≥1 Gerät besitzt |
| Device / NotificationDevice | `devices`: Name, `notify_service`, Profil, optional Besitzer (`person_id`), `ha_device_id`, `enabled`. Ohne Besitzer = eigenständig (TV, Alexa) |
| NotificationDeviceProfile | `profiles`: generisch. Für jede Option des Katalogs: unterstützt (ja/nein), Zielfeld (`title`, `message:prefix`, `data.<name>`), Standardwert. Dazu Löschbefehl, TTS-Platzhalter und Voreinstellungen für „kritisch“/„persistent“ |
| NotificationCategory | `categories`: Name, Icon, Overrides |
| Subscription | `subscriptions`: genau eine Zeile je Kategorie × Abonnent (erzeugt den Schalter) |
| Override | Profil-Standardwert, Profil-Voreinstellung (bei kritisch/persistent), Kategorie-`overrides`, Aufruf-Option. Rangfolge in dieser Reihenfolge; keine je Gerät |
| Notification / Delivery | Verlauf (`history`, begrenzt) mit Zustellstatus je Gerät |

Admin-Vorbelegen: kein Datenfeld – setzt die Schalter (Bulk im Panel). Kategoriegruppen: normale HA-Gruppen aus Kategorie-Entitäten (derzeit in `clear`).

Der Options-Katalog (`params.py`) enthält alle dokumentierten Notification-Optionen der Android-Companion-App (ohne Action Buttons). Hilfetexte nennen keine Gerätekompatibilität mehr; die steht im jeweiligen Profil. Seeds: „Android“ (alle Optionen, Standard `priority: high`, kritisch = Alarm-Kanal + `ttl: 0` + `priority: high`) und „LG TV“ (Titel als Präfix, Bild als `data.icon`). Profile aus v0.1 werden beim Laden migriert.

## Ablauf `send`
Kategorie auflösen → Empfänger (Person ⇒ alle aktiven Geräte, eigenständiges Gerät ⇒ es selbst; Test im Panel optional an genau ein Gerät) → je Gerät Optionen mergen → nicht unterstützte weglassen und in Verlauf/Log vermerken → Payload nach Zielfeldern des Profils → `notify.<service>`. Nachrichten mit Tag werden als „aktiv“ gemerkt (Löschen, Auto-Löschen, Wiederholen).

Persistent: Android meldet Wegwischen als Event `mobile_app_notification_cleared`; die Integration sendet erneut (ohne Zeitlimit), bis `clear` läuft. Auto-Löschen = Timer + Clear.

## Annahmen, die auf echtem Gerät zu prüfen sind
- Das Cleared-Event enthält `tag` (sicher) und `device_id` (**unsicher**). Ohne `device_id` und bei mehreren Empfängern wird nicht erneut gesendet (geloggt).
- Eigene Clear-Befehle lösen ggf. ebenfalls ein Cleared-Event aus; das ist abgesichert (Eintrag wird vorher entfernt).
- Companion-Vorschläge: Person wird über deren `device_trackers` zugeordnet.

## Offen (aus den Anforderungen)
- Action Buttons / Action Sets (bewusst nicht enthalten).
- Nachträgliche Zustellung offener persistenter Nachrichten an neue Abonnenten.
- Weitere Profile (Alexa, iOS …): neuer `ProfileType` in `profiles.py`.
- Entity-Aufräumen: Geräte-Registry-Einträge gelöschter Kategorien/Abonnenten bleiben vorerst bestehen.
- Panel: kein Live-Update (lädt nach jeder Aktion neu), nur Basis-Validierung.
- Fork vs. Neubau / Vergleich mit Ticker und ähnlichen Integrationen: Ticker-Code wurde nicht gelesen; Neubau gewählt.
