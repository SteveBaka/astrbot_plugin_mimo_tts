# -*- coding: utf-8 -*-
"""ConfigManager 音色池/风格档案/场景档案写操作 mixin（从 core/config.py 拆出）。"""

from __future__ import annotations

import json
from typing import Any

from .config_presets import find_clone_pool_entry, find_design_pool_entry

class ConfigPoolsMixin:
    def upsert_scene_profile(self, entry: dict) -> bool:
        """新增或更新场景档案；id 为空时自动生成 ``scene_<序号>``。"""
        stores = getattr(self, "_profile_stores", None)
        if stores is None:
            return False
        ok = stores.scene.upsert(dict(entry or {}))
        if ok:
            self._sync_profile_mirror()
        return ok

    def remove_scene_profile(self, scene_id: str) -> bool:
        """删除场景档案；引用它的风格档案与内联快照在合成时自动回退。"""
        stores = getattr(self, "_profile_stores", None)
        if stores is None:
            return False
        ok = stores.scene.remove(str(scene_id or "").strip())
        if ok:
            self._sync_profile_mirror()
        return ok

    def replace_scene_profiles(self, raw: Any) -> bool:
        """整池替换场景档案；非空输入无法解析时拒绝覆盖。"""
        stores = getattr(self, "_profile_stores", None)
        if stores is None:
            return False
        ok = stores.scene.replace_all(raw)
        if ok:
            self._sync_profile_mirror()
        return ok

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
        stores = getattr(self, "_profile_stores", None)
        if stores is None:
            return False
        ok = stores.voice.upsert(dict(entry or {}))
        if ok:
            self._sync_profile_mirror()
        return ok

    def remove_voice_profile(self, profile_id: str) -> bool:
        """删除档案；返回是否有条目被删除。引用它的会话会自动回退全局。"""
        stores = getattr(self, "_profile_stores", None)
        if stores is None:
            return False
        ok = stores.voice.remove(str(profile_id or "").strip())
        if ok:
            self._sync_profile_mirror()
        return ok

    def replace_voice_profiles(self, raw: Any) -> bool:
        """整池替换风格档案；非空输入无法解析时拒绝覆盖。"""
        stores = getattr(self, "_profile_stores", None)
        if stores is None:
            return False
        ok = stores.voice.replace_all(raw)
        if ok:
            self._sync_profile_mirror()
        return ok
