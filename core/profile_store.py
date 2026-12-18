# -*- coding: utf-8 -*-
"""风格档案与场景档案的独立 JSON 文件存储。

数据目录使用插件数据目录下的 ``profiles/``；旧版配置键只作为首次迁移输入，
迁移完成后由 ConfigManager 清空为 ``"[]"``，避免 Dashboard 保存/清理配置时
影响档案数据。
"""

from __future__ import annotations

import copy
import json
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Optional

from astrbot.api import logger

from .scene_profile import normalize_scene_profile, normalize_scene_profiles
from .voice_profile import normalize_voice_profile, normalize_voice_profiles

STORE_VERSION = 1
PROFILES_DIRNAME = "profiles"
VOICE_PROFILES_FILENAME = "voice_profiles.json"
SCENE_PROFILES_FILENAME = "scene_profiles.json"
VOICE_PROFILES_KEY = "voice_profiles"
SCENE_PROFILES_KEY = "scene_profiles"


class PoolStore:
    """单个档案池的 JSON 文件存储；path=None 时退化为内存池（单测）。"""

    def __init__(
        self,
        path: Optional[Path],
        *,
        payload_key: str,
        normalize_one: Callable[[Any], Optional[dict]],
        normalize_list: Callable[[Any], list[dict]],
        id_prefix: str,
        initial_items: Optional[list[dict]] = None,
    ):
        self._path = Path(path) if path is not None else None
        self._payload_key = payload_key
        self._normalize_one = normalize_one
        self._normalize_list = normalize_list
        self._id_prefix = id_prefix
        self._lock = threading.RLock()
        self._items: list[dict] = copy.deepcopy(initial_items or [])
        self._last_error = ""
        self._file_existed = False
        self._file_corrupt = False
        self._loaded_ok = False
        self._had_invalid_entries = 0
        if self._path is not None:
            self._file_existed = self._path.exists()
            if self._file_existed:
                self._load_file()

    @property
    def path(self) -> Optional[Path]:
        return self._path

    @property
    def last_error(self) -> str:
        return self._last_error

    @property
    def file_existed(self) -> bool:
        return self._file_existed

    @property
    def file_corrupt(self) -> bool:
        return self._file_corrupt

    @property
    def file_usable(self) -> bool:
        """文件存在、格式有效且读取成功，才能作为权威来源清空旧配置。"""
        return self._file_existed and not self._file_corrupt and self._loaded_ok

    @property
    def had_invalid_entries(self) -> int:
        return self._had_invalid_entries

    def _extract_entries(self, data: Any) -> Optional[list]:
        if isinstance(data, list):
            return data
        if not isinstance(data, dict):
            return None
        version = data.get("version")
        if version is not None:
            try:
                if int(version) > STORE_VERSION:
                    return None
            except (TypeError, ValueError):
                return None
        payload = data.get(self._payload_key)
        if isinstance(payload, list):
            return payload
        return None

    def _quarantine_corrupt(self, reason: str) -> None:
        self._file_corrupt = True
        backup_name = (
            f"{self._path.stem}.corrupt_{time.strftime('%Y%m%d_%H%M%S')}"
            f"{self._path.suffix}"
        )
        backup = self._path.with_name(backup_name)
        logger.warning(
            "MiMO TTS: profile store file %s invalid (%s); quarantining to %s",
            self._path,
            reason,
            backup,
        )
        try:
            os.replace(self._path, backup)
        except OSError as exc:
            logger.warning(
                "MiMO TTS: failed to quarantine corrupt profile store file %s: %s",
                self._path,
                exc,
            )
        self._items = []

    def _load_file(self) -> None:
        try:
            raw_text = self._path.read_text(encoding="utf-8")
        except OSError as exc:
            self._last_error = str(exc)
            logger.warning(
                "MiMO TTS: failed to read profile store file %s: %s",
                self._path,
                exc,
            )
            return
        if not raw_text.strip():
            self._items = []
            self._loaded_ok = True
            return
        try:
            data = json.loads(raw_text)
        except (json.JSONDecodeError, ValueError) as exc:
            self._quarantine_corrupt(f"JSON 解析失败: {exc}")
            return
        entries = self._extract_entries(data)
        if entries is None:
            self._quarantine_corrupt("格式不支持或版本过新")
            return
        normalized = self._normalize_list(entries)
        if len(normalized) < len(entries):
            self._had_invalid_entries = len(entries) - len(normalized)
            logger.warning(
                "MiMO TTS: profile store %s skipped %d invalid entries",
                self._path,
                self._had_invalid_entries,
            )
        self._items = normalized
        self._loaded_ok = True

    def _save_locked(self, items: list[dict]) -> bool:
        if self._path is None:
            self._items = items
            self._last_error = ""
            return True
        tmp: Optional[Path] = None
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            payload = {"version": STORE_VERSION, self._payload_key: items}
            text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
            tmp = self._path.with_name(
                f".{self._path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
            )
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, self._path)
            tmp = None
            self._items = items
            self._file_existed = True
            self._file_corrupt = False
            self._loaded_ok = True
            self._last_error = ""
            return True
        except Exception as exc:
            self._last_error = str(exc)
            logger.warning(
                "MiMO TTS: failed to save profile store file %s: %s",
                self._path,
                exc,
            )
            return False
        finally:
            if tmp is not None and tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass

    def list(self) -> list[dict]:
        with self._lock:
            return copy.deepcopy(self._items)

    def upsert(self, entry: Any) -> bool:
        with self._lock:
            self._last_error = ""
            if not isinstance(entry, dict) or not entry:
                return False
            candidate = dict(entry)
            if not str(candidate.get("id", "") or "").strip():
                used = {str(p.get("id", "") or "") for p in self._items}
                n = 1
                while f"{self._id_prefix}_{n}" in used:
                    n += 1
                candidate["id"] = f"{self._id_prefix}_{n}"
            item = self._normalize_one(candidate)
            if item is None:
                return False
            pool = copy.deepcopy(self._items)
            for i, existing in enumerate(pool):
                if existing.get("id") == item["id"]:
                    pool[i] = item
                    break
            else:
                pool.append(item)
            return self._save_locked(pool)

    def remove(self, item_id: str) -> bool:
        with self._lock:
            self._last_error = ""
            item_id = str(item_id or "").strip()
            if not item_id:
                return False
            pool = copy.deepcopy(self._items)
            kept = [p for p in pool if p.get("id") != item_id]
            if len(kept) == len(pool):
                return False
            return self._save_locked(kept)

    @staticmethod
    def _is_empty_input(raw: Any) -> bool:
        if raw is None:
            return True
        if isinstance(raw, str):
            text = raw.strip()
            if not text:
                return True
            try:
                raw = json.loads(text)
            except (json.JSONDecodeError, ValueError, TypeError):
                return False
        if isinstance(raw, (list, tuple, dict)):
            return len(raw) == 0
        return False

    def replace_all(self, raw: Any) -> bool:
        with self._lock:
            self._last_error = ""
            items = self._normalize_list(raw)
            # 非空输入却归一化不出任何条目时拒绝覆盖，避免错格式把整池清空
            if not items and not self._is_empty_input(raw):
                return False
            return self._save_locked(items)

    def replace_normalized(self, items: list[dict]) -> bool:
        with self._lock:
            self._last_error = ""
            return self._save_locked(copy.deepcopy(list(items)))


class ProfileStores:
    """组合两个档案池，并负责旧配置 → 文件的首次迁移。"""

    def __init__(
        self,
        data_dir: Optional[Path],
        *,
        legacy_voice_raw: Any = "[]",
        legacy_scene_raw: Any = "[]",
    ):
        self.migration: dict[str, Any] = {
            "voice_migrated": False,
            "scene_migrated": False,
            "voice_legacy_cleared": False,
            "scene_legacy_cleared": False,
            "voice_count": 0,
            "scene_count": 0,
            "backup_path": "",
            "corrupt_files": [],
        }
        if data_dir is None:
            self.voice = PoolStore(
                None,
                payload_key="profiles",
                normalize_one=normalize_voice_profile,
                normalize_list=normalize_voice_profiles,
                id_prefix="profile",
                initial_items=normalize_voice_profiles(legacy_voice_raw),
            )
            self.scene = PoolStore(
                None,
                payload_key="scenes",
                normalize_one=normalize_scene_profile,
                normalize_list=normalize_scene_profiles,
                id_prefix="scene",
                initial_items=normalize_scene_profiles(legacy_scene_raw),
            )
            return

        base = Path(data_dir) / PROFILES_DIRNAME
        self.voice = PoolStore(
            base / VOICE_PROFILES_FILENAME,
            payload_key="profiles",
            normalize_one=normalize_voice_profile,
            normalize_list=normalize_voice_profiles,
            id_prefix="profile",
        )
        self.scene = PoolStore(
            base / SCENE_PROFILES_FILENAME,
            payload_key="scenes",
            normalize_one=normalize_scene_profile,
            normalize_list=normalize_scene_profiles,
            id_prefix="scene",
        )
        self._migrate_from_legacy(legacy_voice_raw, legacy_scene_raw)

    def _write_legacy_backup(
        self, legacy_voice_raw: Any, legacy_scene_raw: Any
    ) -> str:
        base = Path(self.voice.path).parent
        backup = base / (
            f"legacy_config_backup_{time.strftime('%Y%m%d_%H%M%S')}.json"
        )
        payload = {
            "version": 1,
            "source": "astrbot_plugin_config",
            VOICE_PROFILES_KEY: legacy_voice_raw,
            SCENE_PROFILES_KEY: legacy_scene_raw,
        }
        try:
            base.mkdir(parents=True, exist_ok=True)
            backup.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            return str(backup)
        except Exception as exc:
            logger.warning(
                "MiMO TTS: failed to write legacy profile backup %s: %s",
                backup,
                exc,
            )
            return ""

    def _migrate_from_legacy(
        self, legacy_voice_raw: Any, legacy_scene_raw: Any
    ) -> None:
        voice_legacy = normalize_voice_profiles(legacy_voice_raw)
        scene_legacy = normalize_scene_profiles(legacy_scene_raw)
        voice_needs = (
            self.voice.file_corrupt or not self.voice.file_existed
        ) and bool(voice_legacy)
        scene_needs = (
            self.scene.file_corrupt or not self.scene.file_existed
        ) and bool(scene_legacy)

        for store in (self.voice, self.scene):
            if store.file_corrupt and store.path is not None:
                self.migration["corrupt_files"].append(str(store.path))

        # 文件已存在且有效时以文件为权威：旧配置里残留的数据只备份后清空，不回灌。
        voice_stale = (
            not voice_needs and bool(voice_legacy) and self.voice.file_usable
        )
        scene_stale = (
            not scene_needs and bool(scene_legacy) and self.scene.file_usable
        )

        if not voice_needs and not scene_needs:
            if self.voice.file_usable:
                logger.info(
                    "MiMO TTS: voice profiles loaded n=%d from %s",
                    len(self.voice.list()),
                    self.voice.path,
                )
            if self.scene.file_usable:
                logger.info(
                    "MiMO TTS: scene profiles loaded n=%d from %s",
                    len(self.scene.list()),
                    self.scene.path,
                )

        backup_path = ""
        if voice_needs or scene_needs or voice_stale or scene_stale:
            backup_path = self._write_legacy_backup(
                legacy_voice_raw, legacy_scene_raw
            )
            self.migration["backup_path"] = backup_path

        if voice_needs and self.voice.replace_normalized(voice_legacy):
            self.migration["voice_migrated"] = True
            self.migration["voice_count"] = len(voice_legacy)
        if scene_needs and self.scene.replace_normalized(scene_legacy):
            self.migration["scene_migrated"] = True
            self.migration["scene_count"] = len(scene_legacy)

        # 备份写成功才允许 ConfigManager 清空旧配置键，保留可回滚的原始数据
        if backup_path:
            if (voice_needs and self.migration["voice_migrated"]) or voice_stale:
                self.migration["voice_legacy_cleared"] = True
            if (scene_needs and self.migration["scene_migrated"]) or scene_stale:
                self.migration["scene_legacy_cleared"] = True

        if voice_needs or scene_needs:
            logger.info(
                "MiMO TTS: profile stores migrated source=config voice=%d scene=%d "
                "backup=%s",
                self.migration["voice_count"],
                self.migration["scene_count"],
                backup_path or "-",
            )
