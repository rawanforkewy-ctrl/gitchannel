"""Static definitions: protection rules, modes, rights and defaults.

Labels are not here: every user-facing string lives in i18n.py (Arabic and
English). This module only says *what* exists and how it is grouped.
"""

# ------------------------------------------------------------------ rules
# Panel categories, in display order -> the toggle flags they contain.
RULE_GROUPS: dict[str, tuple[str, ...]] = {
    "text": (
        "anti_raid", "raid_emergency", "anti_similar", "block_profanity",
        "block_links", "links_admins_only", "block_usernames", "block_phone_numbers", "anti_kasra",
        "anti_mass_mention", "anti_spam_hashtags",
    ),
    "media": (
        "block_text", "block_rich_message", "block_live_photo", "block_gif", "block_stickers", "block_video", "block_video_note", "block_voice",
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
    "languages": (
        "block_cyrillic", "block_cjk", "block_hebrew", "block_indic", "block_zalgo",
    ),
    "behaviour": (
        "anti_flood", "anti_duplicate", "block_edited_text", "block_edited_media", "block_channel_posts",
        "block_empty",
    ),
}
# Porn / nudity filter (own panel page). block_nsfw is a protection rule; the
# other two tune it.
NSFW_FLAGS: tuple[str, ...] = ("block_nsfw", "nsfw_video", "nsfw_emergency")
PROTECTION_FLAGS: tuple[str, ...] = tuple(f for flags in RULE_GROUPS.values() for f in flags) + ("block_nsfw",)
NSFW_LEVELS = ("strict", "balanced", "relaxed")

# Admin watch & identity lock (panel section "Watch & identity").
WATCH_FLAGS: tuple[str, ...] = ("watch_admins", "watch_mass_bans", "watch_renames", "lock_identity",
                                "identity_emergency")
# Turning one of these OFF (or dry_run ON) weakens protection: every other
# owner is told who did it, in case an owner account was taken over.
SENSITIVE_FLAGS: tuple[str, ...] = ("block_links", "anti_kasra", "anti_raid", "raid_emergency", "anti_similar",
                                    "block_profanity", "watch_admins", "watch_mass_bans", "lock_identity",
                                    "watch_renames", "anti_flood", "block_nsfw")
# Other switches (panel "Advanced").
EXTRA_FLAGS: tuple[str, ...] = ("dry_run", "daily_report", "archive_posts", "ocr_images", "live_monitor")
ALL_FLAGS: tuple[str, ...] = PROTECTION_FLAGS + ("nsfw_video", "nsfw_emergency") + WATCH_FLAGS + EXTRA_FLAGS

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
    ("block_rich_message", ("rich_message",)),
)

# Every attribute that means "this post carries content" (used for empty-post detection).
CONTENT_ATTRS: tuple[str, ...] = ("photo",) + tuple(a for _, attrs in MEDIA_RULES for a in attrs)
# Kinds found *inside* rich messages -> the media flag that governs them ("photo" uses image_mode).
RICH_KIND_FLAGS: dict[str, str] = {
    "video": "block_video", "animation": "block_gif", "audio": "block_audio", "document": "block_document",
    "voice": "block_voice", "location": "block_location",
}

# Service messages a channel can produce (pins, title/photo changes, live streams…).
SERVICE_ATTRS: tuple[str, ...] = (
    "pinned_message", "new_chat_title", "new_chat_photo", "delete_chat_photo", "video_chat_started",
    "video_chat_ended", "video_chat_scheduled", "video_chat_participants_invited",
    "message_auto_delete_timer_changed", "boost_added", "chat_background_set", "giveaway_created",
    "giveaway_completed", "chat_owner_left", "chat_owner_changed", "suggested_post_approved",
    "suggested_post_declined", "suggested_post_paid", "suggested_post_refunded", "suggested_post_approval_failed",
    "direct_message_price_changed", "paid_message_price_changed", "checklist_tasks_done", "checklist_tasks_added",
    "poll_option_added", "poll_option_deleted",
)
# Service messages that always raise a critical alert (a takeover signal).
CRITICAL_SERVICE: tuple[str, ...] = ("chat_owner_changed", "chat_owner_left")
IDENTITY_SERVICE: tuple[str, ...] = ("new_chat_title", "new_chat_photo", "delete_chat_photo")

DEFAULT_FLAGS: dict[str, bool] = dict.fromkeys(ALL_FLAGS, False)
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
    anti_similar=True,  # only acts on learned raid samples
    watch_admins=True,
    watch_mass_bans=True,
    watch_renames=True,
    block_nsfw=True,
    ocr_images=True,  # text inside pictures, stickers and video frames (raid rules only)
    live_monitor=True,  # alert the owners when the bot is slow, refused, crashed or short of memory
    nsfw_video=True,  # sample frames of whole videos/GIFs, not only the thumbnail
    nsfw_emergency=True,  # near-certain porn (>=90%) locks everything down, like a raid post
)

IMAGE_MODES = ("allow", "block_all", "admins_only")
ENGLISH_MODES = ("disabled", "delete_all", "admins_only", "selected_users")
# In a channel the only thing the bot can do to an identified author is act on
# their admin rights (members cannot post in a channel at all).
PUNISHMENT_MODES = ("delete_only", "delete_restrict", "delete_demote")
ALERT_MODES = ("instant", "digest", "critical")
UNKNOWN_SIG_POLICIES = ("emergency", "alert")  # alert = delete + ask to map; emergency only on raid/repeat  # critical = only emergencies/high priority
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
OPTIONAL_BOT_RIGHTS = ("can_change_info", "can_invite_users")  # identity lock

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
    "unknown_signature_policy": "emergency",
    "mass_ban_threshold": [5, 60],  # bans by one admin within N seconds
    "max_emoji": 0,  # 0 = no limit
    "similarity_threshold": 0.6,
    "daily_report_hour": 9,
    "archive_chat_id": None,
    "identity": {},  # str(chat_id) -> {"title", "description", "username", "photo": bool}
    "nsfw_level": "balanced",  # strict | balanced | relaxed
    "observe": [],  # rule flags in observe mode: hits are reported, nothing is deleted
}

STAT_KEYS = ("deleted", "edits_blocked", "links", "words", "english", "media", "quotes", "flood",
             "emergencies", "service", "identity_reverts", "admin_alerts", "dry_run", "nsfw", "nsfw_scanned",
             "observed")
