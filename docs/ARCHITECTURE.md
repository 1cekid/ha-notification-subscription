# Architecture & open points

## Data model → implementation
| Model | Implementation |
|---|---|
| Person | Home Assistant `person` entity (not duplicated); a subscriber once it owns at least one device |
| Device | `devices`: name, `notify_service`, device profile, optional owner (`person_id`), `ha_device_id`, optional icon (standalone devices show it in the subscription matrix, else a placeholder), `enabled`. No owner = standalone (TV, Alexa) |
| Device profile | `profiles`: generic. For every option of the catalog: supported, target field (`title`, `message:prefix`, `data.<name>`), default. Plus clear command, TTS placeholder and its implementation of each notification profile (`notification_profiles: {id: values}`) |
| Notification profile | `notification_profiles`: name, icon. The values live in the device profiles; the panel edits them on the notification profile (`implementations` on upsert) |
| Category | `categories`: name, icon, overrides |
| Action | `actions`: name (button text), `type` (`event`, `uri`, `reply`), `uri`, `clear` (everywhere afterwards), `ha_action` (script sequence), `visible_to` (person entity ids / standalone device ids; empty = everyone) |
| Proxy | `proxies`: name, notify service (`notify.<service>`, registered by `proxies.py`; no device may send to it), optional script and Home Assistant action. Every call fires `notification_subscription_proxy` and runs them with what came in (blocking; an error is raised to the caller) |
| Sent button | `buttons`: token → message, device, action, category, tag (limited; dropped when the message is cleared) |
| Subscription | `subscriptions`: exactly one row per category × subscriber (creates the switch) |
| Override layers | device profile default < category overrides < notification profiles (device profile's implementations, in the call's order) < call options. None per device |
| Notification / delivery | History (`history`, limited) with delivery status per device |

Devices: one hub device, one device per category and per subscriber. Category and subscriber devices live in the config subentries `categories` and `subscribers` (created on setup, recreated if deleted; existing devices are moved there with their entities). Devices without a matching category or subscriber are removed on every change and on start (`devices.py`).

Category groups: plain Home Assistant groups of category entities (used by `clear`).

The option catalog (`params.py`) holds all documented notification options of the Android companion app, including action buttons (`actions`: ordered ids, combined over all layers without duplicates instead of replaced), grouped for the panel. Help texts carry no device compatibility; that is defined by the device profile. Seeds: "Android" (all options except the iOS sound options, default `priority: high`, implements *Critical* as alarm channel + high importance + `ttl: 0`), "iOS" (title, tag, group, tap target as `data.url`, image, video, auto clear, interruption level, sound, action buttons; no persistent re-send as iOS reports no dismissals; implements *Critical* as interruption level `critical` + critical sound at full volume) and "Basic" (generic: title as message prefix, nothing else). Companion app suggestions get the iOS or Android profile by the app's OS.

Migrations (`migrations.py`) run once through Home Assistant's Store when the storage version is older. Only the steps from the last released version are kept. On every load, profiles are matched to the option catalog.

The send action offers the configured notification profiles and actions as choices (`async_set_service_schema`, updated on every change).

## `send` flow
Resolve category and the call's notification profiles (applied in the call's order, later ones win; action buttons combined over all layers without duplicates) → recipients (person ⇒ all their enabled devices, standalone device ⇒ itself; the panel test can target one device) → merge options per device → drop unsupported ones and note them in history/log → payload by the profile's target fields → `notify.<service>`. Messages with a tag are tracked as active (clear, auto clear, resend).

Action buttons: per device, actions it may not see are dropped (none are chosen if its profile does not support the option), then the first 3 are sent as `data.actions`; each button's key is `NS_<random token>`, remembered with message and device. A message with a "clear everywhere" button gets a tag. On `mobile_app_notification_action` with one of our keys: the token must be known, its device and action must still exist, a reported `device_id` must belong to the device (see below) and the device must still be allowed to see the action; otherwise the tap is rejected and logged. Then `action` is fired on the category's event entity, the action's script is called with the tap values as data (a script service accepts any data, so no mapping is needed; the shipped blueprint declares them as fields), then its Home Assistant action runs (parallel script, tap values as variables), and with `clear` the message is cleared everywhere. Each tap is noted on its message in the history (button, device, person, reply, result of the Home Assistant action, cleared; rejected taps with the reason); taps on unknown buttons only in the log. A message swiped away on a device is noted there as well (device, person, re-sent); one the integration cleared itself is no longer tracked when the app reports it, so it is not noted. Clearing everywhere is noted with its cause (clear action, the category's Clear button, auto clear, category deleted); a tap with *clear* notes it on the tap itself. URL buttons use the app's fixed key `URI` and are not tracked.

Persistent: Android reports dismissal as `mobile_app_notification_cleared`; the integration sends again (no time limit) until `clear` runs. Auto clear: per device profile either by the integration (timer + clear, noted in the history) or by the device (the seconds go to a field such as `data.timeout`; works offline, not tracked).

## Assumptions to verify on a real device
- Companion app events carry `device_id` = the app's registration id (seen on a real device), which is the `mobile_app` identifier of the Home Assistant device, not its registry id. Both are accepted.
- The cleared event contains `tag` and `device_id`. Without `device_id` and with several recipients nothing is re-sent (logged).
- Own clear commands may also trigger a cleared event; handled (entry is removed first).
- The action event carries `reply_text` for text replies (documented).
- Companion suggestions: the person is found via their `device_trackers`.

## Open
- Action buttons on iOS (action categories) and other platforms.
- Delivering open persistent messages to new subscribers.
- More shipped device profiles (Alexa, iOS …).
- Panel: no live update (reloads after each action), basic validation only.

## Deferred technical debt (code review of 0.3.0)
- Typed data model (`TypedDict` or dataclasses instead of `dict[str, Any]`) and complete type annotations in the platform files.
- Panel: split `panel.js` into modules, re-render only what changed instead of the whole page and state, and add tests for its logic (e.g. date formatting) once it is modular.
