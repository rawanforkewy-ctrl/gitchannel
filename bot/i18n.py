"""All user-facing text, in Arabic and English. t(lang, key, **kw)."""
from __future__ import annotations

# key -> (Arabic, English)
S: dict[str, tuple[str, str]] = {
    # ---------------------------------------------------------- groups
    "g.text": ("النصوص والروابط", "Text & links"),
    "g.media": ("الوسائط", "Media"),
    "g.quotes": ("الاقتباس والردود", "Quotes & replies"),
    "g.extras": ("التنسيق والإضافات", "Formatting & extras"),
    "g.behaviour": ("السلوك والتعديل", "Behaviour & edits"),
    # ----------------------------------------------------------- flags
    "f.block_links": ("منع الروابط (أي x.yy ومخفية وأزرار)", "Block links (any x.yy, hidden, buttons)"),
    "f.links_admins_only": ("الروابط مسموحة للمشرفين", "Links allowed for admins"),
    "f.block_phone_numbers": ("منع أرقام الهواتف", "Block phone numbers"),
    "f.anti_kasra": ("مانع كلمة الكسرة بكل أشكالها", "Block the word kasra (all disguises)"),
    "f.anti_raid": ("كشف منشورات الكسرات والاختراق", "Detect raid (kasra) posts"),
    "f.raid_emergency": ("تشغيل الطوارئ فوراً عند كسرة", "Instant emergency on a raid post"),
    "f.block_profanity": ("منع الشتائم", "Block profanity"),
    "f.anti_mass_mention": ("منع التاكات الكثيرة", "Mass mentions"),
    "f.anti_spam_hashtags": ("منع الهاشتاكات الكثيرة", "Spammy hashtags"),
    "f.block_text": ("الرسائل النصية فقط (بدون وسائط)", "Text-only posts"),
    "f.block_media_quote": ("اقتباس أو رد على صورة/فيديو/ملف/أي وسائط", "Quoting or replying to media"),
    "f.block_story_reply": ("الرد على القصص", "Replies to stories"),
    "f.block_live_photo": ("الصور الحيّة", "Live photos"),
    "f.block_gif": ("المتحركات GIF", "GIFs"),
    "f.block_stickers": ("الملصقات", "Stickers"),
    "f.block_video": ("الفيديو", "Videos"),
    "f.block_video_note": ("الفيديو الدائري", "Video notes"),
    "f.block_voice": ("البصمات الصوتية", "Voice messages"),
    "f.block_audio": ("الملفات الصوتية", "Audio files"),
    "f.block_document": ("الملفات", "Files"),
    "f.block_paid_media": ("الوسائط المدفوعة", "Paid media"),
    "f.block_story": ("القصص", "Stories"),
    "f.block_poll": ("الاستفتاءات", "Polls"),
    "f.block_checklist": ("قوائم المهام", "Checklists"),
    "f.block_dice": ("النرد والإيموجي المتحرك", "Dice"),
    "f.block_game": ("الألعاب", "Games"),
    "f.block_contact": ("جهات الاتصال", "Contacts"),
    "f.block_location": ("المواقع", "Locations"),
    "f.block_giveaway": ("السحوبات", "Giveaways"),
    "f.block_invoice": ("الفواتير", "Invoices"),
    "f.block_blockquote": ("بلوك الاقتباس", "Blockquotes"),
    "f.block_quote_reply": ("الرد المقتبس", "Quoted replies"),
    "f.block_external_reply": ("الاقتباس من محادثة ثانية", "Quotes from other chats"),
    "f.block_replies": ("كل الردود", "All replies"),
    "f.block_forwards": ("التوجيه (Forward)", "Forwards"),
    "f.block_spoiler": ("النص والوسائط المخفية (Spoiler)", "Spoilers"),
    "f.block_custom_emoji": ("الإيموجي المميز", "Custom emoji"),
    "f.block_buttons": ("الأزرار تحت المنشور", "Inline buttons"),
    "f.block_inline_bots": ("النشر عبر بوت (via @bot)", "Posts via inline bots"),
    "f.block_link_preview": ("معاينة الروابط", "Link previews"),
    "f.delete_service": ("حذف رسائل الخدمة (تثبيت، تغيير اسم…)", "Delete service messages"),
    "f.anti_flood": ("كشف النشر السريع", "Flood detection"),
    "f.anti_duplicate": ("كشف التكرار", "Duplicate detection"),
    "f.block_edited_text": ("منع تعديل النص", "Block text edits"),
    "f.block_edited_media": ("منع تعديل/استبدال الوسائط", "Block media edits"),
    "f.block_channel_posts": ("منع المنشورات بدون توقيع", "Block unsigned posts"),
    "f.block_empty": ("منع الرسائل الفارغة", "Block empty posts"),
    # ----------------------------------------------------------- modes
    "img.allow": ("السماح بالصور", "Allow images"),
    "img.block_all": ("منع كل الصور", "Block all images"),
    "img.admins_only": ("الصور للمشرفين فقط", "Images for admins only"),
    "en.disabled": ("معطّل", "Disabled"),
    "en.delete_all": ("حذف أي حرف إنكليزي", "Delete any English"),
    "en.admins_only": ("مسموح للمشرفين", "Allowed for admins"),
    "en.selected_users": ("مسموح لأشخاص محددين", "Allowed for selected users"),
    "pun.delete_only": ("حذف فقط", "Delete only"),
    "pun.delete_restrict": ("حذف + تجميد صلاحيات المشرف", "Delete + freeze admin"),
    "pun.delete_demote": ("حذف + تنزيل المشرف نهائياً", "Delete + demote admin"),
    "al.instant": ("فوري (رسالة لكل مخالفة)", "Instant (one per violation)"),
    "al.digest": ("ملخّص مجمّع", "Grouped digest"),
    "al.critical": ("الحرجة فقط", "Critical only"),
    # ---------------------------------------------------------- rights
    "r.can_post_messages": ("نشر المنشورات", "Post messages"),
    "r.can_edit_messages": ("تعديل منشورات الآخرين", "Edit others' posts"),
    "r.can_delete_messages": ("حذف المنشورات", "Delete messages"),
    "r.can_change_info": ("تغيير معلومات القناة", "Change channel info"),
    "r.can_invite_users": ("الدعوة بالرابط", "Invite via link"),
    "r.can_restrict_members": ("حظر الأعضاء", "Ban members"),
    "r.can_pin_messages": ("تثبيت المنشورات", "Pin messages"),
    "r.can_manage_video_chats": ("إدارة البث المباشر", "Manage live streams"),
    "r.can_post_stories": ("نشر القصص", "Post stories"),
    "r.can_edit_stories": ("تعديل القصص", "Edit stories"),
    "r.can_delete_stories": ("حذف القصص", "Delete stories"),
    "r.can_manage_direct_messages": ("إدارة الرسائل المباشرة", "Manage direct messages"),
    "r.can_promote_members": ("إضافة مشرفين", "Add new admins"),
    # ------------------------------------------------------ violations
    "v.empty": ("رسالة فارغة", "Empty message"),
    "v.unsigned": ("منشور بدون توقيع", "Unsigned post"),
    "v.image": ("صورة", "Image"),
    "v.link": ("رابط", "Link"),
    "v.phone": ("رقم هاتف", "Phone number"),
    "v.kasra": ("كسرة", "Kasra"),
    "v.raid": ("منشور كسرة/اختراق", "Raid post"),
    "v.profanity": ("شتيمة", "Profanity"),
    "v.word": ("كلمة محظورة", "Forbidden word"),
    "v.english": ("نص إنكليزي", "English text"),
    "v.mention": ("تاكات كثيرة", "Mass mention"),
    "v.hashtag": ("هاشتاكات كثيرة", "Spammy hashtags"),
    "v.length": ("منشور أطول من الحد", "Post too long"),
    "v.quiet": ("نشر بوقت الهدوء", "Quiet hours"),
    "v.duplicate": ("محتوى مكرر", "Duplicate content"),
    "v.flood": ("نشر سريع", "Flood"),
    "v.edit_text": ("تعديل نص", "Edited text"),
    "v.edit_caption": ("تعديل وصف", "Edited caption"),
    "v.edit_media": ("تعديل/استبدال وسائط", "Edited/replaced media"),
    # -------------------------------------------------------------- UI
    "main.title": ("<b>لوحة التحكم</b>\nاختر قسماً:", "<b>Control panel</b>\nChoose a section:"),
    "main.channels": ("القنوات المحمية: {n}", "Protected channels: {n}"),
    "main.emergency_on": ("وضع الطوارئ <b>شغّال</b>", "Emergency mode is <b>ON</b>"),
    "btn.rules": ("قواعد الحماية", "Protection rules"),
    "btn.images": ("الصور", "Images"),
    "btn.words": ("الكلمات المحظورة", "Forbidden words"),
    "btn.english": ("الإنكليزي", "English"),
    "btn.punish": ("العقوبة", "Punishment"),
    "btn.emergency": ("الطوارئ", "Emergency"),
    "btn.admins": ("المشرفين", "Admins"),
    "btn.owners": ("الملاك", "Owners"),
    "btn.channels": ("القنوات", "Channels"),
    "btn.alerts": ("التنبيهات", "Alerts"),
    "btn.advanced": ("إعدادات متقدمة", "Advanced"),
    "btn.stats": ("الإحصائيات", "Statistics"),
    "btn.logs": ("السجلات", "Logs"),
    "btn.backup": ("نسخة احتياطية", "Backup"),
    "btn.lang": ("English", "العربية"),
    "btn.back": ("رجوع", "Back"),
    "btn.close": ("إغلاق", "Close"),
    "btn.all_on": ("تفعيل الكل", "Enable all"),
    "btn.all_off": ("تعطيل الكل", "Disable all"),
    "rules.title": ("<b>قواعد الحماية</b>\nاختر فئة:", "<b>Protection rules</b>\nChoose a category:"),
    "group.title": ("<b>{g}</b>\nاضغط لتفعيل أو تعطيل:", "<b>{g}</b>\nTap to toggle:"),
    "img.title": ("<b>الصور</b>", "<b>Images</b>"),
    "en.title": ("<b>حماية الإنكليزي</b>\nأي حرف لاتيني، حتى المزخرف، يحرّكها.",
                 "<b>English protection</b>\nAny Latin letter, even disguised, triggers it."),
    "en.allowed": ("المسموح لهم: {u}", "Allowed: {u}"),
    "pun.title": ("<b>عقوبة المشرف المعروف</b>\nالمنشور ينحذف دائماً. المنشور بدون توقيع ما ينعرف ناشره، فينحذف بس.",
                  "<b>Punishment for an identified admin</b>\nThe post is always deleted. Unsigned posts "
                  "cannot be attributed, so they are only deleted."),
    "em.title": ("<b>وضع الطوارئ</b>\nالتشغيل يسحب صلاحيات كل المشرفين بتيليجرام (يبقون بالقائمة). "
                 "الإطفاء يرجّع لكل واحد صلاحياته المحفوظة بالضبط.",
                 "<b>Emergency mode</b>\nON strips every admin's real rights (they stay listed). "
                 "OFF restores each admin's saved rights exactly."),
    "em.on": ("شغّال — اضغط للإطفاء", "ON — tap to turn off"),
    "em.off": ("مطفي — اضغط للتشغيل", "OFF — tap to turn on"),
    "em.auto": ("التشغيل التلقائي: {v}", "Auto-trigger: {v}"),
    "em.auto_off": ("معطّل", "disabled"),
    "em.auto_val": ("بعد {t} مخالفات بنفس القناة", "after {t} violations in one channel"),
    "em.report_on": ("وضع الطوارئ <b>شغّال</b>.", "Emergency mode <b>ON</b>."),
    "em.report_off": ("وضع الطوارئ <b>مطفي</b>.", "Emergency mode <b>OFF</b>."),
    "em.none": ("ماكو مشرفين يحتاجون تغيير.", "No admins needed changes."),
    "em.frozen": ("تجمّدوا:", "Frozen:"),
    "em.restored": ("رجعت صلاحياتهم:", "Restored:"),
    "words.title": ("<b>الكلمات المحظورة</b>: {n} كلمة\nكلمة كاملة، بدون فرق بالحروف الكبيرة، ويتجاهل التشكيل والتطويل.",
                    "<b>Forbidden words</b>: {n}\nWhole word, case-insensitive, ignores diacritics/tatweel."),
    "words.enabled": ("الحماية مفعّلة", "Protection enabled"),
    "words.export": ("عرض / تصدير", "List / export"),
    "words.search": ("بحث", "Search"),
    "words.add": ("إضافة", "Add"),
    "words.remove": ("حذف", "Remove"),
    "words.import": ("استيراد (نص أو ملف txt)", "Import (text or .txt)"),
    "words.empty": ("القائمة فارغة.", "The list is empty."),
    "alerts.title": ("<b>التنبيهات</b>", "<b>Alerts</b>"),
    "alerts.mode": ("طريقة الإرسال:", "Delivery:"),
    "alerts.public": ("نشر التنبيهات بالقناة نفسها", "Also post alerts in the channel"),
    "alerts.chat": ("محادثة التنبيهات: {v}", "Alert chat: {v}"),
    "alerts.private": ("الخاص فقط", "private DMs"),
    "alerts.template": ("قالب التنبيه", "Alert template"),
    "alerts.reset": ("استرجاع القالب الافتراضي", "Reset template"),
    "alerts.digest_delay": ("مدة التجميع: {n} ثانية", "Digest window: {n}s"),
    "adv.title": ("<b>إعدادات متقدمة</b>", "<b>Advanced</b>"),
    "adv.flood": ("حدود النشر السريع: {v}", "Flood limits: {v}"),
    "adv.dup": ("التكرار: {r} مرات خلال {w} ث", "Duplicates: {r}× in {w}s"),
    "adv.mentions": ("حد التاكات: {n}", "Mentions limit: {n}"),
    "adv.hashtags": ("حد الهاشتاكات: {n}", "Hashtags limit: {n}"),
    "adv.maxlen": ("أقصى طول للمنشور: {v}", "Max post length: {v}"),
    "adv.whitelist": ("روابط مسموحة: {n}", "Allowed domains: {n}"),
    "adv.quiet": ("ساعات الهدوء: {v}", "Quiet hours: {v}"),
    "adv.tz": ("فرق التوقيت: UTC{v}", "Timezone: UTC{v}"),
    "adv.emoji": ("حزمة الإيموجي: {v}", "Emoji pack: {v}"),
    "off": ("معطّل", "off"),
    "unlimited": ("بلا حد", "unlimited"),
    "admins.title": ("<b>المشرفين</b>", "<b>Admins</b>"),
    "admins.none": ("ماكو مشرفين بعد. ارفع واحد من الزر أو بـ /promote.",
                    "No admins yet. Promote one below or with /promote."),
    "admins.promote": ("رفع مشرف جديد", "Promote new admin"),
    "admins.by_id": ("إدارة مشرف بالرقم", "Manage admin by ID"),
    "admin.status_frozen": ("مجمّد (الصلاحيات معلّقة وترجع عند فك التجميد)", "FROZEN (restored on unfreeze)"),
    "admin.status_active": ("فعّال", "active"),
    "admin.detail": ("<b>{name}</b> (<code>{id}</code>)\nالحالة: {status}\nالتواقيع: {sigs}\nالحماية: {prot}\n"
                     "اضغط على صلاحية لتغييرها (تتطبق فوراً بكل القنوات إلا إذا مجمّد):",
                     "<b>{name}</b> (<code>{id}</code>)\nStatus: {status}\nSignatures: {sigs}\nProtection: {prot}\n"
                     "Tap a right to toggle it (applied in every channel unless frozen):"),
    "admin.freeze": ("تجميد", "Freeze"),
    "admin.unfreeze": ("فك التجميد", "Unfreeze"),
    "admin.demote": ("تنزيل", "Demote"),
    "admin.signature": ("تعيين التوقيع", "Set signature"),
    "admin.exempt_on": ("معفى من الحماية (يحتاج توقيع موثّق)", "Exempt (requires verified signature)"),
    "admin.exempt_off": ("خاضع للحماية", "Protected"),
    "owners.title": ("<b>الملاك</b>\nالمالك الأساسي من إعدادات Railway ولا يُحذف. الملاك المضافين عندهم كل "
                     "الصلاحيات ما عدا إدارة الملاك.",
                     "<b>Owners</b>\nPrimary owners come from Railway settings and cannot be removed. Added "
                     "owners have every power except managing owners."),
    "owners.primary": ("أساسي", "primary"),
    "owners.add": ("إضافة مالك", "Add owner"),
    "owners.removed": ("انشال من الملاك.", "Removed from owners."),
    "channels.title": ("<b>القنوات المحمية</b>\nالبوت يقبل القناة بس إذا اللي ضافه مالك.",
                       "<b>Protected channels</b>\nA channel is accepted only when an owner adds the bot."),
    "channels.none": ("ماكو قنوات. ضيف البوت كمشرف بقناتك.", "No channels. Add the bot as admin to your channel."),
    "channels.remove": ("إزالة {c}", "Remove {c}"),
    "stats.title": ("<b>الإحصائيات</b>", "<b>Statistics</b>"),
    "stats.deleted": ("المنشورات المحذوفة", "Deleted posts"),
    "stats.links": ("روابط وأرقام", "links/phones"),
    "stats.words": ("كلمات محظورة وكسرات", "forbidden words / kasra"),
    "stats.english": ("إنكليزي", "English"),
    "stats.media": ("وسائط", "media"),
    "stats.quotes": ("اقتباسات وردود", "quotes/replies"),
    "stats.flood": ("نشر سريع وتكرار", "flood/duplicates"),
    "stats.edits": ("تعديلات ممنوعة", "edits blocked"),
    "stats.service": ("رسائل خدمة", "service messages"),
    "stats.emergencies": ("مرات الطوارئ", "Emergencies"),
    "stats.top": ("أكثر مخالف: {who} ({n})", "Top offender: {who} ({n})"),
    "stats.per_channel": ("حسب القناة:", "Per channel:"),
    "logs.none": ("ماكو مخالفات بعد.", "No violations yet."),
    "logs.title": ("<b>آخر المخالفات</b>", "<b>Recent violations</b>"),
    "audit.none": ("ماكو إجراءات بعد.", "No admin actions yet."),
    "audit.title": ("<b>سجل الإجراءات</b>", "<b>Audit log</b>"),
    "backup.caption": ("نسخة احتياطية كاملة. للاسترجاع: ارسل الملف ورد عليه بـ /restore",
                       "Full backup. To restore: send the file and reply to it with /restore"),
    "backup.restored": ("تم الاسترجاع: {a} مشرف، {w} كلمة، {o} مالك.", "Restored: {a} admins, {w} words, {o} owners."),
    "backup.bad": ("الملف مو نسخة احتياطية صالحة.", "Not a valid backup file."),
    # --------------------------------------------------------- messages
    "deny.private": ("هذا البوت خاص بالملاك والمشرفين.", "This bot is private to its owners and admins."),
    "deny.owner": ("للملاك فقط.", "Owners only."),
    "deny.primary": ("للمالك الأساسي فقط.", "Primary owner only."),
    "deny.staff": ("للملاك والمشرفين فقط.", "Owners and admins only."),
    "no_channels": ("ماكو قنوات محمية. ضيف البوت كمشرف بقناتك (لازم إنت تضيفه).",
                    "No protected channels. Add the bot as admin to your channel (you must add it yourself)."),
    "saved": ("تم الحفظ.", "Saved."),
    "invalid": ("قيمة غير صالحة، ما تغيّر شي.", "Invalid value, nothing changed."),
    "cancelled": ("تم الإلغاء.", "Cancelled."),
    "cancel_hint": ("/cancel للإلغاء", "/cancel to abort"),
    "nothing_cancel": ("ماكو شي ينلغي.", "Nothing to cancel."),
    "working": ("جاري التنفيذ…", "Working…"),
    "refused": ("تيليجرام رفض: {r}", "Telegram refused: {r}"),
    "start": ("البوت شغّال. التنبيهات توصلك هنا.\n/panel للوحة التحكم، /help للمساعدة.",
              "Channel Guard is running. Alerts reach you here.\n/panel for the control panel, /help for help."),
    "lang.set": ("صارت اللغة عربي.", "Language set to English."),
    "channel.added": ("صرت أحمي <b>{t}</b> (<code>{id}</code>).", "Now protecting <b>{t}</b> (<code>{id}</code>)."),
    "channel.rejected": ("شخص مو مالك (<code>{u}</code>) حاول يضيفني لـ <b>{t}</b>. طلعت منها.",
                         "A non-owner (<code>{u}</code>) tried to add me to <b>{t}</b>. I left."),
    "channel.lost": ("فقدت صلاحيات بـ <b>{t}</b>: {r}. الحماية متوقفة جزئياً.",
                     "I lost rights in <b>{t}</b>: {r}. Protection is degraded."),
    "channel.removed": ("انشلت من <b>{t}</b>.", "I was removed from <b>{t}</b>."),
    "alert.title": ("تنبيه أمني", "Security alert"),
    "alert.body": ("المخالفة: {violation}\nالقناة: {channel}\nالناشر: {name}\nالرقم: {user_id}\nالوقت: {time}\n"
                   "الإجراء: {punishment}\n\nالمحتوى:\n{original}",
                   "Violation: {violation}\nChannel: {channel}\nAuthor: {name}\nID: {user_id}\nTime: {time}\n"
                   "Action: {punishment}\n\nContent:\n{original}"),
    "alert.digest": ("<b>ملخّص: {n} مخالفة</b>", "<b>Digest: {n} violations</b>"),
    "alert.high": ("أولوية عالية", "HIGH PRIORITY"),
    "alert.unknown_sig": ("منشور بتوقيع <b>{sig}</b> خالف قاعدة، وتيليجرام ما يكشف صاحبه. البوت ما خمّن: شغّل الطوارئ "
                          "وجمّد كل المشرفين. اربط التوقيع بـ <code>/setsignature رقم {sig}</code> وبعدين طفّي الطوارئ.",
                          "A post signed <b>{sig}</b> broke a rule and Telegram does not reveal its author. The bot "
                          "did not guess: emergency is ON and all admins are frozen. Map the signature with "
                          "<code>/setsignature id {sig}</code>, then turn emergency off."),
    "alert.spoof": ("التوقيع <b>{sig}</b> يطابق أكثر من مشرف (انتحال محتمل). تم التعامل وياه كمجهول.",
                    "Signature <b>{sig}</b> matches more than one admin (possible impersonation). Treated as unknown."),
    "alert.raid": ("تم كشف <b>منشور كسرة</b> بـ {c}. بالقناة ما ينشر غير المشرفين، يعني حساب مشرف مخترق. "
                   "انحذف المنشور وتشغّل وضع الطوارئ وتجمّد كل المشرفين. غيّروا كلمات السر وفعّلوا التحقق بخطوتين "
                   "قبل ما تطفّي الطوارئ.",
                   "A <b>raid post</b> was detected in {c}. Only admins can post in a channel, so an admin account is "
                   "compromised. The post was deleted, emergency mode is ON and every admin is frozen. Change "
                   "passwords and enable two-step verification before turning emergency off."),
    "alert.auto_em": ("{n} مخالفات بـ {c} وصلت حد الطوارئ التلقائي. كل المشرفين مجمّدين.",
                      "{n} violations in {c} reached the auto-emergency threshold. All admins are frozen."),
    "act.deleted": ("حُذف", "Deleted"),
    "act.delete_failed": ("فشل الحذف (البوت يحتاج صلاحية الحذف)", "Delete FAILED (bot needs Delete messages)"),
    "act.stripped": ("سُحبت صلاحيات المشرف", "admin rights stripped"),
    "act.demoted": ("نُزّل المشرف", "admin demoted"),
    "act.em_on": ("تشغيل الطوارئ، {n} مشرف تجمّد", "EMERGENCY ON, {n} admin(s) frozen"),
    "act.sweep": ("تجميد {n} مشرف إضافي", "emergency sweep froze {n}"),
    "unsigned": ("القناة (بدون توقيع)", "Channel (unsigned)"),
    "test.clean": ("ما يخالف أي قاعدة.", "Breaks no rule."),
    "test.hit": ("راح ينحذف: <b>{v}</b>", "Would be deleted: <b>{v}</b>"),
    "test.usage": ("رد على رسالة بـ /test أو اكتب <code>/test النص</code>", "Reply to a message with /test or send <code>/test text</code>"),
    "prompt.words_add": ("ارسل الكلمات: كل وحدة بسطر أو بينهم فاصلة.", "Send words: one per line or comma-separated."),
    "prompt.words_remove": ("ارسل الكلمات اللي تريد تحذفها.", "Send words to remove."),
    "prompt.words_search": ("ارسل كلمة البحث.", "Send a search term."),
    "prompt.words_import": ("الصق القائمة أو ارسل ملف txt.", "Paste the list or send a .txt file."),
    "prompt.english_users": ("ارسل أرقام المسموح لهم (بينهم فاصلة) أو <code>clear</code>.",
                             "Send allowed user IDs (comma-separated) or <code>clear</code>."),
    "prompt.emergency_trigger_count": ("عدد المخالفات بنفس القناة اللي تشغّل الطوارئ (0 = أبداً):",
                                       "Violations in one channel that auto-enable emergency (0 = never):"),
    "prompt.flood": ("حدود النشر السريع بصيغة عدد:ثواني، مثل <code>5:5,8:10</code> أو <code>off</code>.",
                     "Flood limits as count:seconds, e.g. <code>5:5,8:10</code> or <code>off</code>."),
    "prompt.duplicate": ("التكرار بصيغة مرات:ثواني، مثل <code>3:60</code>.", "Duplicates as repeats:seconds, e.g. <code>3:60</code>."),
    "prompt.mention_threshold": ("عدد التاكات بالمنشور اللي يعتبر سبام:", "Mentions per post counted as spam:"),
    "prompt.hashtag_threshold": ("عدد الهاشتاكات اللي يعتبر سبام:", "Hashtags per post counted as spam:"),
    "prompt.max_length": ("أقصى عدد أحرف للمنشور (0 = بلا حد):", "Max characters per post (0 = unlimited):"),
    "prompt.link_whitelist": ("الدومينات المسموحة، بينهم فاصلة، مثل <code>youtube.com, t.me/mychannel</code> أو <code>clear</code>.",
                              "Allowed domains, comma-separated, e.g. <code>youtube.com, t.me/mychannel</code> or <code>clear</code>."),
    "prompt.quiet_hours": ("ساعات الهدوء بصيغة من-إلى (0-23)، مثل <code>23-7</code>، أو <code>off</code>.",
                           "Quiet hours as from-to (0-23), e.g. <code>23-7</code>, or <code>off</code>."),
    "prompt.utc_offset": ("فرق التوقيت عن UTC، مثل <code>3</code> لبغداد.", "UTC offset, e.g. <code>3</code> for Baghdad."),
    "prompt.alert_chat": ("رقم المحادثة للتنبيهات (رقم سالب) أو <code>off</code>.", "Alert chat ID (negative) or <code>off</code>."),
    "prompt.alert_template": ("ارسل القالب. المتغيرات:\n<code>{violation} {channel} {name} {user_id} {time} {punishment} {original}</code>",
                              "Send the template. Placeholders:\n<code>{violation} {channel} {name} {user_id} {time} {punishment} {original}</code>"),
    "prompt.alert_digest_seconds": ("مدة تجميع التنبيهات بالثواني (2-60):", "Digest window in seconds (2-60):"),
    "prompt.emoji_set": ("اسم حزمة الإيموجي المخصص (من رابط t.me/addemoji/NAME) أو <code>off</code>.",
                         "Custom emoji pack name (from t.me/addemoji/NAME) or <code>off</code>."),
    "prompt.promote": ("ارسل رقم المستخدم (لازم يكون مشترك بالقناة).", "Send the user ID (must be subscribed)."),
    "prompt.admin_id": ("ارسل رقم المشرف.", "Send the admin's user ID."),
    "prompt.owner_add": ("ارسل رقم المستخدم اللي تريده مالك.", "Send the user ID to make an owner."),
    "prompt.sig": ("ارسل التوقيع بالضبط مثل ما يطلع تحت منشوراته.", "Send the exact signature shown under their posts."),
}

HELP = (
    """<b>Channel Guard</b>
كل الإدارة تصير هنا بالخاص.

<b>للجميع (ملاك ومشرفين)</b>
/stats الإحصائيات · /logs السجلات · /check فحص صلاحيات البوت · /lang تبديل اللغة

<b>للملاك</b>
/panel لوحة التحكم الكاملة
/test فحص نص: أي قاعدة يخالف
/emergency تشغيل وإطفاء الطوارئ
/promote <code>رقم</code> · /demote <code>رقم</code>
/restrict <code>رقم</code> · /unrestrict <code>رقم</code>
/setright <code>رقم صلاحية on|off</code> · /rights <code>رقم</code>
/setsignature <code>رقم التوقيع</code>
/admins · /channels · /backup · /restore (رد على ملف)

<b>للمالك الأساسي</b>
/addowner <code>رقم</code> · /delowner <code>رقم</code>

<b>ملاحظات</b>
• البوت يعدّل صلاحيات المشرفين اللي هو رفعهم بس.
• المشرفين خاضعين للقواعد، والملاك ما يتعرفون من التوقيع لأن التوقيع مجرد اسم.
• لازم تكتب /start للبوت مرة وحدة حتى توصلك التنبيهات.""",
    """<b>Channel Guard</b>
Everything is managed here, in private.

<b>Everyone (owners and admins)</b>
/stats · /logs · /check bot rights · /lang switch language

<b>Owners</b>
/panel full control panel
/test check which rule a text breaks
/emergency toggle emergency mode
/promote <code>id</code> · /demote <code>id</code>
/restrict <code>id</code> · /unrestrict <code>id</code>
/setright <code>id right on|off</code> · /rights <code>id</code>
/setsignature <code>id signature</code>
/admins · /channels · /backup · /restore (reply to a file)

<b>Primary owner</b>
/addowner <code>id</code> · /delowner <code>id</code>

<b>Notes</b>
• The bot can only change rights of admins it promoted itself.
• Admins are subject to the rules. Owners are never identified by signature (it is just a name).
• Send /start once so alerts can reach you.""",
)


def t(lang: str, key: str, **kw) -> str:
    pair = S.get(key)
    if pair is None:
        return key
    text = pair[1] if lang == "en" else pair[0]
    return text.format(**kw) if kw else text


def help_text(lang: str) -> str:
    return HELP[1] if lang == "en" else HELP[0]
