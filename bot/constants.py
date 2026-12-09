"""Static definitions: protection rules, modes, rights and defaults.

Labels are not here: every user-facing string lives in i18n.py (Arabic and
English). This module only says *what* exists and how it is grouped.
"""

# ------------------------------------------------------------------ rules
# Panel categories, in display order -> the toggle flags they contain.
RULE_GROUPS: dict[str, tuple[str, ...]] = {
    "text": (
        "anti_raid", "raid_emergency", "block_profanity",
        "block_links", "links_admins_only", "block_phone_numbers", "anti_kasra",
        "anti_mass_mention", "anti_spam_hashtags",
    ),
    "media": (
        "block_text", "block_live_photo", "block_gif", "block_stickers", "block_video", "block_video_note", "block_voice",
        "block_audio", "block_document", "block_paid_media", "block_story", "block_poll", "block_checklist",
        "block_dice", "block_game", "block_contact", "block_location", "block_giveaway", "block_invoice",
    ),
    "quotes": (
        "block_blockquote", "block_quote_reply", "block_external_reply", "block_media_quote", "block_story_reply",
        "block_replies", "block_forwards",
    ),
    "extras": (
        "block_spoiler", "block_custom_emoji", "block_buttons", "block_inline_bots", "block_link_preview",
        "delete_service",
    ),
    "behaviour": (
        "anti_flood", "anti_duplicate", "block_edited_text", "block_edited_media", "block_channel_posts",
        "block_empty",
    ),
}
PROTECTION_FLAGS: tuple[str, ...] = tuple(f for flags in RULE_GROUPS.values() for f in flags)

# Media-type flags -> Message attributes that trigger them.
MEDIA_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("block_live_photo", ("live_photo",)),
    ("block_gif", ("animation",)),
    ("block_stickers", ("sticker",)),
    ("block_video_note", ("video_note",)),
    ("block_voice", ("voice",)),
    ("block_video", ("video",)),
    ("block_audio", ("audio",)),
    ("block_document", ("document",)),
    ("block_paid_media", ("paid_media",)),
    ("block_story", ("story",)),
    ("block_poll", ("poll",)),
    ("block_checklist", ("checklist",)),
    ("block_dice", ("dice",)),
    ("block_game", ("game",)),
    ("block_contact", ("contact",)),
    ("block_location", ("location", "venue")),
    ("block_giveaway", ("giveaway", "giveaway_winners")),
    ("block_invoice", ("invoice",)),
)

# Every attribute that means "this post carries content" (used for empty-post detection).
CONTENT_ATTRS: tuple[str, ...] = ("photo",) + tuple(a for _, attrs in MEDIA_RULES for a in attrs)

# Service messages a channel can produce (pins, title/photo changes, live streams…).
SERVICE_ATTRS: tuple[str, ...] = (
    "pinned_message", "new_chat_title", "new_chat_photo", "delete_chat_photo", "video_chat_started",
    "video_chat_ended", "video_chat_scheduled", "video_chat_participants_invited",
    "message_auto_delete_timer_changed", "boost_added", "chat_background_set", "giveaway_created",
    "giveaway_completed",
)

DEFAULT_FLAGS: dict[str, bool] = dict.fromkeys(PROTECTION_FLAGS, False)
DEFAULT_FLAGS.update(
    block_links=True,
    anti_kasra=True,
    anti_raid=True,
    raid_emergency=True,
    block_profanity=True,
    block_edited_text=True,
    block_edited_media=True,
    block_gif=True,
    anti_flood=True,
    anti_duplicate=True,
    anti_mass_mention=True,
    block_empty=True,
    block_external_reply=True,  # quoting content from other chats is a common spam/leak vector
)

IMAGE_MODES = ("allow", "block_all", "admins_only")
ENGLISH_MODES = ("disabled", "delete_all", "admins_only", "selected_users")
# In a channel the only thing the bot can do to an identified author is act on
# their admin rights (members cannot post in a channel at all).
PUNISHMENT_MODES = ("delete_only", "delete_restrict", "delete_demote")
ALERT_MODES = ("instant", "digest", "critical")  # critical = only emergencies/high priority
LANGS = ("ar", "en")

# Real Telegram channel-admin rights (promoteChatMember kwargs).
TELEGRAM_RIGHTS: tuple[str, ...] = (
    "can_post_messages", "can_edit_messages", "can_delete_messages", "can_change_info", "can_invite_users",
    "can_restrict_members", "can_pin_messages", "can_manage_video_chats", "can_post_stories",
    "can_edit_stories", "can_delete_stories", "can_manage_direct_messages", "can_promote_members",
)
NO_RIGHTS = dict.fromkeys(TELEGRAM_RIGHTS, False)
DEFAULT_RIGHTS = dict(NO_RIGHTS, can_post_messages=True)

# Rights the BOT itself needs in each channel to enforce anything.
REQUIRED_BOT_RIGHTS = ("can_delete_messages", "can_promote_members", "can_restrict_members")

DEFAULT_SETTINGS: dict = {
    "flags": DEFAULT_FLAGS,
    "image_mode": "allow",
    "english_mode": "disabled",
    "english_users": [],
    "punishment_mode": "delete_restrict",
    "forbidden_words_enabled": False,
    "emergency_mode": False,
    "emergency_trigger_count": 10,  # 0 = never auto-trigger
    "emergency_counters": {},  # str(chat_id) -> violations since last reset, per channel
    "public_alerts": False,
    "alert_chat_id": None,
    "alert_template": "",  # "" = built-in template in the reader's language
    "alert_mode": "digest",
    "alert_digest_seconds": 5,
    "flood_thresholds": [[5, 5], [8, 10], [12, 20]],  # [count, seconds]
    "duplicate_window": 60,
    "duplicate_repeat": 3,
    "mention_threshold": 4,
    "hashtag_threshold": 5,
    "max_length": 0,  # 0 = no limit
    "link_whitelist": [],  # domains always allowed, e.g. ["youtube.com"]
    "quiet_hours": None,  # [start_hour, end_hour] -> every post in that window is deleted
    "utc_offset": 3,  # Baghdad
    "emoji_set": "",  # custom emoji pack name ("" = env CUSTOM_EMOJI_SET)
}

STAT_KEYS = ("deleted", "edits_blocked", "links", "words", "english", "media", "quotes", "flood",
             "emergencies", "service")
