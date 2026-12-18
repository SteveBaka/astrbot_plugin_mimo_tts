# -*- coding: utf-8 -*-
"""场景风格档案库（Scene Profile）：可复用的导演场景资产。

与风格档案（Voice Profile）解耦：风格档案管音色与朗读风格，场景档案管
「角色 / 场景 / 指导」三维表演语境。风格档案可引用一个场景档案作为默认
导演场景；会话导演层（pending/sticky）优先于档案层。
"""

from __future__ import annotations

import json
import re
from typing import Any, Optional

from .director_package import ScenePackage, sanitize_package

_ID_MAX = 40
_WORD_SPLIT_RE = re.compile(r"[\s,，、/|]+")


def normalize_style_words(raw: Any, limit: int = 8) -> list[str]:
    if isinstance(raw, str):
        items = [w.strip() for w in _WORD_SPLIT_RE.split(raw) if w.strip()]
    elif isinstance(raw, (list, tuple)):
        items = [str(w).strip() for w in raw if str(w or "").strip()]
    else:
        items = []
    return items[:limit]


def normalize_scene_profile(entry: Any) -> Optional[dict]:
    """归一化单条场景档案；缺少 id/name 或没有任何表演内容时返回 None。"""
    if not isinstance(entry, dict):
        return None
    sid = str(entry.get("id", "") or "").strip()[:_ID_MAX]
    name = str(entry.get("name", "") or "").strip()[:50]
    if not sid or not name:
        return None
    character = str(entry.get("character", "") or "").strip()[:200]
    scene = str(entry.get("scene", "") or "").strip()[:200]
    guidance = str(entry.get("guidance", "") or "").strip()[:400]
    words = normalize_style_words(entry.get("style_words"), 8)
    if not (character or scene or guidance or words):
        return None
    return {
        "id": sid,
        "name": name,
        "character": character,
        "scene": scene,
        "guidance": guidance,
        "style_words": words,
        "enabled": bool(entry.get("enabled", True)),
        "note": str(entry.get("note", "") or "").strip()[:200],
    }


def normalize_scene_profiles(raw: Any) -> list[dict]:
    """归一化配置 scene_profiles（JSON 字符串或列表）；非法条目跳过。"""
    if isinstance(raw, list):
        entries = raw
    elif isinstance(raw, dict):
        entries = [raw]
    elif isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        try:
            parsed = json.loads(text)
        except (json.JSONDecodeError, TypeError, ValueError):
            start = text.find("[")
            end = text.rfind("]")
            if not (0 <= start < end):
                return []
            try:
                parsed = json.loads(text[start : end + 1])
            except (json.JSONDecodeError, TypeError, ValueError):
                return []
        if isinstance(parsed, dict):
            parsed = [parsed]
        if not isinstance(parsed, list):
            return []
        entries = parsed
    else:
        return []
    out: list[dict] = []
    for entry in entries:
        item = normalize_scene_profile(entry)
        if item:
            out.append(item)
    return out


def find_scene_profile(pool: Any, key: str) -> Optional[dict]:
    """按 id 优先、其次按 name 精确匹配场景档案。"""
    q = str(key or "").strip()
    if not q:
        return None
    items = normalize_scene_profiles(pool) if not (
        isinstance(pool, list) and (not pool or isinstance(pool[0], dict))
    ) else pool
    for item in items:
        if not isinstance(item, dict):
            continue
        if str(item.get("id", "") or "").strip() == q:
            return item
    for item in items:
        if not isinstance(item, dict):
            continue
        if str(item.get("name", "") or "").strip() == q:
            return item
    return None


def scene_profile_to_package(entry: Any) -> Optional[ScenePackage]:
    """场景档案 → 可注入的 ScenePackage（带 scene_profile_id 引用）。"""
    item = normalize_scene_profile(entry)
    if not item:
        return None
    return sanitize_package(
        {
            "scene_name": item.get("name") or item.get("id") or "",
            "scene_profile_id": item.get("id") or "",
            "character": item.get("character") or "",
            "scene": item.get("scene") or "",
            "guidance": item.get("guidance") or "",
            "style_words": item.get("style_words") or [],
            "guidance_source": "profile",
        }
    )
