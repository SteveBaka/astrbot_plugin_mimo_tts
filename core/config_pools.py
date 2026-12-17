# -*- coding: utf-8 -*-
"""ConfigManager 音色池/风格档案/场景档案写操作 mixin（从 core/config.py 拆出）。"""

from __future__ import annotations

import json

from .config_presets import find_clone_pool_entry, find_design_pool_entry
from .scene_profile import normalize_scene_profile
from .voice_profile import normalize_voice_profile

class ConfigPoolsMixin:
    def upsert_scene_profile(self, entry: dict) -> bool:
        """新增或更新场景档案；id 为空时自动生成 ``scene_<序号>``。"""
        entry = dict(entry or {})
        if not str(entry.get("id", "") or "").strip():
            used = {p.get("id") for p in self.scene_profiles}
            n = 1
            while f"scene_{n}" in used:
                n += 1
            entry["id"] = f"scene_{n}"
        profile = normalize_scene_profile(entry)
        if profile is None:
            return False
        pool = self.scene_profiles
        for i, existing in enumerate(pool):
            if existing.get("id") == profile["id"]:
                pool[i] = profile
                break
        else:
            pool.append(profile)
        self.set("scene_profiles", json.dumps(pool, ensure_ascii=False, indent=2))
        return True

    def remove_scene_profile(self, scene_id: str) -> bool:
        """删除场景档案；引用它的风格档案与内联快照在合成时自动回退。"""
        scene_id = str(scene_id or "").strip()
        if not scene_id:
            return False
        pool = self.scene_profiles
        kept = [p for p in pool if p.get("id") != scene_id]
        if len(kept) == len(pool):
            return False
        self.set("scene_profiles", json.dumps(kept, ensure_ascii=False, indent=2))
        return True

    def upsert_clone_pool_entry(
        self, voice_id: str, style: str = "", audio_tags: str = ""
    ) -> None:
        """新增或更新克隆音色风格控制池条目（写回配置，与面板联动）。

        条目存在则更新 style/audio_tags；不存在则追加。空值同样落库
        （= 显式清空该音色 per-voice，回退全局）。
        """
        voice_id = str(voice_id or "").strip()
        if not voice_id:
            return
        pool = self.clone_style_pool
        entry = find_clone_pool_entry(pool, voice_id)
        if entry is None:
            pool.append(
                {
                    "name": voice_id,
                    "style": str(style or "").strip(),
                    "audio_tags": str(audio_tags or "").strip(),
                }
            )
        else:
            entry["style"] = str(style or "").strip()
            entry["audio_tags"] = str(audio_tags or "").strip()
        self.set(
            "clone_style_pool",
            json.dumps(pool, ensure_ascii=False, indent=2),
        )

    def set_clone_style_pool(self, entries: list[dict]) -> None:
        """整池写入克隆风格控制池（WebUI 批量导入/覆盖，v2.6.2）。"""
        self.set(
            "clone_style_pool",
            json.dumps(list(entries), ensure_ascii=False, indent=2),
        )

    def remove_clone_pool_entry(self, voice_id: str) -> None:
        """删除克隆音色风格控制池条目（删除音色时联动清理）。"""
        voice_id = str(voice_id or "").strip()
        if not voice_id:
            return
        pool = self.clone_style_pool
        kept = [e for e in pool if e.get("name") != voice_id]
        if len(kept) != len(pool):
            self.set(
                "clone_style_pool",
                json.dumps(kept, ensure_ascii=False, indent=2),
            )

    def upsert_design_pool_entry(self, voice_id: str, description: str = "") -> None:
        """新增或更新设计音色风格控制池条目（写回配置，与面板联动）。

        条目存在则更新 description；不存在则追加。空值同样落库
        （= 显式清空该音色描述，回退全局 design_voice_description）。
        """
        voice_id = str(voice_id or "").strip()
        if not voice_id:
            return
        pool = self.design_style_pool
        entry = find_design_pool_entry(pool, voice_id)
        if entry is None:
            pool.append(
                {
                    "name": voice_id,
                    "description": str(description or "").strip(),
                }
            )
        else:
            entry["description"] = str(description or "").strip()
        self.set(
            "design_style_pool",
            json.dumps(pool, ensure_ascii=False, indent=2),
        )

    def set_design_style_pool(self, entries: list[dict]) -> None:
        """整池写入设计风格控制池（WebUI 批量导入/覆盖，v2.6.2）。"""
        self.set(
            "design_style_pool",
            json.dumps(list(entries), ensure_ascii=False, indent=2),
        )

    def remove_design_pool_entry(self, voice_id: str) -> None:
        """删除设计音色风格控制池条目（删除音色时联动清理）。"""
        voice_id = str(voice_id or "").strip()
        if not voice_id:
            return
        pool = self.design_style_pool
        kept = [e for e in pool if e.get("name") != voice_id]
        if len(kept) != len(pool):
            self.set(
                "design_style_pool",
                json.dumps(kept, ensure_ascii=False, indent=2),
            )

    def upsert_voice_profile(self, entry: dict) -> bool:
        """新增或更新风格档案；返回是否落库成功。

        id 为空时自动生成 ``profile_<序号>``；id 已存在则整条替换。
        """
        entry = dict(entry or {})
        if not str(entry.get("id", "") or "").strip():
            used = {p.get("id") for p in self.voice_profiles}
            n = 1
            while f"profile_{n}" in used:
                n += 1
            entry["id"] = f"profile_{n}"
        profile = normalize_voice_profile(entry)
        if profile is None:
            return False
        pool = self.voice_profiles
        for i, existing in enumerate(pool):
            if existing.get("id") == profile["id"]:
                pool[i] = profile
                break
        else:
            pool.append(profile)
        self.set("voice_profiles", json.dumps(pool, ensure_ascii=False, indent=2))
        return True

    def remove_voice_profile(self, profile_id: str) -> bool:
        """删除档案；返回是否有条目被删除。引用它的会话会自动回退全局。"""
        profile_id = str(profile_id or "").strip()
        if not profile_id:
            return False
        pool = self.voice_profiles
        kept = [p for p in pool if p.get("id") != profile_id]
        if len(kept) == len(pool):
            return False
        self.set("voice_profiles", json.dumps(kept, ensure_ascii=False, indent=2))
        return True
