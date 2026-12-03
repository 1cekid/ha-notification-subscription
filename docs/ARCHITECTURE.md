# Architektur & offene Punkte

## Datenmodell → Umsetzung
| Modell | Umsetzung |
|---|---|
| Person | HA-`person`-Entität (nicht dupliziert); Abonnent, sobald sie ≥1 Gerät besitzt |
| Device / NotificationDevice | `devices`: Name, `notify_service`, Profil, optional Besitzer (`person_id`), `ha_device_id`, `enabled`. Ohne Besitzer = eigenständig (TV, Alexa) |
| NotificationDeviceProfile | `profiles`: Typ (`profiles.py`) + Defaults. Typ bestimmt unterstützte Parameter |
| NotificationCategory | `categories`: Name, Icon, Overrides |
| Subscription | `subscriptions`: genau eine Zeile je Kategorie × Abonnent (erzeugt den Schalter) |
| Override | Profil-`defaults`, Kategorie-`overrides`, Aufruf-Parameter. Rangfolge Profil < Kategorie < Aufruf; keine je Gerät |
| Notification / Delivery | Verlauf (`history`, begrenzt) mit Zustellstatus je Gerät |

Admin-Vorbelegen/Festlegen/Ausblenden: kein Datenfeld – „vorbelegen“ setzt Schalter (Bulk im Panel), „ausblenden“ setzt `hidden_by` an der Schalter-Entität. Kategoriegruppen: normale HA-Gruppen aus Kategorie-Entitäten (derzeit in `clear`).

## Ablauf `send`
Kategorie auflösen → Empfänger (Person ⇒ alle aktiven Geräte, eigenständiges Gerät ⇒ es selbst) → je Gerät Parameter mergen → nicht unterstützte Parameter weglassen und in Verlauf/Log vermerken → Profil-spezifischer Payload → `notify.<service>`. Nachrichten mit Tag werden als „aktiv“ gemerkt (Löschen, Auto-Löschen, Wiederholen).

Persistent: Android meldet Wegwischen als Event `mobile_app_notification_cleared`; die Integration sendet erneut (ohne Zeitlimit), bis `clear` läuft. Auto-Löschen = Timer + Clear.

## Annahmen, die auf echtem Gerät zu prüfen sind
- Das Cleared-Event enthält `tag` (sicher) und `device_id` (**unsicher**). Ohne `device_id` und bei mehreren Empfängern wird nicht erneut gesendet (geloggt).
- Eigene Clear-Befehle lösen ggf. ebenfalls ein Cleared-Event aus; das ist abgesichert (Eintrag wird vorher entfernt).
- LG-webOS-Notify unterstützt nur Nachricht + `icon`; Titel wird der Nachricht vorangestellt.
- Companion-Vorschläge: Person wird über deren `device_trackers` zugeordnet.

## Offen (aus den Anforderungen)
- Action Buttons / Action Sets (bewusst nicht enthalten).
- Nachträgliche Zustellung offener persistenter Nachrichten an neue Abonnenten.
- Weitere Profile (Alexa, iOS …): neuer `ProfileType` in `profiles.py`.
- Entity-Aufräumen: Geräte-Registry-Einträge gelöschter Kategorien/Abonnenten bleiben vorerst bestehen.
- Panel: kein Live-Update (lädt nach jeder Aktion neu), nur Basis-Validierung.
- Fork vs. Neubau / Vergleich mit Ticker und ähnlichen Integrationen: Ticker-Code wurde nicht gelesen; Neubau gewählt.
