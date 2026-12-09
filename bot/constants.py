"""Static definitions: protection flags, modes, rights and defaults."""

# Toggleable protection flags -> label shown in the panel.
PROTECTION_FLAGS: dict[str, str] = {
    "block_links": "Block links (any x.yy, hidden links, URL buttons)",
    "links_admins_only": "Allow links for admins only",
    "block_phone_numbers": "Block phone numbers",
    "block_edited_text": "Block editing text",
    "block_edited_media": "Block editing/replacing media",
    "anti_flood": "Rate-limit (flood) detection",
    "anti_duplicate": "Duplicate content detection",
    "anti_mass_mention": "Mass mentions",
    "anti_spam_hashtags": "Spammy hashtags",
    "anti_kasra": "مانع الكسرات",
    "block_forwards": "Block forwarded posts",
    "block_channel_posts": "Block unsigned posts (sent as channel)",
    "block_gif": "Block GIFs",
    "block_stickers": "Block stickers",
    "block_video": "Block videos",
    "block_video_note": "Block video notes",
    "block_voice": "Block voice messages",
    "block_audio": "Block audio files",
    "block_document": "Block files",
    "block_poll": "Block polls",
    "block_game": "Block games",
    "block_contact": "Block contacts",
    "block_location": "Block locations",
    "block_empty": "Block empty messages",
}

DEFAULT_FLAGS: dict[str, bool] = {k: False for k in PROTECTION_FLAGS}
DEFAULT_FLAGS.update(
    block_links=True,
    anti_kasra=True,
    block_edited_text=True,
    block_edited_media=True,
    block_gif=True,
    anti_flood=True,
    anti_duplicate=True,
    anti_mass_mention=True,
    block_empty=True,
)

IMAGE_MODES = {
    "allow": "Allow images",
    "block_all": "Block all images",
    "admins_only": "Images for admins only",
}

ENGLISH_MODES = {
    "disabled": "Disabled",
    "delete_all": "Delete any English letters",
    "admins_only": "Allow admins only",
    "selected_users": "Allow selected users only",
}

# In a channel the only thing the bot can do to an identified author is act on
# their admin rights (members cannot post in a channel at all).
PUNISHMENT_MODES = {
    "delete_only": "Delete only",
    "delete_restrict": "Delete + strip admin rights (keep listed)",
    "delete_demote": "Delete + demote admin completely",
}

# Real Telegram channel-admin rights (promoteChatMember kwargs).
TELEGRAM_RIGHTS = {
    "can_post_messages": "Post messages",
    "can_edit_messages": "Edit others' messages",
    "can_delete_messages": "Delete messages",
    "can_change_info": "Change channel info",
    "can_invite_users": "Invite via link",
    "can_restrict_members": "Ban members",
    "can_pin_messages": "Pin messages",
    "can_manage_video_chats": "Manage live streams",
    "can_post_stories": "Post stories",
    "can_edit_stories": "Edit stories",
    "can_delete_stories": "Delete stories",
    "can_manage_direct_messages": "Manage direct messages",
    "can_promote_members": "Add new admins",
}
NO_RIGHTS = {k: False for k in TELEGRAM_RIGHTS}
DEFAULT_RIGHTS = dict(NO_RIGHTS, can_post_messages=True)

# Rights the BOT itself needs in the channel to enforce anything.
REQUIRED_BOT_RIGHTS = ("can_delete_messages", "can_promote_members", "can_restrict_members")

DEFAULT_ALERT_TEMPLATE = (
    "🚨 Security Alert\n\n"
    "Violation: {violation}\n"
    "Author: {name}\n"
    "ID: {user_id}\n"
    "Time: {time}\n"
    "Action: {punishment}\n\n"
    "Content:\n{original}"
)

DEFAULT_SETTINGS: dict = {
    "flags": DEFAULT_FLAGS,
    "image_mode": "allow",
    "english_mode": "disabled",
    "english_users": [],
    "punishment_mode": "delete_restrict",
    "forbidden_words_enabled": False,
    "emergency_mode": False,
    "emergency_trigger_count": 10,  # 0 = never auto-trigger
    "emergency_counter": 0,
    "public_alerts": False,
    "alert_chat_id": None,
    "alert_template": DEFAULT_ALERT_TEMPLATE,
    "flood_thresholds": [[5, 5], [8, 10], [12, 20]],  # [count, seconds]
    "duplicate_window": 60,
    "duplicate_repeat": 3,
    "mention_threshold": 4,
    "hashtag_threshold": 5,
}

STAT_KEYS = ("deleted", "edits_blocked", "links", "words", "english", "media", "flood", "emergencies")
