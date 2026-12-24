"""Constants for the List or Pick integration."""

from datetime import timedelta
import logging

DOMAIN = "list_or_pick"
LOGGER = logging.getLogger(__package__)

CONF_SERVER = "server"
SERVERS = {
    "production": "https://api.listorpick.com",
    "test": "https://usertestapi.listorpick.com",
}

WEBSITES = {
    "production": "https://listorpick.com",
    "test": "https://usertest.listorpick.com",
}

SUBENTRY_VOTER = "voter"
CONF_PERSON = "person"
CONF_DISPLAY_NAME = "display_name"
CONF_IS_ACCOUNT_HOLDER = "is_account_holder"
CONF_NOTIFY_ACTION = "notify_action"
CONF_TABLET_VOTING = "tablet_voting"
CONF_VOTER_KEY = "voter_key"
# Server limit on a voter's name
MAX_VOTER_NAME = 50

CONF_SHOW = "show"
SHOW_BOTH = "both"
SHOW_CREATED = "created"
SHOW_SHARED = "shared"
CONF_KEEP_HOURS = "keep_hours"
DEFAULT_KEEP_HOURS = 24
CONF_VOTER_NAMES = "voter_names"
NAMES_INITIAL = "initial"
NAMES_FULL = "full"
NAMES_HIDDEN = "hidden"
CONF_CLOSING_SOON_MINUTES = "closing_soon_minutes"
DEFAULT_CLOSING_SOON_MINUTES = 30
CONF_MIN_POLL_SECONDS = "min_poll_seconds"
CONF_CLOSE_WHEN_VOTED = "close_when_voted"
DEFAULT_CLOSE_WHEN_VOTED = True

MIN_POLL = timedelta(seconds=15)
MAX_POLL = timedelta(seconds=900)

VOTE_ACTION_PREFIX = "LOP_VOTE"
