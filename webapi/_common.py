# -*- coding: utf-8 -*-
"""WebUI API 共享小工具（头像编码/清理、导演 uid 归一化）。"""

from __future__ import annotations

import base64
from pathlib import Path


def _encode_avatar_data_url(avatar_path: str) -> tuple[str, str]:
    """把本地头像文件转成 data URL，供卡片与编辑浮层直接渲染。"""
    raw = str(avatar_path or "").strip()
    if not raw:
        return "", ""
    p = Path(raw)
    if not p.exists() or not p.is_file():
        return "", ""
    try:
        suffix = p.suffix.lower().lstrip(".")
        mime = {
            "png": "image/png",
            "jpg": "image/jpeg",
            "jpeg": "image/jpeg",
            "webp": "image/webp",
        }.get(suffix, "image/png")
        b64 = base64.b64encode(p.read_bytes()).decode()
        return f"data:{mime};base64,{b64}", p.name
    except OSError:
        return "", ""


def _cleanup_orphan_avatar(plugin, avatar_path: str) -> None:
    """删除 _data_dir/avatars/ 下已不再被任何档案或旧音色引用的头像文件。"""
    raw = str(avatar_path or "").strip()
    if not raw:
        return
    p = Path(raw)
    if p.parent.name != "avatars":
        return
    try:
        target = str(p.resolve())
    except OSError:
        target = raw
    for prof in plugin.config.voice_profiles:
        other = str(prof.get("avatar", "") or "").strip()
        if other:
            try:
                if str(Path(other).resolve()) == target:
                    return
            except OSError:
                if other == raw:
                    return
    for v in plugin._voice_manager.list_voices():
        other = str(v.get("avatar", "") or "").strip()
        if other:
            try:
                if str(Path(other).resolve()) == target:
                    return
            except OSError:
                if other == raw:
                    return
    try:
        p.unlink(missing_ok=True)
    except OSError:
        pass


def _director_uid(raw) -> str:
    uid = str(raw or "webui").strip()[:100]
    return uid or "webui"
