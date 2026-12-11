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
    "start": ("◈ <b>Channel Guard</b> شغّال ويحمي قنواتك.\nالتنبيهات توصلك هنا. ابدأ من الأزرار:",
              "◈ <b>Channel Guard</b> is running and protecting your channels.\nAlerts reach you here. Start below:"),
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
    'g.languages': ('اللغات والنصوص الغريبة', 'Languages & odd text'),
    'f.anti_similar': ('كشف الكسرات المشابهة لعينات محفوظة', 'Match learned raid samples'),
    'f.block_rich_message': ('الرسائل المنسّقة (Rich)', 'Rich messages'),
    'f.block_cyrillic': ('الحروف الروسية (سيريلية)', 'Cyrillic script'),
    'f.block_cjk': ('الصينية واليابانية والكورية', 'Chinese / Japanese / Korean'),
    'f.block_hebrew': ('العبرية', 'Hebrew'),
    'f.block_indic': ('الهندية وأخواتها', 'Indic scripts'),
    'f.block_zalgo': ('النص المشوّه (Zalgo)', 'Zalgo / garbled text'),
    'f.watch_admins': ('مراقبة إضافة وإزالة المشرفين', 'Watch admin changes'),
    'f.watch_mass_bans': ('كشف الحظر الجماعي للمشتركين', 'Detect mass bans'),
    'f.watch_renames': ('كشف تغيير أسماء المشرفين', 'Watch admin renames'),
    'f.lock_identity': ('قفل اسم وصورة ووصف القناة', 'Lock channel name, photo, description'),
    'f.identity_emergency': ('الطوارئ عند محاولة تغيير الهوية', 'Emergency on identity change'),
    'f.dry_run': ('وضع التجربة (يبلّغ بدون حذف)', 'Dry run (report, never delete)'),
    'f.daily_report': ('تقرير يومي', 'Daily report'),
    'f.archive_posts': ('أرشفة كل منشور', 'Archive every post'),
    'f.ocr_images': ('قراءة النص داخل الصور والفيديو والملصقات (OCR)', 'Read text in pictures, videos & stickers (OCR)'),
    'v.similar': ('يشبه كسرة محفوظة', 'Similar to a learned raid'),
    'v.emoji': ('إيموجي أكثر من الحد', 'Too many emoji'),
    'act.dry_run': ('وضع التجربة: ما انحذف شي', 'DRY RUN: nothing was deleted'),
    'alert.unknown_sig_soft': ('توقيع غير مربوط <b>{sig}</b> خالف قاعدة (مرة {n} خلال ساعة). انحذف المنشور. اربطه بـ <code>/setsignature رقم {sig}</code>. بالمرة الثالثة تتشغّل الطوارئ.', 'Unmapped signature <b>{sig}</b> broke a rule (hit {n} this hour). The post was deleted. Map it with <code>/setsignature id {sig}</code>. A 3rd hit triggers emergency.'),
    'channel.unreachable': ('ما أگدر أوصل لهالقنوات: {c}\nالبوت مو موجود بيها أو انشال. ضيفه كمشرف، أو شيلها من /panel ← الأمان ← القنوات.', 'I cannot reach these channels: {c}\nThe bot is not in them or was removed. Add it as admin, or remove them in /panel → Security → Channels.'),
    'watch.admin_added': ('بـ <b>{c}</b>: <b>{who}</b> (<code>{id}</code>) أضاف مشرف جديد <b>{target}</b> (<code>{tid}</code>) بدون إذن مالك. حساب المشرف غالباً مخترق.\nتجميد الفاعل: {r}\nإلغاء المشرف الجديد: {u}\nالطوارئ شغّالة.', 'In <b>{c}</b>: <b>{who}</b> (<code>{id}</code>) added a new admin <b>{target}</b> (<code>{tid}</code>) without an owner. The account is likely compromised.\nFreeze actor: {r}\nUndo new admin: {u}\nEmergency is ON.'),
    'watch.admin_removed': ('بـ <b>{c}</b>: <b>{who}</b> (<code>{id}</code>) شال المشرف <b>{target}</b> (<code>{tid}</code>) بدون إذن مالك.\nتجميد الفاعل: {r}\nالطوارئ شغّالة. رجّع المشرف يدوياً إذا كان شيله غلط.', 'In <b>{c}</b>: <b>{who}</b> (<code>{id}</code>) removed admin <b>{target}</b> (<code>{tid}</code>) without an owner.\nFreeze actor: {r}\nEmergency is ON. Re-add the admin manually if this was wrong.'),
    'watch.admin_changed': ('بـ <b>{c}</b>: <b>{who}</b> (<code>{id}</code>) غيّر صلاحيات <b>{target}</b> (<code>{tid}</code>) بدون إذن مالك.\nتجميد الفاعل: {r}\nالطوارئ شغّالة.', 'In <b>{c}</b>: <b>{who}</b> (<code>{id}</code>) changed the rights of <b>{target}</b> (<code>{tid}</code>) without an owner.\nFreeze actor: {r}\nEmergency is ON.'),
    'watch.mass_bans': ('بـ <b>{c}</b>: <b>{who}</b> (<code>{id}</code>) حظر {n} مشتركين خلال {s} ثانية.\nتجميد الفاعل: {r}\nالطوارئ شغّالة.', 'In <b>{c}</b>: <b>{who}</b> (<code>{id}</code>) banned {n} subscribers within {s}s.\nFreeze actor: {r}\nEmergency is ON.'),
    'watch.owner_changed': ('ملكية <b>{c}</b> انتقلت إلى <b>{who}</b> (<code>{id}</code>). إذا ما إنت اللي نقلتها، تواصل مع دعم تيليجرام فوراً. الطوارئ شغّالة.', 'Ownership of <b>{c}</b> moved to <b>{who}</b> (<code>{id}</code>). If you did not do this, contact Telegram support now. Emergency is ON.'),
    'watch.chat_owner_changed': ('تيليجرام أبلغ إن مالك <b>{c}</b> تغيّر. الطوارئ شغّالة.', 'Telegram reports the owner of <b>{c}</b> changed. Emergency is ON.'),
    'watch.chat_owner_left': ('تيليجرام أبلغ إن مالك <b>{c}</b> غادر القناة. الطوارئ شغّالة.', 'Telegram reports the owner of <b>{c}</b> left. Emergency is ON.'),
    'watch.rename': ('بـ <b>{c}</b>: المشرف <code>{id}</code> غيّر اسمه من <b>{old}</b> إلى <b>{new}</b>.', 'In <b>{c}</b>: admin <code>{id}</code> renamed from <b>{old}</b> to <b>{new}</b>.'),
    'watch.rename_clash': ('بـ <b>{c}</b>: المشرف <code>{id}</code> غيّر اسمه من <b>{old}</b> إلى <b>{new}</b>، وهذا الاسم صار يطابق مشرف ثاني. محاولة انتحال محتملة. منشوراته الموقّعة راح تنعامل كمجهولة.', 'In <b>{c}</b>: admin <code>{id}</code> renamed from <b>{old}</b> to <b>{new}</b>, which now matches another admin. Possible impersonation; their signed posts will be treated as unknown.'),
    'identity.reverted': ('محاولة تغيير {w} بـ <b>{c}</b>. البوت رجّعه. إذا إنت اللي غيّرته، احفظ الهوية الجديدة من /panel ← الأمان ← المراقبة والهوية.', 'Someone changed the {w} of <b>{c}</b>; the bot restored it. If it was you, save the new identity in /panel → Security → Watch & identity.'),
    'identity.username': ('معرّف <b>{c}</b> تغيّر من @{old} إلى @{new}. البوت ما يگدر يرجّعه، فرجّعه إنت بسرعة قبل ما أحد ياخذ المعرّف القديم.', 'The username of <b>{c}</b> changed from @{old} to @{new}. Bots cannot restore usernames: restore it yourself before someone takes the old one.'),
    'identity.failed': ('فشل استرجاع {w}: {r}. تأكد إن البوت عنده صلاحية تغيير معلومات القناة.', 'Restoring the {w} failed: {r}. Make sure the bot has Change channel info.'),
    'identity.saved': ('انحفظت هوية {n} قناة (الاسم، الصورة، الوصف، المعرّف).', 'Saved the identity of {n} channel(s) (name, photo, description, username).'),
    'identity.none': ('ما محفوظة بعد', 'not saved yet'),
    'report.title': ('التقرير اليومي', 'Daily report'),
    'report.total': ('مخالفات آخر 24 ساعة: <b>{n}</b>', 'Violations in the last 24h: <b>{n}</b>'),
    'report.ok': ('الحالة: كلشي سليم.', 'Status: all good.'),
    'report.attention': ('الحالة: أكو شي يحتاج انتباه، افتح /health', 'Status: needs attention, open /health'),
    'hub.protection': ('الحماية', 'Protection'),
    'hub.security': ('الأمان', 'Security'),
    'hub.system': ('النظام', 'System'),
    'hub.protection_title': ('<b>الحماية</b>\nشنو ينحذف من المنشورات:', '<b>Protection</b>\nWhat gets deleted:'),
    'hub.security_title': ('<b>الأمان</b>\nحماية القناة من الاختراق:', '<b>Security</b>\nTakeover defences:'),
    'hub.system_title': ('<b>النظام</b>\nالتنبيهات والإعدادات والبيانات:', '<b>System</b>\nAlerts, settings and data:'),
    'btn.watch': ('المراقبة والهوية', 'Watch & identity'),
    'btn.samples': ('عينات الكسرات', 'Raid samples'),
    'btn.publish': ('النشر الآمن', 'Safe publishing'),
    'btn.health': ('فحص الصحة', 'Health check'),
    'btn.quick_em': ('طوارئ', 'Emergency'),
    'dash.title': ('<b>Channel Guard</b> · لوحة التحكم', '<b>Channel Guard</b> · Control panel'),
    'dash.channels': ('القنوات', 'Channels'),
    'dash.rules': ('القواعد المفعّلة', 'Active rules'),
    'dash.emergency': ('الطوارئ', 'Emergency'),
    'dash.health': ('صحة النظام', 'System health'),
    'dash.on': ('شغّال', 'ON'),
    'dash.off': ('مطفي', 'off'),
    'dash.dry': ('وضع التجربة شغّال: البوت ما يحذف شي', 'Dry run is ON: nothing is deleted'),
    'dash.need': ('{n} تحتاج انتباه', '{n} need attention'),
    'watch.title': ('<b>المراقبة والهوية</b>\nتيليجرام يگول للبوت <b>منو</b> أضاف أو شال مشرف أو حظر مشتركين، فيكشف الحساب المخترق حتى لو ما نشر شي.\n\nالهوية المحفوظة: {snap}', '<b>Watch & identity</b>\nTelegram tells the bot <b>who</b> adds or removes admins or bans subscribers, so a compromised account is caught even before it posts.\n\nSaved identity: {snap}'),
    'watch.save': ('حفظ الهوية الحالية', 'Save current identity'),
    'watch.bans': ('حد الحظر الجماعي: {n} خلال {s} ث', 'Mass-ban limit: {n} in {s}s'),
    'samples.title': ('<b>عينات الكسرات</b>: {n}\nأي منشور يشبه عينة محفوظة (حتى لو تغيّرت بعض كلماته) ينعامل ككسرة ويشغّل الطوارئ.\nأضف عينة: ارسل أو حوّل منشور الكسرة للبوت، ورد عليه بـ /learn', '<b>Raid samples</b>: {n}\nA post similar to a saved sample (even with words changed) is treated as a raid and triggers emergency.\nAdd one: send or forward the raid post to the bot and reply to it with /learn'),
    'samples.clear': ('حذف كل العينات', 'Delete all samples'),
    'samples.threshold': ('درجة التشابه: {n}%', 'Similarity threshold: {n}%'),
    'samples.added': ('انحفظت العينة. صار عندك {n} عينة.', 'Sample saved. You now have {n}.'),
    'samples.exists': ('هذي العينة محفوظة من قبل، أو النص قصير.', 'Already saved, or the text is too short.'),
    'samples.usage': ('رد بـ /learn على منشور كسرة (ارسله أو حوّله للبوت أول).', 'Reply /learn to a raid post (send or forward it to the bot first).'),
    'sig.title': ('سياسة التوقيع المجهول', 'Unknown-signature policy'),
    'sig.emergency': ('الطوارئ فوراً', 'Emergency immediately'),
    'sig.alert': ('حذف + تنبيه، والطوارئ بالمرة الثالثة', 'Delete + alert, emergency on 3rd hit'),
    'adv.emoji_max': ('أقصى إيموجي بالمنشور: {v}', 'Max emoji per post: {v}'),
    'adv.report_hour': ('وقت التقرير اليومي: {v}:00', 'Daily report hour: {v}:00'),
    'adv.archive': ('قناة الأرشيف: {v}', 'Archive channel: {v}'),
    'adv.ocr_missing': ('OCR غير متوفر بهذا السيرفر', 'OCR not available on this server'),
    'prompt.mass_ban_threshold': ('حد الحظر الجماعي بصيغة عدد:ثواني، مثل <code>5:60</code>.', 'Mass-ban limit as count:seconds, e.g. <code>5:60</code>.'),
    'prompt.similarity_threshold': ('درجة التشابه بالمئة (40-95):', 'Similarity threshold in percent (40-95):'),
    'prompt.max_emoji': ('أقصى عدد إيموجي بالمنشور (0 = بلا حد):', 'Max emoji per post (0 = unlimited):'),
    'prompt.daily_report_hour': ('ساعة التقرير اليومي (0-23) بتوقيتك:', 'Daily report hour (0-23), your time:'),
    'prompt.archive_chat_id': ('رقم قناة الأرشيف الخاصة (رقم سالب، والبوت مشرف بيها)، أو <code>off</code>.', 'Private archive channel ID (negative, bot must be admin there), or <code>off</code>.'),
    'health.title': ('<b>فحص الصحة</b> · {score}/100', '<b>Health check</b> · {score}/100'),
    'health.ok_all': ('كلشي مضبوط. البوت بأقوى حالاته.', 'Everything is set. The bot is at full strength.'),
    'health.unreachable': ('البوت مو موجود بـ <code>{c}</code>. ضيفه كمشرف أو شيل القناة.', 'The bot is not in <code>{c}</code>. Add it as admin or remove the channel.'),
    'health.rights': ('بـ <b>{c}</b> البوت ناقصته: {r}', 'In <b>{c}</b> the bot lacks: {r}'),
    'health.info_right': ('بـ <b>{c}</b> قفل الهوية يحتاج صلاحية «تغيير معلومات القناة».', 'In <b>{c}</b> the identity lock needs «Change channel info».'),
    'health.no_snapshot': ('قفل الهوية مفعّل بس ما محفوظة هوية. اضغط «حفظ الهوية الحالية».', 'Identity lock is on but nothing is saved. Press «Save current identity».'),
    'health.unregistered': ('مشرفين ما رفعهم البوت (ما يگدر يجمّدهم): {u}. نزّلهم وارفعهم من جديد بـ /promote.', 'Admins the bot did not promote (it cannot freeze them): {u}. Demote and re-add them with /promote.'),
    'health.unmapped': ('مشرفين بدون توقيع مربوط: {u}. اربطهم بـ /setsignature.', 'Admins without a mapped signature: {u}. Map them with /setsignature.'),
    'health.emergency': ('وضع الطوارئ شغّال.', 'Emergency mode is ON.'),
    'health.dry': ('وضع التجربة شغّال: البوت ما يحذف المخالفات.', 'Dry run is ON: violations are not deleted.'),
    'health.no_channels': ('ماكو قنوات محمية.', 'No protected channels.'),
    'health.words_empty': ('الكلمات المحظورة مفعّلة بس القائمة فارغة.', 'Forbidden words are on but the list is empty.'),
    'health.watch_off': ('مراقبة المشرفين مطفية.', 'Admin watch is off.'),
    'health.fix': ('الحل', 'Fix'),
    'pub.title': ('<b>النشر الآمن</b>\nإنت تنشر عن طريق البوت: رد بـ /post على أي رسالة هنا، والبوت ينشرها بالقناة. منشورات البوت ما تنفحص، فتگدر تنشر روابط وأي شي.\n\nالمشرفين: نفس الطريقة، بس منشورهم يوصلك للموافقة أول. بعدها تگدر تشيل صلاحية النشر من كل المشرفين، فحتى لو انخترق حساب، ما يگدر ينشر شي.\n\nبانتظار الموافقة: {n}', "<b>Safe publishing</b>\nPublish through the bot: reply /post to any message here and the bot posts it in the channel. The bot's own posts are not checked, so links are fine.\n\nAdmins: same, but their post comes to you for approval first. Then you can remove the posting right from every admin, so even a hacked account cannot post.\n\nPending: {n}"),
    'pub.usage': ('رد بـ /post على الرسالة اللي تريد تنشرها.', 'Reply /post to the message you want to publish.'),
    'pub.pick': ('بأي قناة تريد تنشر؟', 'Publish in which channel?'),
    'pub.done': ('انتشر بـ <b>{c}</b>.', 'Published in <b>{c}</b>.'),
    'pub.failed': ('فشل النشر: {r}', 'Publishing failed: {r}'),
    'pub.sent': ('منشورك وصل للملاك للموافقة.', 'Your post was sent to the owners for approval.'),
    'pub.review': ('<b>منشور للموافقة</b> من <b>{who}</b> (<code>{id}</code>) إلى <b>{c}</b>.{hint}', '<b>Post for approval</b> from <b>{who}</b> (<code>{id}</code>) to <b>{c}</b>.{hint}'),
    'pub.hint': ('\n⚠︎ ينبّه: يخالف قاعدة «{v}».', '\n⚠︎ Note: breaks the rule «{v}».'),
    'pub.approve': ('موافقة ونشر', 'Approve & publish'),
    'pub.reject': ('رفض', 'Reject'),
    'pub.approved': ('تمت الموافقة والنشر.', 'Approved and published.'),
    'pub.rejected': ('انرفض.', 'Rejected.'),
    'pub.gone': ('هذا الطلب انتهى أو انعالج من قبل.', 'This request expired or was already handled.'),
    'pub.your_rejected': ('منشورك انرفض.', 'Your post was rejected.'),
    'pub.your_approved': ('منشورك انتشر.', 'Your post was published.'),
    'repost.done': ('انعاد نشر {n} منشور من الأرشيف.', 'Re-published {n} archived post(s).'),
    'repost.usage': ('/repost <code>عدد</code> يعيد نشر آخر منشورات مؤرشفة (بعد حذف جماعي). يحتاج الأرشيف مفعّل.', '/repost <code>count</code> re-publishes the latest archived posts (after a mass deletion). Needs the archive on.'),
    'f.block_usernames': ('منع المعرّفات (@قناة @بوت)', 'Block @usernames'),
    'watch.unsigned': ('بـ <b>{c}</b> وصل منشور <b>بدون توقيع</b> بعد ما كانت المنشورات موقّعة. ممكن أحد طفّى «توقيع المنشورات» حتى ما ينعرف. إذا ما إنت، شغّل «منع المنشورات بدون توقيع» من قواعد السلوك.', 'In <b>{c}</b> an <b>unsigned</b> post arrived although posts were signed before. Someone may have turned off «Sign messages» to stay anonymous. If it was not you, enable «Block unsigned posts» in the behaviour rules.'),
    'watch.bot_tampered': ('بـ <b>{c}</b>: <b>{who}</b> (<code>{id}</code>) {act} البوت. المالك فقط لازم يسوي هالشي، فغالباً الحساب مخترق.\nتجميد الفاعل: {r}\nالطوارئ شغّالة.', 'In <b>{c}</b>: <b>{who}</b> (<code>{id}</code>) {act} the bot. Only an owner should do this, so the account is likely compromised.\nFreeze actor: {r}\nEmergency is ON.'),
    'act.bot_removed': ('شال', 'removed'),
    'act.bot_limited': ('قلّل صلاحيات', 'reduced the rights of'),
    'sens.title': ('تنبيه للملاك', 'Owner notice'),
    'sens.body': ('<b>{who}</b> (<code>{id}</code>) سوّى تغيير يضعّف الحماية: <b>{what}</b>', '<b>{who}</b> (<code>{id}</code>) made a change that weakens protection: <b>{what}</b>'),
    'sens.off': ('أطفأ «{x}»', 'turned off «{x}»'),
    'sens.on': ('شغّل «{x}»', 'turned on «{x}»'),
    'sens.em_off': ('أطفأ وضع الطوارئ', 'turned emergency mode off'),
    'sens.channel_removed': ('شال قناة من الحماية', 'removed a channel from protection'),
    'sens.samples_cleared': ('حذف كل عينات الكسرات', 'deleted all raid samples'),
    'sens.pun_weak': ('غيّر العقوبة إلى «حذف فقط»', 'set punishment to «Delete only»'),
    'sens.sig_weak': ('غيّر سياسة التوقيع المجهول إلى «حذف + تنبيه»', 'set the unknown-signature policy to «Delete + alert»'),
    'sens.restore': ('استرجع نسخة احتياطية', 'restored a backup'),
    'sens.owner_added': ('أضاف مالك جديد <code>{x}</code>', 'added a new owner <code>{x}</code>'),
    'btn.panel_open': ('فتح لوحة التحكم', 'Open control panel'),
    'btn.help': ('المساعدة', 'Help'),
    'identity.keep': ('أنا غيّرتها، احفظ الهوية الجديدة', 'It was me, keep the new identity'),
    'pub.too_many': ('عندك 5 منشورات تنتظر الموافقة. انتظر رد الملاك.', 'You have 5 posts awaiting approval. Wait for the owners.'),
    # ------------------------------------------------- porn / nudity filter
    'f.block_nsfw': ('مانع الإباحي والعري', 'Porn & nudity filter'),
    'f.nsfw_video': ('فحص الفيديو والمتحركات كاملة (6 لقطات)', 'Scan whole videos & GIFs (6 frames)'),
    'f.nsfw_emergency': ('طوارئ فوراً عند إباحي مؤكد (٩٠٪+)', 'Instant emergency on certain porn (90%+)'),
    'v.nsfw': ('محتوى إباحي', 'Porn / nudity'),
    'btn.nsfw': ('مانع الإباحي', 'Porn filter'),
    'nsfw.title': ('<b>مانع الإباحي</b>', '<b>Porn filter</b>'),
    'nsfw.ready': ('الحالة: <b>يعمل</b> · {m}', 'Status: <b>working</b> · {m}'),
    'nsfw.models2': ('نموذجان (كاشف أجزاء الجسم + مصنّف الصورة)', 'two models (body-part detector + picture classifier)'),
    'nsfw.models1': ('نموذج واحد (كاشف أجزاء الجسم)', 'one model (body-part detector)'),
    'nsfw.models0': ('جاهز، يتحمّل عند أول صورة', 'ready, loads on the first picture'),
    'nsfw.missing': ('الحالة: <b>غير متوفر على السيرفر</b> (ثبّت requirements.txt)', 'Status: <b>not available on this server</b> (install requirements.txt)'),
    'nsfw.counts': ('فُحص: <b>{s}</b> منشور · حُذف: <b>{d}</b>', 'Checked: <b>{s}</b> posts · deleted: <b>{d}</b>'),
    'nsfw.marks': ('محفوظ كإباحي: {b} · مسموح بعد تقييمك: {o}', 'Remembered as porn: {b} · allowed by you: {o}'),
    'nsfw.covers': ('يفحص: الصور، الفيديو، المتحركات، الملصقات، الفيديو الدائري، ملفات الصور والفيديو، الصور الحيّة والمدفوعة، صور الرسائل الغنية، والوسائط المقتبسة. الفحص على السيرفر نفسه، ولا تُرسل أي صورة لجهة خارجية.',
                    'Checks: photos, videos, GIFs, stickers, video notes, image/video files, live and paid photos, pictures in rich messages, and quoted media. Runs on the server itself; no picture is sent anywhere.'),
    'nsfw.try': ('للتجربة: أرسل صورة للبوت هنا واكتب معها /scan', 'To try it: send a picture here with the caption /scan'),
    'nsfw.level': ('الحساسية:', 'Sensitivity:'),
    'nl.strict': ('صارم: حتى الإيحائي (سباحة/داخلية)', 'Strict: also suggestive (swim/lingerie)'),
    'nl.balanced': ('متوازن: العري والإباحي (موصى به)', 'Balanced: nudity & porn (recommended)'),
    'nl.relaxed': ('متساهل: الإباحي الصريح فقط', 'Relaxed: explicit porn only'),
    'nsfw.clear_bad': ('مسح المحفوظ كإباحي ({n})', 'Forget remembered porn ({n})'),
    'nsfw.clear_ok': ('مسح المسموح ({n})', 'Forget allowed pictures ({n})'),
    'alert.nsfw': ('نُشر محتوى إباحي مؤكد في «{c}»، وغالباً حساب مشرف مخترق. فُعّل وضع الطوارئ.',
                   'Certain porn was posted in «{c}», most likely from a hijacked admin account. Emergency mode is on.'),
    'sens.nsfw_level': ('خفّض حساسية مانع الإباحي إلى «{x}»', 'lowered the porn filter sensitivity to «{x}»'),
    'sens.observe': ('حوّل «{x}» إلى وضع المراقبة (يبلّغ ولا يحذف)', 'switched «{x}» to observe mode (reports, does not delete)'),
    'stats.nsfw': ('إباحي', 'porn/nudity'),
    'health.nsfw_missing': ('مانع الإباحي مفعّل لكن نماذجه غير متوفرة على السيرفر. أعد النشر من Dockerfile.',
                            'The porn filter is on but its models are missing on the server. Redeploy with the Dockerfile.'),
    'health.nsfw_one_model': ('مانع الإباحي يشتغل بنموذج واحد بس، فالدقة أقل. أعد النشر من Dockerfile حتى ينزل النموذج الثاني.',
                              'The porn filter runs with one model only (less accurate). Redeploy with the Dockerfile to get the second model.'),
    'health.observe': ('{n} قاعدة بوضع المراقبة: تبلّغ ولا تحذف. رجّعها ✅ لما تتأكد من دقتها.',
                       '{n} rule(s) in observe mode: they report but do not delete. Switch them back to ✅ once you trust them.'),
    # ------------------------------------------------- observe mode
    'rules.legend': ('اضغط للتبديل: {on} يحذف ← {eye} مراقبة فقط ← {off} متوقف',
                     'Tap to switch: {on} deletes → {eye} observe only → {off} off'),
    'act.observed': ('وضع المراقبة: ما انحذف شي', 'OBSERVE mode: nothing was deleted'),
    'dash.observe': ('قواعد بوضع المراقبة: <b>{n}</b>', 'Rules in observe mode: <b>{n}</b>'),
    # ------------------------------------------------- feedback buttons
    'fb.good': ('صحيح', 'Correct'),
    'fb.bad': ('خطأ', 'Mistake'),
    'fb.restore': ('أعد نشره بالقناة', 'Repost it to the channel'),
    'fb.saved_good': ('سُجّل: الحذف صحيح', 'Saved: correct deletion'),
    'fb.saved_bad': ('سُجّل كخطأ. يظهر بنسبة الدقة في «الأداء والدقة»', 'Saved as a mistake. It shows in «Speed & accuracy»'),
    'fb.saved_bad_media': ('سُجّل كخطأ، والصورة صارت مسموحة دائماً', 'Saved as a mistake; this picture is now always allowed'),
    'fb.expired': ('انتهت صلاحية هذا الزر', 'This button has expired'),
    'fb.done': ('تم تقييمه من قبل', 'Already rated'),
    'fb.restored': ('أُعيد نشره', 'Reposted'),
    # ------------------------------------------------- speed & accuracy
    'btn.perf': ('الأداء والدقة', 'Speed & accuracy'),
    'btn.refresh': ('تحديث', 'Refresh'),
    'perf.reset': ('تصفير القياسات', 'Reset measurements'),
    'perf.title': ('<b>الأداء والدقة</b>', '<b>Speed & accuracy</b>'),
    'perf.uptime': ('منذ التشغيل: {v} (الوسيط · أسوأ ٥٪)', 'Since start: {v} (median · worst 5%)'),
    'perf.eval': ('فحص النص: <b>{m}</b> · {p}', 'Text check: <b>{m}</b> · {p}'),
    'perf.react': ('من الوصول إلى الحذف: <b>{m}</b> · {p}', 'Arrival to deletion: <b>{m}</b> · {p}'),
    'perf.delete': ('رد تيليجرام على الحذف: <b>{m}</b> · {p}', 'Telegram delete call: <b>{m}</b> · {p}'),
    'perf.lag': ('تأخر وصول المنشور من تيليجرام: <b>{m}</b>', 'Post delivery delay from Telegram: <b>{m}</b>'),
    'perf.nsfw': ('فحص صورة: <b>{m}</b> · تنزيل: {d} · المنشور كامل: {s}', 'Picture check: <b>{m}</b> · download: {d} · whole post: {s}'),
    'perf.ocr': ('قراءة نص الصورة: <b>{m}</b>', 'Reading text in pictures: <b>{m}</b>'),
    'perf.counts': ('صور فُحصت: {n} · من الذاكرة: {c} · تخطّي وقت الهجوم: {k}', 'Pictures checked: {n} · from memory: {c} · skipped during a raid: {k}'),
    'perf.none': ('لا توجد قياسات بعد. تظهر بعد أول المنشورات.', 'No measurements yet. They appear after the first posts.'),
    'perf.acc': ('<b>الدقة حسب تقييماتك</b> ({ok} صحيح / {bad} خطأ):', '<b>Accuracy from your ratings</b> ({ok} correct / {bad} mistake):'),
    'perf.acc_none': ('ما قيّمت أي حذف بعد. اضغط «صحيح» أو «خطأ» تحت التنبيهات حتى تظهر دقة كل قاعدة.',
                      'No deletions rated yet. Tap «Correct» or «Mistake» under alerts to see each rule\'s accuracy.'),
    'perf.hits': ('<b>أكثر القواعد حذفاً منذ التشغيل:</b>', '<b>Busiest rules since start:</b>'),
    'perf.observed': ('بلاغات وضع المراقبة: {n}', 'Observe-mode reports: {n}'),
    # ------------------------------------------------- /scan
    'scan.usage': ('أرسل صورة أو فيديو أو ملصق مع /scan، أو رُد على وسائط بـ /scan', 'Send a picture, video or sticker with /scan, or reply to media with /scan'),
    'scan.none': ('ما لقيت صور أو فيديو بهذي الرسالة', 'No picture or video found in this message'),
    'scan.unavailable': ('مانع الإباحي غير متوفر على هذا السيرفر', 'The porn filter is not available on this server'),
    'scan.title': ('<b>نتيجة الفحص</b> (الحساسية الحالية: {lv})', '<b>Scan result</b> (current sensitivity: {lv})'),
    'scan.item': ('{k}: الخطورة <b>{r}%</b> · {d}', '{k}: risk <b>{r}%</b> · {d}'),
    'scan.parts': ('جزء مكشوف: {p} ({s}%) · إباحي: {x}% · إيحائي: {y}%', 'exposed part: {p} ({s}%) · porn: {x}% · suggestive: {y}%'),
    'scan.delete': ('ينحذف', 'would be deleted'),
    'scan.keep': ('يبقى', 'stays'),
    'scan.levels': ('صارم: {a} · متوازن: {b} · متساهل: {c}', 'strict: {a} · balanced: {b} · relaxed: {c}'),
    'kind.image': ('صورة', 'Picture'),
    'kind.video': ('فيديو', 'Video'),
    'kind.thumb': ('صورة مصغّرة', 'Thumbnail'),
    # ------------------------------------------------- v5: raid fingerprints
    'v.raid_media': ('كسرة معروفة (صورة/فيديو/ملصق مطابق)', 'Known raid media (matching picture/video/sticker)'),
    'samples.learned': ('انحفظت الكسرة: صار عندك {n} نص، و{k} صورة/فيديو جديدة انحفظت بصمتها.',
                        'Raid saved: {n} texts, and {k} new picture/video fingerprint(s).'),
    'samples.media': ('بصمات صور/فيديو/ملصقات كسرات: {n}', 'Raid picture/video/sticker fingerprints: {n}'),
    'samples.clear_media': ('مسح البصمات ({n})', 'Clear fingerprints ({n})'),
    'fb.saved_bad_raid': ('سُجّل كخطأ، وانمسح النص والصور اللي انحفظت من هذا المنشور', 'Saved as a mistake; the text and pictures learned from this post were forgotten'),
    'scan.text': ('نص مقروء: «{x}»', 'Text read: «{x}»'),
    # ------------------------------------------------- v5: live monitor
    'f.live_monitor': ('مراقبة حيّة: تنبيه عند البطء والرفض والأعطال', 'Live monitor: alert on slowness, refusals, crashes'),
    'mon.title': ('<b>مراقبة حيّة</b>', '<b>Live monitor</b>'),
    'mon.slow': ('البوت صار بطيء: الحذف ياخذ {v} (الطبيعي أقل من ثانية).', 'The bot is slow: deleting takes {v} (normally under a second).'),
    'mon.loop': ('المعالج مشغول: تأخير داخلي {v}. غالباً هجوم أو السيرفر ضعيف.', 'The CPU is busy: internal delay {v}. Probably a raid or an undersized server.'),
    'mon.lag': ('المنشورات توصل متأخرة من تيليجرام بحدود {v}. شوف حالة الـ webhook.', 'Posts arrive late from Telegram (about {v}). Check the webhook.'),
    'mon.refused': ('تيليجرام رفض {n} عملية حذف آخر 5 دقايق. آخر سبب: {r}', 'Telegram refused {n} deletions in the last 5 minutes. Last reason: {r}'),
    'mon.worker': ('عامل فحص الوسائط تعطّل وانعاد تشغيله ({n} مرة). السبب: {r}', 'The media worker failed and was restarted ({n} times). Reason: {r}'),
    'mon.worker_down': ('عامل فحص الوسائط ما يرد. فحص الإباحي والنص داخل الصور متوقف.', 'The media worker does not answer. Porn and in-picture text checks are stopped.'),
    'mon.ram': ('الذاكرة قربت تخلص: {u} من {l} ({p}%).', 'Memory is nearly full: {u} of {l} ({p}%).'),
    'mon.queue': ('طابور الحفظ متراكم: {n} عملية تنتظر.', 'The save queue is backed up: {n} writes waiting.'),
    'mon.ok': ('رجع طبيعي: {x}', 'Back to normal: {x}'),
    # ------------------------------------------------- v5: server status
    'btn.status': ('حالة السيرفر', 'Server status'),
    'st.title': ('<b>حالة السيرفر</b> (حيّة)', '<b>Server status</b> (live)'),
    'st.ram': ('الذاكرة: <b>{u}</b> من {l} ({p}%)', 'Memory: <b>{u}</b> of {l} ({p}%)'),
    'st.ram_proc': ('البوت: {b} · عامل الوسائط: {w}', 'Bot: {b} · media worker: {w}'),
    'st.cpu': ('المعالج: <b>{p}%</b> من {n} نواة', 'CPU: <b>{p}%</b> of {n} core(s)'),
    'st.loop': ('تأخير داخلي: {v} · مهام شغالة: {n}', 'Internal delay: {v} · running tasks: {n}'),
    'st.disk': ('القرص: {u} مستخدم من {t} · قاعدة البيانات: {d}', 'Disk: {u} used of {t} · database: {d}'),
    'st.worker': ('عامل الوسائط: {s} · فحوصات: {j} · إعادة تشغيل: {r}', 'Media worker: {s} · jobs: {j} · restarts: {r}'),
    'st.worker_on': ('شغّال', 'running'),
    'st.worker_off': ('ينتظر أول صورة', 'waiting for the first picture'),
    'st.models': ('النماذج: {m}/2 · قراءة النص: {o}', 'Models: {m}/2 · text reading: {o}'),
    'st.queues': ('فحوصات وسائط جارية: {s} · طابور الحفظ: {q} · طلبات تنتظر تيليجرام: {g}', 'Media checks running: {s} · save queue: {q} · requests waiting for Telegram: {g}'),
    'st.telegram': ('رد تيليجرام على الحذف: {v} · حذف ناجح/مرفوض: {ok}/{bad}', 'Telegram delete response: {v} · deletes ok/refused: {ok}/{bad}'),
    'st.uptime': ('شغّال من: {v} · {mode} · Python {py}', 'Up for: {v} · {mode} · Python {py}'),
    'st.alerts': ('آخر تنبيهات المراقبة:', 'Recent monitor alerts:'),
    'mon.l_slow': ('بطء الحذف', 'slow deletions'),
    'mon.l_loop': ('ضغط على المعالج', 'CPU pressure'),
    'mon.l_lag': ('تأخر وصول المنشورات', 'late post delivery'),
    'mon.l_refused': ('رفض الحذف', 'refused deletions'),
    'mon.l_ram': ('الذاكرة', 'memory'),
    'mon.l_queue': ('طابور الحفظ', 'save queue'),
    'mon.l_worker': ('عامل فحص الوسائط', 'media worker'),
    'yes': ('نعم', 'yes'),
    'no': ('لا', 'no'),
}

HELP = (
    """◈ <b>Channel Guard</b> · المساعدة
━━━━━━━━━━━━━━
كل الإدارة هنا بالخاص. أسهل بداية: /panel ثم «فحص الصحة».

<b>⚙︎ التحكم</b>
/panel لوحة التحكم
/health فحص الصحة: نقاط ضعف الحماية وحل كل وحدة
/emergency تشغيل/إطفاء الطوارئ

<b>✎ النشر الآمن</b>
/post رد بيه على أي رسالة هنا حتى تنتشر بالقناة عن طريق البوت
(منشورات المشرفين توصل للملاك للموافقة)

<b>◈ الكسرات</b>
/test فحص نص: أي قاعدة يخالف (بدون حذف)
/learn رد بيه على منشور كسرة حتى يتعلّمه البوت

<b>⑱ مانع الإباحي</b>
/scan أرسل صورة/فيديو/ملصق مع /scan حتى تشوف نسبة الخطورة
تحت كل تنبيه زرين: «صحيح» و«خطأ». «خطأ» يسمح بالصورة دائماً ويعطيك زر إعادة النشر.

<b>◎ وضع المراقبة</b>
أي قاعدة باللوحة: ضغطة ← مراقبة فقط (تبلّغ ولا تحذف)، ضغطة ثانية ← إطفاء.
/perf سرعة البوت ودقة كل قاعدة حسب تقييماتك
/status حالة السيرفر الحيّة (الذاكرة، المعالج، القرص)

<b>♜ المشرفين</b>
/promote <code>رقم</code> · /demote <code>رقم</code>
/restrict <code>رقم</code> · /unrestrict <code>رقم</code>
/setsignature <code>رقم التوقيع</code> · /rights <code>رقم</code>
/admins

<b>⇩ البيانات</b>
/backup · /restore (رد على ملف) · /snapshot حفظ هوية القناة
/repost <code>عدد</code> إعادة نشر من الأرشيف · /channels

<b>♚ المالك الأساسي</b>
/addowner <code>رقم</code> · /delowner <code>رقم</code>

<b>للجميع</b>
/stats · /logs · /check · /lang

<i>البوت يعدّل صلاحيات المشرفين اللي هو رفعهم بس. اكتب /start مرة وحدة حتى توصلك التنبيهات.</i>""",
    """◈ <b>Channel Guard</b> · Help
━━━━━━━━━━━━━━
Everything is managed here, in private. Easiest start: /panel then «Health check».

<b>⚙︎ Control</b>
/panel control panel
/health health check: weak spots and how to fix each
/emergency toggle emergency mode

<b>✎ Safe publishing</b>
/post reply with it to any message here to publish it via the bot
(admins' posts go to the owners for approval)

<b>◈ Raids</b>
/test which rule a text breaks (nothing is deleted)
/learn reply with it to a raid post so the bot learns it

<b>⑱ Porn filter</b>
/scan send a picture/video/sticker with /scan to see its risk score
Every alert has «Correct» and «Mistake» buttons. «Mistake» always allows that picture and offers to repost it.

<b>◎ Observe mode</b>
Any rule in the panel: one tap → observe only (reports, never deletes), another tap → off.
/perf bot speed and each rule's accuracy from your ratings
/status live server status (memory, CPU, disk)

<b>♜ Admins</b>
/promote <code>id</code> · /demote <code>id</code>
/restrict <code>id</code> · /unrestrict <code>id</code>
/setsignature <code>id signature</code> · /rights <code>id</code>
/admins

<b>⇩ Data</b>
/backup · /restore (reply to a file) · /snapshot save channel identity
/repost <code>count</code> re-publish from the archive · /channels

<b>♚ Primary owner</b>
/addowner <code>id</code> · /delowner <code>id</code>

<b>Everyone</b>
/stats · /logs · /check · /lang

<i>The bot can only change rights of admins it promoted. Send /start once so alerts reach you.</i>""",
)


def t(lang: str, key: str, **kw) -> str:
    pair = S.get(key)
    if pair is None:
        return key
    text = pair[1] if lang == "en" else pair[0]
    return text.format(**kw) if kw else text


def help_text(lang: str) -> str:
    return HELP[1] if lang == "en" else HELP[0]
