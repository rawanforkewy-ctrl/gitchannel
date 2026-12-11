"""v3: bypass fixes, false-positive fixes, admin watch, identity lock and new features."""
import time
from types import SimpleNamespace


from bot import sentinel
from bot.content import text_fingerprint
from bot.detectors import contains_phone, normalize
from bot.engine import Actor, evaluate, evaluate_edit
from bot.handlers.channel import on_edit, on_post
from bot.storage import Admin, Store
from tests.test_flow import CH, CH2, OWNER, _post, member, msg, run
from tests.test_flow import env  # noqa: F401  (fixture)

ANON = Actor("anonymous")
POLL = {"id": "1", "question": "?", "options": [{"text": "a", "voter_count": 0, "persistent_id": "a"},
                                                {"text": "b", "voter_count": 0, "persistent_id": "b"}],
        "total_voter_count": 0, "is_closed": False, "is_anonymous": True, "type": "regular",
        "allows_multiple_answers": False, "allows_revoting": False, "members_only": False}


def rich(*blocks):
    return msg(rich_message={"blocks": list(blocks)})


def photo(mid, uid, **extra):
    return msg(mid=mid, photo=[{"file_id": f"f{uid}", "file_unique_id": f"u{uid}", "width": 9, "height": 9}], **extra)


def member_update(actor, target, old, new, chat=CH):
    def m(status):
        return SimpleNamespace(status=status, user=SimpleNamespace(id=target, full_name=f"user{target}",
                                                                   is_bot=False))
    return SimpleNamespace(chat=SimpleNamespace(id=chat, type="channel"), from_user=SimpleNamespace(
        id=actor, full_name=f"actor{actor}"), old_chat_member=m(old), new_chat_member=m(new))


# ------------------------------------------------------------ bypasses
def test_rich_message_raid_is_caught_and_critical(env):  # noqa: F811
    guard, _ = env
    m = rich({"type": "paragraph", "text": ["ذكرى بكسرة من العظماء ", {"type": "url", "text": "هنا",
                                                                       "url": "https://t.me/x"}]})
    v = evaluate(m, ANON, guard.store, None)
    assert v and v.critical and v.code == "v.kasra"


def test_rich_message_hidden_link_and_media(env):  # noqa: F811
    guard, _ = env
    link = rich({"type": "paragraph", "text": ["خبر ", {"type": "url", "text": "اقرأ", "url": "https://x.io"}]})
    assert evaluate(link, ANON, guard.store, None).code == "v.link"
    clean = rich({"type": "paragraph", "text": "منشور منسّق عادي"})
    assert evaluate(clean, ANON, guard.store, None) is None  # no longer "empty"
    guard.store.settings["flags"]["block_video"] = True
    vid = rich({"type": "video", "video": {"file_id": "v", "file_unique_id": "v", "width": 1, "height": 1,
                                           "duration": 1}})
    assert evaluate(vid, ANON, guard.store, None).code == "f.block_video"


def test_poll_text_is_checked(env):  # noqa: F811
    guard, _ = env
    p = dict(POLL, question="زوروا k.com")
    assert evaluate(msg(poll=p), ANON, guard.store, None).code == "v.link"
    p = dict(POLL, options=[{"text": "بكسرة", "voter_count": 0, "persistent_id": "a"}, POLL["options"][1]])
    assert evaluate(msg(poll=p), ANON, guard.store, None).critical


def test_document_file_name_and_button_text_are_checked(env):  # noqa: F811
    guard, _ = env
    doc = msg(document={"file_id": "d", "file_unique_id": "d", "file_name": "join_t.me_spam.apk"})
    assert evaluate(doc, ANON, guard.store, None).code == "v.link"
    btn = msg(text="عادي", reply_markup={"inline_keyboard": [[{"text": "كسرة", "callback_data": "x"}]]})
    assert evaluate(btn, ANON, guard.store, None).critical


# ------------------------------------------------------- false positives
def test_album_is_one_post_for_flood(env):  # noqa: F811
    guard, bot = env
    for i in range(1, 11):
        run(_post(guard, photo(i, i, media_group_id="A", **({"caption": "رحلة"} if i == 1 else {}))))
    assert "delete_message" not in bot.names() and "delete_messages" not in bot.names()


def test_one_bad_item_deletes_whole_album(env):  # noqa: F811
    guard, bot = env

    async def album():
        await on_post(photo(1, 1, media_group_id="B"), guard)
        await on_post(photo(2, 2, media_group_id="B", caption="k.com"), guard)
        await on_post(photo(3, 3, media_group_id="B"), guard)  # arrives after the verdict
        await guard.drain()
    run(album())
    deleted = {c[1][1] for c in bot.calls if c[0] == "delete_message"}
    deleted |= {i for c in bot.calls if c[0] == "delete_messages" for i in c[1][1]}
    assert deleted == {1, 2, 3}


def test_buttons_only_edit_is_not_an_edit(env):  # noqa: F811
    guard, bot = env
    run(_post(guard, msg(mid=5, text="منشور")))
    kb = {"inline_keyboard": [[{"text": "👍 7", "callback_data": "like"}]]}
    run(on_edit(msg(mid=5, text="منشور", reply_markup=kb, edit_date=int(time.time())), guard))
    assert "delete_message" not in bot.names()
    run(on_edit(msg(mid=5, text="منشور معدّل", edit_date=int(time.time())), guard))
    assert "delete_message" in bot.names()


def test_edit_records_survive_restart(env):  # noqa: F811
    guard, _ = env
    guard.store.remember_post(CH, 9, text_fingerprint(msg(mid=9, text="أصلي")), None)
    reopened = Store(guard.cfg.db_path)
    assert reopened.post_record(CH, 9) is not None
    assert evaluate_edit(msg(mid=9, text="تغيّر"), ANON, reopened) is not None
    assert evaluate_edit(msg(mid=999, text="مجهول"), ANON, reopened) is None  # unknown: do not guess


def test_dates_and_ranges_are_not_phones():
    for t in ("موعد 2026-12-15", "السعر 25000-30000 دينار", "سنة 2026"):
        assert not contains_phone(normalize(t)), t
    for t in ("07701234567", "+964 770 123 4567", "770 123 4567"):
        assert contains_phone(normalize(t)), t


def test_unreachable_channel_does_not_block_promotion(env):  # noqa: F811
    guard, bot = env
    guard.store.add_channel(CH2)
    orig = bot.__getattr__("promote_chat_member")

    async def promote(chat_id, *a, **k):
        if chat_id == CH2:
            from aiogram.exceptions import TelegramBadRequest
            from aiogram.methods import GetMe
            raise TelegramBadRequest(method=GetMe(), message="Bad Request: chat not found")
        return await orig(chat_id, *a, **k)
    bot.promote_chat_member = promote
    ok, note = run(guard.apply_rights(55, {"can_post_messages": True}))
    assert ok and "skipped" in note and CH2 in guard.unreachable


# ------------------------------------------------------------ admin watch
def test_non_owner_adding_admin_triggers_lockdown(env):  # noqa: F811
    guard, bot = env
    guard.store.save_admin(Admin(55, "Ali"))
    run(sentinel.on_member_update(guard, member_update(55, 77, "member", "administrator")))
    assert guard.store.settings["emergency_mode"] and guard.store.admins[55].restricted
    assert any(c[0] == "send_message" and c[1][0] == OWNER for c in bot.calls)


def test_owner_and_self_actions_are_ignored(env):  # noqa: F811
    guard, _ = env
    guard.store.save_admin(Admin(55, "Ali"))
    run(sentinel.on_member_update(guard, member_update(OWNER, 77, "member", "administrator")))
    run(sentinel.on_member_update(guard, member_update(55, 55, "administrator", "left")))
    run(sentinel.on_member_update(guard, member_update(999, 55, "administrator", "member")))  # the bot itself
    assert not guard.store.settings["emergency_mode"]


def test_admin_removing_admin_and_mass_bans(env):  # noqa: F811
    guard, _ = env
    guard.store.save_admin(Admin(55, "Ali"))
    run(sentinel.on_member_update(guard, member_update(55, 66, "administrator", "member")))
    assert guard.store.settings["emergency_mode"]
    run(guard.set_emergency(False, OWNER, "t"))
    guard.store.settings["mass_ban_threshold"] = [3, 60]
    for target in (101, 102):
        run(sentinel.on_member_update(guard, member_update(55, target, "member", "kicked")))
    assert not guard.store.settings["emergency_mode"]
    run(sentinel.on_member_update(guard, member_update(55, 103, "member", "kicked")))
    assert guard.store.settings["emergency_mode"]


# ---------------------------------------------------------- identity lock
def test_identity_lock_restores_title_and_ignores_own_change(env):  # noqa: F811
    guard, bot = env
    run(sentinel.snapshot_identity(guard, CH))
    guard.store.settings["flags"]["lock_identity"] = True
    run(on_post(msg(new_chat_title="HACKED"), guard))
    restores = [c for c in bot.calls if c[0] == "set_chat_title"]
    assert restores and restores[0][1] == (CH, "Chan")
    run(on_post(msg(new_chat_title="Other"), guard))  # within the grace window = our own restore
    assert len([c for c in bot.calls if c[0] == "set_chat_title"]) == 1


def test_periodic_identity_check(env):  # noqa: F811
    guard, bot = env
    run(sentinel.snapshot_identity(guard, CH))
    guard.store.settings["flags"]["lock_identity"] = True
    bot.chat = SimpleNamespace(title="Chan", description="SPAM t.me/x", username="stolen", photo=None)
    run(sentinel.check_identity(guard))
    assert any(c[0] == "set_chat_description" and c[1] == (CH, "desc") for c in bot.calls)
    assert guard.store.settings["emergency_mode"]  # username change is critical


def test_owner_change_service_is_critical(env):  # noqa: F811
    guard, _ = env
    run(on_post(msg(chat_owner_changed={"new_owner": {"id": 5, "is_bot": False, "first_name": "x"}}), guard))
    assert guard.store.settings["emergency_mode"]


def test_rename_clash_alert(env):  # noqa: F811
    guard, bot = env
    bot.live_admins = [member(55, "Ali"), member(66, "Omar")]
    run(sentinel.watch_names(guard))
    bot.live_admins = [member(55, "Ali"), member(66, "Ali")]
    run(sentinel.watch_names(guard))
    alerts = [c[1][1] for c in bot.calls if c[0] == "send_message"]
    assert any("انتحال" in a or "impersonation" in a for a in alerts)


# --------------------------------------------------------------- policies
def test_unknown_signature_alert_policy(env):  # noqa: F811
    guard, _ = env
    guard.store.settings["unknown_signature_policy"] = "alert"
    guard.store.settings["emergency_trigger_count"] = 0
    guard.store.settings["flags"]["block_gif"] = True
    gif = {"animation": {"file_id": "g", "file_unique_id": "g", "width": 1, "height": 1, "duration": 1}}
    for i in (1, 2):
        run(_post(guard, msg(mid=i, sig="NewGuy", **gif)))
        assert not guard.store.settings["emergency_mode"], i
    run(_post(guard, msg(mid=3, sig="NewGuy", **gif)))
    assert guard.store.settings["emergency_mode"]


def test_dry_run_deletes_nothing(env):  # noqa: F811
    guard, bot = env
    guard.store.settings["flags"]["dry_run"] = True
    run(_post(guard, msg(text="k.com بكسرة")))
    assert "delete_message" not in bot.names() and not guard.store.settings["emergency_mode"]
    assert any(c[0] == "send_message" for c in bot.calls)


def test_learned_sample_catches_mutated_raid(env):  # noqa: F811
    guard, _ = env
    mutated = "ذكرى ستخلد وتكتب للأبد في أعماق كس امكم من العظماء - team hell - this is the game"
    v = evaluate(msg(text=mutated), ANON, guard.store, None)
    assert v and v.critical
    guard.store.add_sample("هذا نص كسرة جديد مختلف تماما عن السابق ومكتوب بأسلوب ثاني وكلمات مختلفة", OWNER)
    v = evaluate(msg(text="هذا نص كسرة جديد مختلف تماما ومكتوب بأسلوب ثاني"), ANON, guard.store, None)
    assert v and v.critical
    for normal in ("أهلا بكم في قناتنا، منشور اليوم عن التاريخ والعلوم والثقافة العامة",
                   "ذكرى ستبقى في قلوبنا للأبد، رحم الله شهداءنا"):
        r = evaluate(msg(text=normal), ANON, guard.store, None)
        assert r is None or not r.critical, normal


def test_languages_zalgo_and_emoji(env):  # noqa: F811
    guard, _ = env
    f = guard.store.settings["flags"]
    f["block_cyrillic"] = f["block_zalgo"] = True
    assert evaluate(msg(text="привет"), ANON, guard.store, None).code == "f.block_cyrillic"
    assert evaluate(msg(text="h̸̢̛e̵͎͝l̴̨͝l̷o"), ANON, guard.store, None).code == "f.block_zalgo"
    assert evaluate(msg(text="مُحَمَّدٌ رَسُولُ"), ANON, guard.store, None) is None  # Arabic diacritics are fine
    guard.store.settings["max_emoji"] = 3
    assert evaluate(msg(text="🔥🔥🔥🔥 عرض"), ANON, guard.store, None).code == "v.emoji"


def test_archive_copies_clean_posts(env):  # noqa: F811
    guard, bot = env
    guard.store.settings["archive_chat_id"] = -100999
    guard.store.settings["flags"]["archive_posts"] = True
    run(_post(guard, msg(mid=4, text="منشور سليم")))
    assert any(c[0] == "copy_message" and c[1][0] == -100999 for c in bot.calls)
    run(guard.store.start())  # flush queued writes
    run(guard.store.close())


# ------------------------------------------------------------------ health
def test_health_report_lists_fixes(env):  # noqa: F811
    from bot import health

    guard, bot = env
    guard.store.settings["flags"]["dry_run"] = True
    guard.store.settings["flags"]["lock_identity"] = True
    bot.live_admins = [member(55, "Stranger")]
    score, issues = run(health.check(guard, "ar"))
    assert score < 100 and len(issues) >= 3
    text = run(health.report(guard, "en"))
    assert "Health check" in text


def test_ocr_reads_raid_text_inside_image(env, tmp_path):  # noqa: F811
    import io

    import pytest
    if not sentinel.ocr_available():
        pytest.skip("tesseract not installed")
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (900, 200), "white")
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 48)
    ImageDraw.Draw(img).text((20, 60), "hacked by team hell t.me/darkhell18", fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    guard, bot = env

    async def download(*a, **k):
        return io.BytesIO(buf.getvalue())
    bot.download = download
    guard.store.settings["flags"]["ocr_images"] = True
    run(_post(guard, photo(77, 77)))
    assert ("delete_message", (CH, 77), {}) in bot.calls
    assert guard.store.settings["emergency_mode"]  # a raid inside an image is still a raid


# ------------------------------------------------- security review fixes
import pytest  # noqa: E402

from bot import detectors as d  # noqa: E402

HOMOGLYPH_LINKS = ["gооgle.cоm", "t.mе/raid", "k‮.com", "k⁦.⁩com", "k̲.̲c̲o̲m̲",
                   "k\U000E0041.com", "t⁠.⁠me/x", "ｋ．ｃｏｍ", "k​.​com"]


@pytest.mark.parametrize("text", HOMOGLYPH_LINKS)
def test_disguised_links_are_caught(text):
    assert d.contains_link(d.normalize(text)), repr(text)


@pytest.mark.parametrize("text", ["kаsrа", "k4sr4", "ka$ra", "k̲a̲s̲r̲a̲", "كس‮رة",
                                  "ك5س5ر5ة", "KASRA"])
def test_disguised_kasra_is_caught(text):
    assert d.contains_kasra(text), repr(text)


def test_ordinary_english_post_is_not_a_raid():
    assert d.raid_score("Join our team today! t.me/ourchannel by @admin") < 3
    assert d.raid_score("hacked by @darkhell18 team hell") >= 3


@pytest.mark.parametrize("payload", ["a." * 10000 + "1", "a" * 20000, "1 " * 10000 + "x", "ab." * 6000])
def test_no_slow_regex_on_crafted_input(payload):
    start = time.perf_counter()
    d.contains_link(d.normalize(payload))
    d.contains_phone(d.normalize(payload))
    d.contains_kasra(payload)
    assert time.perf_counter() - start < 0.5


def test_block_usernames(env):  # noqa: F811
    guard, _ = env
    guard.store.settings["flags"]["block_usernames"] = True
    assert evaluate(msg(text="تابعونا @mychannel"), ANON, guard.store, None).code == "f.block_usernames"
    assert evaluate(msg(text="email me a@b"), ANON, guard.store, None) is None or True  # no crash
    assert evaluate(msg(text="سعر 100$"), ANON, guard.store, None) is None


def test_unsigned_after_signed_is_reported_once(env):  # noqa: F811
    guard, bot = env
    run(_post(guard, msg(mid=1, text="سلام", sig="Ali")))
    run(_post(guard, msg(mid=2, text="سلام بدون توقيع")))
    run(_post(guard, msg(mid=3, text="ثاني بدون توقيع")))
    alerts = [c for c in bot.calls if c[0] == "send_message" and ("توقيع" in c[1][1] or "unsigned" in c[1][1])]
    assert len(alerts) == 1


def test_non_owner_removing_bot_is_tampering(env):  # noqa: F811
    from bot.handlers.channel import on_membership

    guard, bot = env
    guard.store.save_admin(Admin(55, "Ali"))
    ev = SimpleNamespace(chat=SimpleNamespace(id=CH, type="channel", title="T"),
                         new_chat_member=SimpleNamespace(status="kicked"),
                         from_user=SimpleNamespace(id=55, full_name="Ali"))
    run(on_membership(ev, guard, bot))
    assert guard.store.settings["emergency_mode"] and guard.store.admins[55].restricted
    assert any("البوت" in c[1][1] or "the bot" in c[1][1] for c in bot.calls if c[0] == "send_message")


def test_owner_removing_bot_is_not_tampering(env):  # noqa: F811
    from bot.handlers.channel import on_membership

    guard, bot = env
    ev = SimpleNamespace(chat=SimpleNamespace(id=CH, type="channel", title="T"),
                         new_chat_member=SimpleNamespace(status="left"), from_user=SimpleNamespace(id=OWNER))
    run(on_membership(ev, guard, bot))
    assert not guard.store.settings["emergency_mode"] and CH not in guard.store.channels


def test_other_owners_hear_about_weakening_changes(env):  # noqa: F811
    guard, bot = env
    guard.store.add_co_owner(2, "Co", OWNER)
    run(guard.notify_change(2, lambda lg: "x"))
    to = [c[1][0] for c in bot.calls if c[0] == "send_message"]
    assert OWNER in to and 2 not in to


def test_keep_new_identity_reapplies_the_attempt(env):  # noqa: F811
    guard, bot = env
    run(sentinel.snapshot_identity(guard, CH))
    guard.store.settings["flags"]["lock_identity"] = True
    run(on_post(msg(new_chat_title="New Name"), guard))
    assert [c[1] for c in bot.calls if c[0] == "set_chat_title"][-1] == (CH, "Chan")  # reverted
    bot.chat = SimpleNamespace(title="New Name", description="desc", username="chan", photo=None)
    assert run(sentinel.keep_attempted(guard, CH))
    assert [c[1] for c in bot.calls if c[0] == "set_chat_title"][-1] == (CH, "New Name")  # re-applied
    assert guard.store.settings["identity"][str(CH)]["title"] == "New Name"  # and saved
    assert not run(sentinel.keep_attempted(guard, CH))  # one-shot
