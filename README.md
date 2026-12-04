# Notification Subscription (Home Assistant)

Kategorie-basierte Benachrichtigungen mit Abos pro Person oder eigenständigem Gerät. **Entwurf v0.1** – Neubau, Ticker diente nur als Ideengeber.

## Installation
`custom_components/notification_subscription` nach `config/custom_components/` kopieren (oder per HACS als Custom Repository), HA neu starten, Integration hinzufügen. Danach erscheint in der Seitenleiste **Notifications** (nur Admins).

## Prinzip
1. Im Panel **Geräte** anlegen (Companion-App-Geräte werden vorgeschlagen), einem **Profil** und optional einer **Person** zuordnen. Ein Profil legt pro Option fest, ob das Gerät sie unterstützt, in welchem Feld sie gesendet wird und welchen Standardwert sie hat (mitgeliefert: Android, LG TV).
2. **Kategorien** anlegen, optional mit Überschreibungen (z. B. `critical`).
3. **Abos**: pro Person/Gerät und Kategorie ein Schalter (`switch.*`). Admin kann im Panel vorbelegen (alle an/aus je Kategorie oder Abonnent).
4. Automationen senden an **eine** Kategorie:

```yaml
action: notification_subscription.send
data:
  category: event.category_door_notification   # Notification-Entität der Kategorie, oder ID/Name (templatefähig)
  title: Haustür
  message: "Tür offen seit {{ states('sensor.door_open_minutes') }} min"
  critical: "{{ is_state('alarm_control_panel.home', 'armed_away') }}"
  persistent: true
  tag: door
```
`notification_subscription.clear` löscht eine oder mehrere Kategorien (auch als HA-Gruppe) auf allen Geräten; zusätzlich gibt es pro Kategorie eine **Clear**-Taste.

## Entities
| Entity | Zweck |
|---|---|
| `switch` je Abonnent × Kategorie | Abo-Toggle |
| `event` je Kategorie („Notification“) | Kategorie-Auswahl in Actions; feuert `sent`/`cleared` (Automations-Trigger) |
| `button` je Kategorie („Clear“) | Nachrichten der Kategorie überall löschen |
| `sensor` Last notification / Active notifications | Status |

Optionen, Rangfolge (Profil < Kategorie < Aufruf) und Verhalten bei nicht unterstützten Features: siehe [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Entwicklung
```
python3 scripts/generate_services.py      # services.yaml + Übersetzungen aus params.py
python3 -m pytest tests/unit              # reine Logik
pip install pytest-homeassistant-custom-component home-assistant-frontend
python3 -m pytest tests/integration       # gegen echtes Home Assistant
```
