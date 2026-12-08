# Notification Subscription (Home Assistant)

Category-based notifications with subscriptions per person or standalone device.

## Installation
Copy `custom_components/notification_subscription` to `config/custom_components/` (or add this repository to HACS as a custom repository), restart Home Assistant and add the integration. The sidebar then shows **Notifications** (admins only).

There is nothing to enter during setup; everything is configured in the panel. The integration works locally: it reacts to calls and to the companion app's events and polls nothing.

## Removal
Delete the integration under *Settings → Devices & services*. Its entities and devices go with it; the configuration stays in `.storage/notification_subscription*` until you delete those files. Remove the folder from `custom_components` (or the repository in HACS) and restart. Copied script blueprints in `blueprints/script/notification_subscription/` are kept.

## Supported devices and functions
- **Companion app** (Android, iOS): every option of its notification payload, action buttons, clearing by tag.
- **Any other notify service** with the *Basic* profile (title and message), or your own device profile for anything else (e.g. TVs, Telegram, e-mail): you decide which option goes in which field.
- **Proxies** for integrations that can only send to a notify service.

## How it works
1. **Device profiles** describe a device type: per option whether it is supported, the field it is sent in (none: only for templates), its default and an optional template; title and message can have templates too (e.g. `🚨 {{ title }}` for high priority, or the progress after the message). Shipped: Android, iOS, Basic (title and message only); they can be reset to their default, and any profile can be duplicated.
2. **Notification profiles** are named option sets such as *Critical*. Each device profile decides what a notification profile means for its devices (e.g. Android: alarm channel, high priority, TTL 0) or leaves it out. Action buttons come from a notification profile's implementation or the call; a device profile only says whether its devices show them. A call picks one or several; they act as preset values per device.
3. **Devices**: notify action, device profile and optionally an owner (person). Companion app devices are suggested below the subscriptions.
4. **Actions**: buttons in notifications (event, open URL, text reply), optionally limited to some persons/standalone devices, with an optional Home Assistant action and "clear everywhere afterwards". The name identifies an action in the panel; the button text (default: the name) is what the notification shows. The Home Assistant action gets every value of the notification (`message`, `title`, `person`, `reply_text` …); the script blueprint *Notification action*, installed in `blueprints/script/notification_subscription/`, is a starting point for a script that takes them.
5. **Categories** decide who gets a message, optionally with option overrides (must-haves such as channel or title).
6. **Proxies** (experimental): own notify services such as `notify.kid1_proxy` for integrations that can only send to a notify service. Every call fires `notification_subscription_proxy` and runs the proxy's Home Assistant action with `message`, `title`, `target` and `data` as sent, to map them (e.g. with `notification_subscription.send`). The script blueprint *Notification proxy* is a starting point for a script that takes these values.
7. **Subscriptions**: one switch (`switch.*`) per person/standalone device and category. In the panel the subscription table is the hub: tap a category, person or device to edit it; new categories and devices are added below the table.
8. Automations send to **one** category:

```yaml
action: notification_subscription.send
data:
  category: event.category_door_notification   # the category's notification entity, or its id/name (templatable)
  title: Front door
  message: "Door open for {{ states('sensor.door_open_minutes') }} min"
  notification_profile: [persistent, chore]   # one or several (id or name), in this order; templatable
  persistent: true
  tag: door
  actions: [open_door, camera]   # added to the actions of the other layers
  actions_mode: replace         # optional: only the call's actions (none without any); default: combine
```

In the action editor the options are grouped like in the panel; icons, colors, images and videos have pickers (YAML mode for templates). Order of option values: device profile default < category < notification profiles (in the order of the call; later ones win) < call. Action buttons (not set by categories) are combined over the notification profiles and the call in the same order, without duplicates. With `actions_mode: replace` a call shows only its own buttons, or none.

Action buttons: each device whose profile supports them (Android and iOS by default, not Basic) gets the actions it may see, in the given order, at most 3 (Android); the rest is noted in the history. A tap fires `action` on the category's notification entity (with `action`, `person`, `device`, `tag`, `reply_text` …), then runs the action's Home Assistant action with the same values. URL buttons only open the URL (the app reports nothing back).

`notification_subscription.clear` removes the messages of one or more categories (also as a Home Assistant group) from all devices; every category also has a **Clear** button.

### Triggers and conditions
Each category's notification entity (`event.*`) is the trigger: `sent`, `cleared` and `action` (a button was tapped; with `action`, `person`, `device`, `reply_text` …). The integration provides no conditions; use the subscription switches' state.

### Examples
- **Door open**: category *Door* for the household; one person mutes it with the switch while on holiday.
- **Chores**: notification profile *Chore* adds the buttons *Done* and *Snooze*; a tap on *Done* runs a script and clears the message on every device.
- **Alarm**: notification profile *Critical* plays the alarm sound on Android and a critical alert on iOS; the TV only shows the title and message.
- **Progress**: e.g. the iOS profile's message template appends `({{ progress }} %)`.

| Entity | Purpose |
|---|---|
| `switch` per subscriber × category | Subscription toggle |
| `event` per category ("Notification") | Category choice in actions; fires `sent`/`cleared`/`action` (automation trigger) |
| `button` per category ("Clear") | Remove the category's messages everywhere |
| `sensor` Last notification / Active notifications | Status |

On the integration page, category devices are grouped under *Categories* and subscriber devices under *Subscribers* (config subentries, named in the server language). Devices of deleted categories or subscribers are removed.

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Known limitations
- Clearing, resending and action buttons need the companion app; other notify services can only receive.
- Android shows at most 3 buttons; URL buttons report nothing back.
- One integration entry; categories, profiles and devices live in the integration's storage, not in YAML.

## Troubleshooting
- **Nothing arrives**: check the subscription switch, the device's notify action and the history in the panel; each delivery notes why something was skipped (unsupported options, hidden buttons, template errors).
- **More detail**: set the log level in the panel's settings to *debug*.
- **Reporting a bug**: download the diagnostics on the integration page (message texts are left out) and open an issue.

## Development
See [CLAUDE.md](CLAUDE.md) for conventions.
```
python3 scripts/generate_services.py      # services.yaml + translations from params.py
python3 scripts/check_i18n.py             # panel translation keys
python3 -m pytest tests/unit              # pure logic
pip install -r requirements_test.txt
python3 -m pytest tests/integration       # against a real Home Assistant core
```
