"""Health check: a score out of 100 and, for every problem, how to fix it.

It looks at what actually weakens protection: channels the bot cannot
reach, missing rights, admins the bot cannot freeze (promoted by someone
else), admins whose posts cannot be attributed, an identity lock with
nothing saved, dry-run left on, and so on.
"""
from __future__ import annotations

import html

from .constants import OPTIONAL_BOT_RIGHTS
from .i18n import t
from .icons import ic


async def check(guard, lang: str) -> tuple[int, list[tuple[int, str]]]:
    """Returns (score, [(penalty, message)])."""
    st, s = guard.store, guard.store.settings
    f = s["flags"]
    issues: list[tuple[int, str]] = []
    if not guard.channel_ids:
        return 0, [(100, t(lang, "health.no_channels"))]

    mapped = set(st.signatures.values())
    for c in guard.channel_ids:
        if c in guard.unreachable:
            issues.append((30, t(lang, "health.unreachable", c=c)))
            continue
        title = html.escape(await guard.title(c))
        rights = await guard.bot_rights(c, force=True)
        missing = [r for r, ok in rights.items() if not ok]
        if missing:
            issues.append((25, t(lang, "health.rights", c=title, r=", ".join(missing))))
        if f["lock_identity"]:
            extra = await guard.optional_rights(c)
            if not extra.get("can_change_info"):
                issues.append((10, t(lang, "health.info_right", c=title)))
        live = await guard._channel_admins(c) or []
        me = guard._me_id
        humans = [mem for mem in live if not getattr(mem.user, "is_bot", False) and getattr(mem, "status", "") != "creator"
                  and not guard.is_owner(mem.user.id) and mem.user.id != me]
        unregistered = [mem for mem in humans if mem.user.id not in st.admins]
        if unregistered:
            names = ", ".join(html.escape(mem.user.full_name) for mem in unregistered[:6])
            issues.append((15, t(lang, "health.unregistered", u=names)))
        unmapped = [mem for mem in humans if mem.user.id in st.admins and mem.user.id not in mapped]
        if unmapped:
            names = ", ".join(html.escape(mem.user.full_name) for mem in unmapped[:6])
            issues.append((5, t(lang, "health.unmapped", u=names)))

    if f["lock_identity"] and not s["identity"]:
        issues.append((10, t(lang, "health.no_snapshot")))
    if s["emergency_mode"]:
        issues.append((10, t(lang, "health.emergency")))
    if f["dry_run"]:
        issues.append((20, t(lang, "health.dry")))
    from . import nsfw

    if f["block_nsfw"] and not nsfw.engine.available():
        issues.append((10, t(lang, "health.nsfw_missing")))
    elif f["block_nsfw"] and nsfw._classifier_path() is None:
        issues.append((3, t(lang, "health.nsfw_one_model")))
    observed = [k for k in s["observe"] if f.get(k)]
    if observed:
        issues.append((min(15, 3 * len(observed)), t(lang, "health.observe", n=len(observed))))
    if s["forbidden_words_enabled"] and not st.words:
        issues.append((3, t(lang, "health.words_empty")))
    if not f["watch_admins"]:
        issues.append((10, t(lang, "health.watch_off")))
    score = max(0, 100 - sum(p for p, _ in issues))
    return score, issues


async def report(guard, lang: str) -> str:
    score, issues = await check(guard, lang)
    bar = "█" * (score // 10) + "░" * (10 - score // 10)
    lines = [f"{ic('shield')} {t(lang, 'health.title', score=score)}", f"<code>{bar}</code>", ""]
    if not issues:
        lines.append(f"{ic('ok')} {t(lang, 'health.ok_all')}")
    for penalty, msg in sorted(issues, key=lambda x: -x[0]):
        lines.append(f"{ic('fail' if penalty >= 20 else 'warn')} {msg}")
    return "\n".join(lines)


async def score(guard) -> int:
    return (await check(guard, "en"))[0]


__all__ = ["check", "report", "score", "OPTIONAL_BOT_RIGHTS"]
