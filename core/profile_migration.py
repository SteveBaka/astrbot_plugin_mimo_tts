# -*- coding: utf-8 -*-
"""旧版自定义音色与风格池 → 风格档案（Voice Profile）一键迁移。

迁移保证：
1. 幂等且不覆盖用户已有档案里的手写内容（同名/已绑定档案仅补齐空字段）；
2. 保留 `_data_dir/clone/` 参考音频与 `_data_dir/avatars/` 头像原文件不动；
3. 将旧注册表与旧风格池归档备份到 `*.migrated.json` 后再清空，便于追溯。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .constants import MIMO_VOICE_LIST
from .voice_profile import normalize_voice_profile

_PRESET_IDS = {v["id"] for v in MIMO_VOICE_LIST}


def _safe_profile_id(raw: str, used: set[str]) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_\-\u4e00-\u9fff]", "_", str(raw or "").strip())
    cleaned = cleaned.strip("_")[:48] or "legacy_profile"
    if cleaned not in used:
        used.add(cleaned)
        return cleaned
    idx = 2
    while f"{cleaned}_{idx}" in used:
        idx += 1
    candidate = f"{cleaned}_{idx}"
    used.add(candidate)
    return candidate


def _ensure_mode(modes: list[str], mode: str) -> list[str]:
    # modes 为空代表不限制，仅在已显式限制模式时才补入新模式
    if not modes or mode in modes:
        return list(modes)
    return [*modes, mode]


def inspect_legacy_voices(plugin: Any) -> dict:
    """检测是否存在尚未迁移的旧版自定义音色、风格池或旧会话引用。"""
    vm = getattr(plugin, "_voice_manager", None)
    registered = vm.list_voices() if vm is not None else []
    clone_pool = list(getattr(plugin.config, "clone_style_pool", None) or [])
    design_pool = list(getattr(plugin.config, "design_style_pool", None) or [])

    items: list[dict] = []
    registered_ids: set[str] = set()
    clone_count = 0
    design_count = 0

    for v in registered:
        vid = str(v.get("voice_id", "") or "").strip()
        if not vid:
            continue
        registered_ids.add(vid)
        model = str(v.get("model", "voiceclone") or "voiceclone").lower()
        vtype = "design" if model == "voicedesign" else "clone"
        if vtype == "design":
            design_count += 1
            pool_entry = plugin.config.get_design_pool_entry(vid) or {}
            summary = str(
                pool_entry.get("description", "") or v.get("description", "") or ""
            ).strip()
            has_audio = False
        else:
            clone_count += 1
            pool_entry = plugin.config.get_clone_pool_entry(vid) or {}
            summary = str(
                pool_entry.get("style", "") or v.get("style_prompt", "") or ""
            ).strip()
            has_audio = bool(vm.get_clone_audio_path(vid)) if vm is not None else False
        avatar = str(v.get("avatar", "") or "").strip()
        items.append(
            {
                "id": vid,
                "name": str(v.get("name", "") or vid),
                "type": vtype,
                "has_audio": has_audio,
                "has_avatar": bool(avatar and Path(avatar).exists()),
                "summary": summary[:120],
            }
        )

    pool_only_count = 0
    for entry in clone_pool:
        name = str(entry.get("name", "") or "").strip()
        if not name or name in registered_ids:
            continue
        if str(entry.get("style", "") or "").strip() or str(
            entry.get("audio_tags", "") or ""
        ).strip():
            pool_only_count += 1
            items.append(
                {
                    "id": name,
                    "name": name,
                    "type": "clone",
                    "has_audio": False,
                    "has_avatar": False,
                    "summary": str(entry.get("style", "") or "").strip()[:120],
                }
            )
    for entry in design_pool:
        name = str(entry.get("name", "") or "").strip()
        if not name or name in registered_ids:
            continue
        if str(entry.get("description", "") or "").strip():
            pool_only_count += 1
            items.append(
                {
                    "id": name,
                    "name": name,
                    "type": "design",
                    "has_audio": False,
                    "has_avatar": False,
                    "summary": str(entry.get("description", "") or "").strip()[:120],
                }
            )

    session_count = 0
    user_state = getattr(plugin, "user_state", None)
    user_settings = getattr(user_state, "user_settings", None) or {}
    for uset in user_settings.values():
        if not isinstance(uset, dict):
            continue
        voice = str(uset.get("voice", "") or "").strip()
        if voice and voice in registered_ids and not str(uset.get("profile_id", "") or "").strip():
            session_count += 1

    needed = (clone_count + design_count + pool_only_count) > 0
    return {
        "needed": needed,
        "clone_count": clone_count,
        "design_count": design_count,
        "pool_only_count": pool_only_count,
        "session_count": session_count,
        "items": items,
    }


def _find_merge_target(profiles: list[dict], vid: str) -> dict | None:
    for p in profiles:
        if str(p.get("voice", "") or "").strip() == vid:
            return p
    for p in profiles:
        if str(p.get("id", "") or "").strip() == vid:
            return p
    return None


def migrate_legacy_to_profiles(plugin: Any) -> dict:
    """将旧版自定义音色与风格池迁移为风格档案，备份并清理旧数据。"""
    vm = getattr(plugin, "_voice_manager", None)
    registered = vm.list_voices() if vm is not None else []
    clone_pool = list(getattr(plugin.config, "clone_style_pool", None) or [])
    design_pool = list(getattr(plugin.config, "design_style_pool", None) or [])

    if not registered and not clone_pool and not design_pool:
        return {
            "status": "ok",
            "created": 0,
            "merged": 0,
            "sessions_updated": 0,
            "backup_files": [],
        }

    profiles = [dict(p) for p in plugin.config.voice_profiles]
    used_ids = {str(p.get("id", "") or "") for p in profiles if p.get("id")}
    voice_to_profile: dict[str, str] = {}
    registered_ids: set[str] = set()
    created = 0
    merged = 0

    for v in registered:
        vid = str(v.get("voice_id", "") or "").strip()
        if not vid:
            continue
        registered_ids.add(vid)
        model = str(v.get("model", "voiceclone") or "voiceclone").lower()
        is_design = model == "voicedesign"
        avatar = str(v.get("avatar", "") or "").strip()

        if is_design:
            pool_entry = plugin.config.get_design_pool_entry(vid) or {}
            desc = str(
                pool_entry.get("description", "") or v.get("description", "") or ""
            ).strip()
            audio_path = ""
            clone_style = ""
            clone_tags = ""
        else:
            pool_entry = plugin.config.get_clone_pool_entry(vid) or {}
            desc = ""
            audio_path = str(vm.get_clone_audio_path(vid) or "").strip() if vm else ""
            clone_style = str(
                pool_entry.get("style", "") or v.get("style_prompt", "") or ""
            ).strip()
            clone_tags = str(
                pool_entry.get("audio_tags", "") or v.get("audio_tags", "") or ""
            ).strip()

        target = _find_merge_target(profiles, vid)
        if target is not None:
            if avatar and not str(target.get("avatar", "") or "").strip():
                target["avatar"] = avatar
            if is_design:
                if desc and not str(target.get("design_description", "") or "").strip():
                    target["design_description"] = desc
                target["modes"] = _ensure_mode(list(target.get("modes") or []), "design")
            else:
                if audio_path and not str(target.get("clone_audio_path", "") or "").strip():
                    target["clone_audio_path"] = audio_path
                if clone_style and not str(target.get("clone_style_prompt", "") or "").strip():
                    target["clone_style_prompt"] = clone_style
                if clone_tags and not str(target.get("clone_audio_tags", "") or "").strip():
                    target["clone_audio_tags"] = clone_tags
                target["modes"] = _ensure_mode(list(target.get("modes") or []), "clone")
            # 旧自定义音色 ID 不属于内置预置音色，迁移后清空避免默认模式误传
            if str(target.get("voice", "") or "").strip() == vid and vid not in _PRESET_IDS:
                target["voice"] = ""
            voice_to_profile[vid] = str(target["id"])
            merged += 1
            continue

        pid = _safe_profile_id(vid, used_ids)
        raw_entry: dict[str, Any] = {
            "id": pid,
            "name": str(v.get("name", "") or vid).strip()[:50],
            "avatar": avatar,
            "modes": ["design"] if is_design else ["clone"],
            "notes": "由旧版设计音色迁移" if is_design else "由旧版克隆音色迁移",
        }
        if is_design:
            raw_entry["design_description"] = desc
        else:
            raw_entry["clone_audio_path"] = audio_path
            raw_entry["clone_style_prompt"] = clone_style
            raw_entry["clone_audio_tags"] = clone_tags
        normalized = normalize_voice_profile(raw_entry)
        if normalized is not None:
            profiles.append(normalized)
            voice_to_profile[vid] = normalized["id"]
            created += 1

    # 迁移风格池中尚未注册但有内容的孤立条目
    for entry in clone_pool:
        name = str(entry.get("name", "") or "").strip()
        if not name or name in registered_ids:
            continue
        style = str(entry.get("style", "") or "").strip()
        tags = str(entry.get("audio_tags", "") or "").strip()
        if not style and not tags:
            continue
        target = _find_merge_target(profiles, name)
        if target is not None:
            if style and not str(target.get("clone_style_prompt", "") or "").strip():
                target["clone_style_prompt"] = style
            if tags and not str(target.get("clone_audio_tags", "") or "").strip():
                target["clone_audio_tags"] = tags
            merged += 1
        else:
            pid = _safe_profile_id(name, used_ids)
            normalized = normalize_voice_profile(
                {
                    "id": pid,
                    "name": name[:50],
                    "modes": ["clone"],
                    "clone_style_prompt": style,
                    "clone_audio_tags": tags,
                    "notes": "由旧版克隆风格池迁移",
                }
            )
            if normalized is not None:
                profiles.append(normalized)
                created += 1

    for entry in design_pool:
        name = str(entry.get("name", "") or "").strip()
        if not name or name in registered_ids:
            continue
        desc = str(entry.get("description", "") or "").strip()
        if not desc:
            continue
        target = _find_merge_target(profiles, name)
        if target is not None:
            if not str(target.get("design_description", "") or "").strip():
                target["design_description"] = desc
            merged += 1
        else:
            pid = _safe_profile_id(name, used_ids)
            normalized = normalize_voice_profile(
                {
                    "id": pid,
                    "name": name[:50],
                    "modes": ["design"],
                    "design_description": desc,
                    "notes": "由旧版设计风格池迁移",
                }
            )
            if normalized is not None:
                profiles.append(normalized)
                created += 1

    # 统一归一化并写入风格档案数据文件
    final_profiles = [
        p for p in (normalize_voice_profile(item) for item in profiles) if p is not None
    ]
    replace_profiles = getattr(plugin.config, "replace_voice_profiles", None)
    if callable(replace_profiles):
        if not replace_profiles(final_profiles):
            err = ""
            error_getter = getattr(plugin.config, "profile_store_error", None)
            if callable(error_getter):
                err = error_getter("voice")
            return {
                "status": "error",
                "error": f"无法写入风格档案数据文件{('：' + err) if err else ''}",
                "created": 0,
                "merged": 0,
                "sessions_updated": 0,
                "backup_files": [],
            }
    else:
        plugin.config.set(
            "voice_profiles", json.dumps(final_profiles, ensure_ascii=False, indent=2)
        )

    # 更新引用旧音色的会话
    sessions_updated = 0
    user_state = getattr(plugin, "user_state", None)
    user_settings = getattr(user_state, "user_settings", None) or {}
    default_voice = str(getattr(plugin.config, "default_voice", "") or "mimo_default")
    for uset in user_settings.values():
        if not isinstance(uset, dict):
            continue
        voice = str(uset.get("voice", "") or "").strip()
        if voice and voice in voice_to_profile:
            changed = False
            if not str(uset.get("profile_id", "") or "").strip():
                uset["profile_id"] = voice_to_profile[voice]
                changed = True
            if voice not in _PRESET_IDS:
                uset["voice"] = default_voice
                changed = True
            if changed:
                sessions_updated += 1
    if sessions_updated and user_state is not None:
        user_state.persist()

    # 备份旧注册表与风格池，再清空旧数据（物理音频/头像文件保留原位）
    backup_files: list[str] = []
    data_dir = Path(getattr(plugin, "_data_dir", Path(".")))
    backup_dir = data_dir / "voice"
    backup_dir.mkdir(parents=True, exist_ok=True)

    if vm is not None and registered:
        reg_backup = backup_dir / "voice_registry.migrated.json"
        reg_snapshot = {
            str(v.get("voice_id", "")): v for v in registered if v.get("voice_id")
        }
        reg_backup.write_text(
            json.dumps(reg_snapshot, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        backup_files.append(str(reg_backup))
        vm.clear_registry()

    if clone_pool or design_pool:
        pool_backup = backup_dir / "legacy_style_pools.migrated.json"
        pool_backup.write_text(
            json.dumps(
                {
                    "clone_style_pool": clone_pool,
                    "design_style_pool": design_pool,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        backup_files.append(str(pool_backup))
        plugin.config.set_clone_style_pool([])
        plugin.config.set_design_style_pool([])

    if str(getattr(plugin.config, "clone_voice_id", "") or "").strip() in registered_ids:
        plugin.config.set("clone_voice_id", "")
    if str(getattr(plugin.config, "design_voice_id", "") or "").strip() in registered_ids:
        plugin.config.set("design_voice_id", "")

    # 清理已废弃的配置组，避免迁移后磁盘仍留孤儿旧字段
    raw_cfg = getattr(plugin.config, "_cfg", None)
    if isinstance(raw_cfg, dict):
        removed = False
        api_sec = raw_cfg.get("api_settings")
        for legacy_sec, mkey in (
            ("clone_settings", "clone_model"),
            ("design_settings", "design_model"),
        ):
            sec = raw_cfg.pop(legacy_sec, None)
            if isinstance(sec, dict):
                if isinstance(api_sec, dict) and mkey in sec and mkey not in api_sec:
                    api_sec[mkey] = sec[mkey]
                removed = True
        if removed:
            plugin.config.refresh()
            plugin.config.save()

    return {
        "status": "ok",
        "created": created,
        "merged": merged,
        "sessions_updated": sessions_updated,
        "backup_files": backup_files,
    }
