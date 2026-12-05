# Architecture & open points

## Data model → implementation
| Model | Implementation |
|---|---|
| Person | Home Assistant `person` entity (not duplicated); a subscriber once it owns at least one device |
| Device | `devices`: name, `notify_service`, device profile, optional owner (`person_id`), `ha_device_id`, optional icon (standalone devices show it in the subscription matrix, else a placeholder), `enabled`. No owner = standalone (TV, Alexa) |
| Device profile | `profiles`: generic. For every option of the catalog: supported, target field (`title`, `message:prefix`, `data.<name>`), default. Plus clear command, TTS placeholder and its implementation of each notification profile (`notification_profiles: {id: values}`) |
| Notification profile | `notification_profiles`: name, icon. The values live in the device profiles |
| Category | `categories`: name, icon, overrides, default `notification_profile_id` |
| Subscription | `subscriptions`: exactly one row per category × subscriber (creates the switch) |
| Override layers | device profile default < category overrides < notification profile (device profile's implementation) < call options. None per device |
| Notification / delivery | History (`history`, limited) with delivery status per device |

Devices: one hub device, one device per category and per subscriber. Category and subscriber devices live in the config subentries `categories` and `subscribers` (created on setup, recreated if deleted; existing devices are moved there with their entities). Devices without a matching category or subscriber are removed on every change and on start (`devices.py`).

Category groups: plain Home Assistant groups of category entities (used by `clear`).

The option catalog (`params.py`) holds all documented notification options of the Android companion app (without action buttons), grouped for the panel. Help texts carry no device compatibility; that is defined by the device profile. Seeds: "Android" (all options, default `priority: high`, implements *Critical* as alarm channel + `ttl: 0` + high priority/importance) and "LG TV" (title as prefix, image as `data.icon`).

Migrations (`migrations.py`) run once through Home Assistant's Store when the storage version is older: version 1 (0.1–0.3) → 2 makes type-based profiles generic and turns the `critical` option and presets into the notification profile *Critical* (the `persistent` preset is dropped, so persistent no longer implies sticky). On every load, profiles are matched to the option catalog.

The send action offers the configured notification profiles as choices (`async_set_service_schema`, updated on every change).

## `send` flow
Resolve category and notification profile (call, else category default) → recipients (person ⇒ all their enabled devices, standalone device ⇒ itself; the panel test can target one device) → merge options per device → drop unsupported ones and note them in history/log → payload by the profile's target fields → `notify.<service>`. Messages with a tag are tracked as active (clear, auto clear, resend).

Persistent: Android reports dismissal as `mobile_app_notification_cleared`; the integration sends again (no time limit) until `clear` runs. Auto clear = timer + clear.

## Assumptions to verify on a real device
- The cleared event contains `tag` (certain) and `device_id` (**uncertain**). Without `device_id` and with several recipients nothing is re-sent (logged).
- Own clear commands may also trigger a cleared event; handled (entry is removed first).
- Companion suggestions: the person is found via their `device_trackers`.

## Open
- Action buttons / action sets (intentionally left out).
- Delivering open persistent messages to new subscribers.
- More shipped device profiles (Alexa, iOS …).
- Panel: no live update (reloads after each action), basic validation only.

## Deferred technical debt (code review of 0.3.0)
- Typed data model (`TypedDict` or dataclasses instead of `dict[str, Any]`) and complete type annotations in the platform files.
- Panel: split `panel.js` into modules, re-render only what changed instead of the whole page and state, and add tests for its logic (e.g. date formatting) once it is modular.
