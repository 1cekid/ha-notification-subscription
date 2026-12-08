"""Constants for Notification Subscription."""

DOMAIN = "notification_subscription"

STORAGE_KEY = DOMAIN
STORAGE_HISTORY_KEY = f"{DOMAIN}.history"
STORAGE_VERSION = 8  # bump together with a step in migrations.py
STORAGE_HISTORY_VERSION = 1

PANEL_URL_PATH = "notification-subscription"
STATIC_URL = f"/{DOMAIN}_static"

SIGNAL_CHANGED = f"{DOMAIN}_changed"
SIGNAL_NOTIFICATION = f"{DOMAIN}_notification"

# Fired by the Android companion app when the user swipes a notification away.
EVENT_MOBILE_CLEARED = "mobile_app_notification_cleared"
EVENT_PROXY = f"{DOMAIN}_proxy"  # a proxy notify service was called

SUBSCRIBER_PERSON = "person"
SUBSCRIBER_DEVICE = "device"

STATUS_SENT = "sent"
STATUS_FAILED = "failed"
STATUS_OK = "ok"  # button tap handled
STATUS_REJECTED = "rejected"  # button tap that did not pass the checks
STATUS_RUNNING = "running"  # button tap whose Home Assistant action is still running

EVENT_SENT = "sent"
EVENT_CLEARED = "cleared"
EVENT_ACTION = "action"

# Fired by the Android companion app when a notification button is tapped.
EVENT_MOBILE_ACTION = "mobile_app_notification_action"
BUTTON_PREFIX = "NS_"
# Why messages were cleared everywhere (noted in the history; a tap notes its own clearing).
CLEAR_ACTION = "action"
CLEAR_BUTTON = "button"
CLEAR_AUTO = "auto_clear"
CLEAR_CATEGORY_DELETED = "category_deleted"  # action key of our buttons: NS_<token>

LOG_LEVELS = ("error", "info", "debug")

DEFAULT_SETTINGS = {"log_level": "info", "history_size": 200}

MAX_ACTIVE = 200
MAX_BUTTONS_TRACKED = 1000  # sent action buttons remembered for matching taps


def category_event_uid(category_id: str) -> str:
    """Unique id of the event entity of a category (also its public handle)."""
    return f"category_{category_id}_event"


def category_id_from_uid(unique_id: str) -> str | None:
    """Inverse of category_event_uid."""
    if unique_id.startswith("category_") and unique_id.endswith("_event"):
        return unique_id[len("category_") : -len("_event")]
    return None


def subscription_key(category_id: str, subscriber_type: str, subscriber_id: str) -> str:
    """Key of a subscription."""
    return f"{category_id}:{subscriber_type}:{subscriber_id}"

# Config subentries that group the devices on the integration page (issue #6).
SUBENTRY_CATEGORIES = "categories"
SUBENTRY_SUBSCRIBERS = "subscribers"
