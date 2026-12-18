# -*- coding: utf-8 -*-
"""旧导演角色库 → 风格档案 的幂等合并迁移。

角色库（director_characters）保留原样以兼容 /direct <角色名> 与 /char；
迁移只是把每个角色转成一条风格档案（导演字段 + 音色 + 可选锁定模式），
通过 source_character_id 去重，重复点击不会产生重复档案。
"""

from __future__ import annotations



def _list_characters(plugin) -> list[dict]:
    store = getattr(plugin, "director_characters", None)
    if store is not None:
        try:
            return list(store.list_all())
        except Exception:
            pass
    from .director_characters import parse_characters_payload

    return parse_characters_payload(plugin.config.director_characters)


def character_migration_status(plugin) -> dict:
    entries = _list_characters(plugin)
    migrated = {
        str(p.get("source_character_id", "") or "").strip()
        for p in plugin.config.voice_profiles
        if str(p.get("source_character_id", "") or "").strip()
    }
    pending = sum(
        1
        for e in entries
        if str(e.get("id", "") or "").strip() not in migrated
    )
    return {"total": len(entries), "pending": pending}


def _build_profile(entry: dict, pid: str) -> dict:
    return {
        "id": pid,
        "name": str(entry.get("name") or pid).strip()[:50],
        "voice": str(entry.get("voice") or "").strip()[:64],
        "tts_mode": str(entry.get("tts_mode") or "").strip()[:16],
        "director_character": str(entry.get("character") or "").strip()[:200],
        "director_scene": str(entry.get("scene") or "").strip()[:200],
        "director_guidance": str(entry.get("baseline_guidance") or "").strip()[:400],
        "director_style_words": list(entry.get("style_words") or [])[:8],
        "source_character_id": str(entry.get("id") or "").strip()[:40],
        "notes": str(entry.get("note") or "由旧角色库迁移").strip()[:500],
    }


def migrate_characters_to_voice_profiles(plugin) -> dict:
    """把旧角色库条目迁移为风格档案；返回 created / skipped / total。"""
    config = plugin.config
    entries = _list_characters(plugin)
    profiles = config.voice_profiles
    migrated = {
        str(p.get("source_character_id", "") or "").strip()
        for p in profiles
        if str(p.get("source_character_id", "") or "").strip()
    }
    used_ids = {
        str(p.get("id", "") or "").strip() for p in profiles
    } | {
        str(p.get("name", "") or "").strip() for p in profiles
    }
    created = 0
    skipped = 0
    for entry in entries:
        cid = str(entry.get("id", "") or "").strip()
        if not cid or cid in migrated:
            skipped += 1
            continue
        pid = f"char_{cid}"
        n = 2
        while pid in used_ids:
            pid = f"char_{cid}_{n}"
            n += 1
        profile = _build_profile(entry, pid)
        if config.upsert_voice_profile(profile):
            created += 1
            used_ids.add(pid)
            migrated.add(cid)
        else:
            skipped += 1
    return {
        "created": created,
        "skipped": skipped,
        "total": len(entries),
    }
