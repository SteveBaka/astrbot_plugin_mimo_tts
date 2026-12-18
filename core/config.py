# -*- coding: utf-8 -*-
"""
Configuration manager for astrbot_plugin_mimo_tts.
Reads _conf_schema.json and manages plugin settings.

Supports nested schema (type: "object" with items) by flattening
into a internal dict for backward-compatible property access.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any, ClassVar, Optional

from astrbot.api import logger

from .config_presets import *  # noqa: F403
from .config_presets import _loads_lenient as _loads_lenient
from .config_presets import (
    DIRECTOR_CHARACTERS_PRESET,
    SING_STYLES_PRESET,
    STYLE_EXAMPLES_PRESET,
)
from .polish import POLISH_PROMPT_DEFAULT
from .style_lib import SING_DIRECT_PROMPT_DEFAULT, SING_TAG_PROMPT
from .config_accessors import ConfigAccessorsMixin
from .config_pools import ConfigPoolsMixin
from .profile_store import ProfileStores

_PROFILE_KEYS = ("voice_profiles", "scene_profiles")


class ConfigManager(ConfigAccessorsMixin, ConfigPoolsMixin):
    _SCHEMA_DEFAULTS: ClassVar[dict[str, Any]] = {
        # API settings
        "api_key": "",
        "api_base_url": "https://api.xiaomimimo.com/v1",
        "model": "mimo-v2.5-tts",
        # Voice settings
        "default_voice": "mimo_default",
        "sing_styles": SING_STYLES_PRESET,
        "sing_lyrics_polish": False,
        "sing_polish_llm_provider": "",
        "sing_polish_timeout": 20,
        "sing_polish_cache_ttl": 600,
        "sing_style_source": "prompt",
        "sing_tag_prompt": SING_TAG_PROMPT,
        "sing_direct_prompt": SING_DIRECT_PROMPT_DEFAULT,
        "nl_sing_enabled": False,
        "nl_sing_cooldown": 30,
        "nl_sing_tool": False,
        # 创作型自然语言（LLM 工具 mimo_story_tts，默认关）
        "creative_enabled": False,
        "creative_llm_provider": "",
        "creative_prompt": "",
        "creative_max_chars": 220,
        "creative_inline_tags": True,
        "creative_cooldown": 30,
        "creative_timeout": 30,
        "tts_output_mode": "default",
        "tts_example_inject": False,
        "director_enabled": False,
        "director_parse_llm": False,
        "director_parse_llm_provider": "",
        "director_parse_prompt": "",
        "director_timeout": 8,
        "director_cache_ttl": 300,
        "director_characters_enabled": False,
        "director_characters": DIRECTOR_CHARACTERS_PRESET,
        # 场景风格档案库（导演场景资产，与风格档案解耦，JSON 字符串）
        "scene_profiles": "[]",
        # keep=保留会话音色/模式；force=覆盖音色；bind=同时按角色 tts_mode 切换（design 排除）
        "character_voice_policy": "keep",
        "character_mode_policy": "keep",
        # TTS parameters
        "emotion_override": "",
        "default_speed": 1.0,
        "default_pitch": 0,
        "style_hint": "",
        "breath_enabled": False,
        "stress_enabled": False,
        "laughter_enabled": False,
        "pause_enabled": False,
        # Output settings
        "probability": 0.8,
        "auto_tts": True,
        # 出音来源多选：voice_input=语音输入强制出音；nl_voice=显式朗读管路；dice=概率出音
        "adaptive_triggers": ["voice_input"],
        "send_text_with_tts": True,
        "send_text_async": False,
        "audio_format": "wav",
        "min_text_length": 5,
        "max_text_length": 500,
        # Streaming compatibility (Plan A)
        "stream_llm_tts_compat": True,
        "tts_stream_synthesis": False,
        "stream_tts_timeout": 60,
        # Segmentation
        "enable_segmentation": False,
        "segment_pattern": "sentence",
        "segment_max_count": 10,
        "segment_voice_probability": 1.0,
        "segment_text_fallback": True,
        # Voice polish (LLM)
        "enable_voice_polish": False,
        "display_polished_text": False,
        "polish_llm_provider": "",
        "polish_prompt": POLISH_PROMPT_DEFAULT,
        "polish_timeout": 8,
        "optimize_text_preview": False,
        # Clone settings
        "clone_enabled": True,
        "clone_model": "mimo-v2.5-tts-voiceclone",
        "clone_voice_id": "",
        "clone_style_prompt": "",
        "clone_audio_tags": "",
        "clone_style_pool": "[]",
        # Design settings
        "design_enabled": True,
        "design_model": "mimo-v2.5-tts-voicedesign",
        "design_voice_description": "",
        "design_style_pool": "[]",
        "style_examples": STYLE_EXAMPLES_PRESET,
        # Voice Profile（风格档案）：可复用声音表现，多会话引用改动同步
        "voice_profiles": "[]",
        # 人格助手（v2.6.0）：按钮触发编译人格 → 风格档案，运行时不读人格
        "persona_enabled": True,
        "persona_llm_provider": "",
        "persona_compile_timeout": 15,
        # Model hyperparameters
        "temperature": 0.6,
        "top_p": 0.95,
        # Advanced
        "timeout": 60,
        "max_retries": 2,
    }

    def __init__(self, config: dict, data_dir: Optional[Path] = None):
        raw_cfg: dict = config if isinstance(config, dict) else {}
        # AstrBotConfig: AstrBot 注入的配置对象，带 save_config() 才能落盘
        self._raw = raw_cfg
        self._save_fn = getattr(raw_cfg, "save_config", None)
        if not callable(self._save_fn):
            self._save_fn = None

        # Clean legacy fields
        legacy_changed = False
        if "singing_mode" in raw_cfg:
            raw_cfg.pop("singing_mode", None)
            legacy_changed = True
        legacy_design_id = raw_cfg.pop("design_voice_id", None)
        if legacy_design_id is not None:
            legacy_changed = True
        self._design_voice_id: str = str(legacy_design_id or "").strip()

        if "presets" in raw_cfg:
            raw_cfg.pop("presets", None)
            legacy_changed = True
        for legacy_preset_key in (
            "preset_gentle_female",
            "preset_serious_male",
            "preset_cute_girl",
            "preset_storyteller",
            "preset_news_anchor",
        ):
            if legacy_preset_key in raw_cfg:
                raw_cfg.pop(legacy_preset_key, None)
                legacy_changed = True

        if isinstance(raw_cfg.get("advanced_settings"), dict):
            if "enable_plugin_log" in raw_cfg["advanced_settings"]:
                raw_cfg["advanced_settings"].pop("enable_plugin_log", None)
                legacy_changed = True
        if "enable_plugin_log" in raw_cfg:
            raw_cfg.pop("enable_plugin_log", None)
            legacy_changed = True

        # 旧版 clone_settings/design_settings 里的模型字段收拢到 api_settings
        if isinstance(raw_cfg.get("api_settings"), dict):
            api_sec = raw_cfg["api_settings"]
            for legacy_sec, mkey in (
                ("clone_settings", "clone_model"),
                ("design_settings", "design_model"),
            ):
                sec = raw_cfg.get(legacy_sec)
                if isinstance(sec, dict) and mkey in sec:
                    val = sec.pop(mkey, None)
                    if mkey not in api_sec and val is not None:
                        api_sec[mkey] = val
                    legacy_changed = True

        # Store the raw (possibly nested) config for persistence
        self._cfg: dict = raw_cfg

        # Build path mapping and flatten nested config
        self._key_to_path: dict[str, tuple[str, ...]] = {}
        self._flat: dict[str, Any] = {}
        self._flatten(self._cfg, self._flat)

        # Ensure all schema defaults exist in the flat dict
        for key, default_val in self._SCHEMA_DEFAULTS.items():
            if key not in self._flat:
                self._flat[key] = copy.deepcopy(default_val)

        if isinstance(self._cfg.get("api_settings"), dict):
            self._key_to_path.setdefault("clone_model", ("api_settings", "clone_model"))
            self._key_to_path.setdefault("design_model", ("api_settings", "design_model"))

        # adaptive_triggers 旧字符串（过渡版本）→ list，避免 Dashboard 多选控件拿到错误类型
        raw_triggers = self._flat.get("adaptive_triggers")
        if isinstance(raw_triggers, str):
            items = [
                p.strip()
                for p in re.split(r"[\s,，、]+", raw_triggers)
                if p.strip()
            ]
            self._flat["adaptive_triggers"] = items
            self._set_nested("adaptive_triggers", items)
            legacy_changed = True

        # 旧 smart_auto_tts_mode=true → 回填 voice_input（等价旧行为：只认语音输入）
        if self._flat.pop("smart_auto_tts_mode", False):
            raw = self._flat.get("adaptive_triggers", ["voice_input"])
            items = (
                [str(x) for x in raw]
                if isinstance(raw, (list, tuple))
                else [
                    p.strip()
                    for p in re.split(r"[\s,，、]+", str(raw or ""))
                    if p.strip()
                ]
            )
            if "voice_input" not in items:
                items.append("voice_input")
                self._flat["adaptive_triggers"] = items
                self._set_nested("adaptive_triggers", items)
            legacy_changed = True
        if isinstance(self._cfg.get("output_settings"), dict):
            self._cfg["output_settings"].pop("smart_auto_tts_mode", None)

        # 旧 nl_voice_command=true → 并入 adaptive_triggers（统一控制面）
        if self._flat.get("nl_voice_command"):
            raw = self._flat.get("adaptive_triggers", ["voice_input"])
            merged = None
            if isinstance(raw, (list, tuple)):
                items = [str(x) for x in raw]
                if "nl_voice" not in items:
                    items.append("nl_voice")
                    merged = items
            else:
                text = str(raw or "")
                if "nl_voice" not in text:
                    merged = f"{text}, nl_voice" if text.strip() else "nl_voice"
            if merged is not None:
                self._flat["adaptive_triggers"] = merged
                self._set_nested("adaptive_triggers", merged)
            legacy_changed = True
        self._flat.pop("nl_voice_command", None)
        if isinstance(self._cfg.get("output_settings"), dict):
            self._cfg["output_settings"].pop("nl_voice_command", None)

        # 档案数据落到独立文件；旧配置键迁移成功后清成 "[]" 并随本次 save 落盘
        if self._init_profile_stores(data_dir):
            legacy_changed = True
        # 迁移结果落盘：否则每次重载都会重跑迁移，且磁盘残留旧键
        if legacy_changed:
            self.save()

    def _init_profile_stores(self, data_dir: Optional[Path]) -> bool:
        self._profile_stores = ProfileStores(
            data_dir,
            legacy_voice_raw=self._flat.get("voice_profiles", "[]"),
            legacy_scene_raw=self._flat.get("scene_profiles", "[]"),
        )
        migration = self._profile_stores.migration
        legacy_cleared = False
        for flag, key in (
            ("voice_legacy_cleared", "voice_profiles"),
            ("scene_legacy_cleared", "scene_profiles"),
        ):
            if migration.get(flag):
                self._flat[key] = "[]"
                self._set_nested(key, "[]")
                legacy_cleared = True
        self._sync_profile_mirror()
        return legacy_cleared

    def _sync_profile_mirror(self) -> None:
        """把档案池序列化到 _flat 供旧接口读取；不写回 _cfg，避免配置里复制快照。"""
        stores = getattr(self, "_profile_stores", None)
        if stores is None:
            return
        self._flat["voice_profiles"] = json.dumps(
            stores.voice.list(), ensure_ascii=False, indent=2
        )
        self._flat["scene_profiles"] = json.dumps(
            stores.scene.list(), ensure_ascii=False, indent=2
        )

    def _replace_profile_key(self, key: str, value: Any) -> bool:
        if key == "voice_profiles":
            return self.replace_voice_profiles(value)
        return self.replace_scene_profiles(value)

    def profile_store_error(self, kind: str = "voice") -> str:
        """最近一次档案文件写入失败原因；空串表示无落盘错误。"""
        stores = getattr(self, "_profile_stores", None)
        if stores is None:
            return ""
        store = stores.voice if kind == "voice" else stores.scene
        return store.last_error

    def _flatten(self, src: dict, dst: dict, path: tuple[str, ...] = ()) -> None:
        """Recursively flatten a nested dict into *dst* and build path mapping."""
        for k, v in src.items():
            current = path + (k,)
            if isinstance(v, dict):
                self._flatten(v, dst, current)
            else:
                dst[k] = v
                if len(current) > 1:
                    self._key_to_path[k] = current

    def _set_nested(self, key: str, value: Any) -> None:
        """Write a flat key back into the nested ``_cfg`` dict."""
        path = self._key_to_path.get(key)
        if path is None:
            # 新增于 schema 但旧配置缺该键时没有路径映射：扫描一层父容器自愈
            for parent_key, container in list(self._cfg.items()):
                if isinstance(container, dict) and key in container:
                    path = (parent_key, key)
                    self._key_to_path[key] = path
                    break
        if path is None:
            self._cfg[key] = value
            return
        d = self._cfg
        for segment in path[:-1]:
            if segment not in d or not isinstance(d[segment], dict):
                d[segment] = {}
            d = d[segment]
        d[path[-1]] = value

    def get(self, key: str, default: Any = None) -> Any:
        """Get a config value by flat key."""
        return self._flat.get(key, default)

    def set(self, key: str, value: Any, *, persist: bool = True) -> None:
        """Set a config value and persist it.

        `_flat` 与嵌套 `_cfg` 同步更新；默认立即 `save_config()`，让
        WebUI / 命令写入与 Dashboard 保存在同一份磁盘配置上（重启不丢）。
        档案键走独立文件存储，不写回插件配置。
        """
        if key in _PROFILE_KEYS:
            self._replace_profile_key(key, value)
            return
        self._flat[key] = value
        self._set_nested(key, value)
        if persist:
            self.save()

    def _coerce_value(self, key: str, value: Any) -> Any:
        """按默认值类型轻量强制转换，挡住 WebUI 传来的错类型字符串。"""
        base = self._SCHEMA_DEFAULTS.get(key)
        try:
            if isinstance(base, bool):
                if isinstance(value, str):
                    return value.strip().lower() in ("1", "true", "yes", "on")
                return bool(value)
            if isinstance(base, int) and not isinstance(base, bool):
                return int(value)
            if isinstance(base, float):
                return float(value)
            if isinstance(base, list):
                if isinstance(value, list):
                    return value
                if isinstance(value, str):
                    return [p.strip() for p in re.split(r"[\s,，、]+", value) if p.strip()]
                return list(value) if isinstance(value, (tuple, set)) else []
        except (ValueError, TypeError):
            return value
        return value

    def bulk_update(self, values: dict, *, persist: bool = True) -> bool:
        """批量写入（一次落盘），用于 WebUI 整段配置保存。"""
        changed = False
        profiles_touched = False
        for key, value in (values or {}).items():
            if key in _PROFILE_KEYS:
                # 档案键写文件存储；失败时保留原配置且整体返回 False
                if not self._replace_profile_key(key, value):
                    return False
                profiles_touched = True
                continue
            coerced = self._coerce_value(key, value)
            self._flat[key] = coerced
            self._set_nested(key, coerced)
            changed = True
        if changed:
            return self.save() if persist else False
        return profiles_touched

    def save(self) -> bool:
        """Persist the live AstrBotConfig; no-op when unavailable (unit tests)."""
        if self._save_fn is None:
            return False
        try:
            self._save_fn()
            return True
        except Exception:
            logger.warning(
                "MiMO TTS: failed to persist plugin config to disk", exc_info=True
            )
            return False

    def refresh(self) -> None:
        """Re-flatten from the live config object.

        Dashboard 保存会先写盘再热重载插件；同进程内读取前刷新可保证
        WebUI 拿到的一定是最新已落盘值。
        """
        if not self._cfg:
            self._sync_profile_mirror()
            return
        self._key_to_path = {}
        self._flat = {}
        self._flatten(self._cfg, self._flat)
        for key, default_val in self._SCHEMA_DEFAULTS.items():
            if key not in self._flat:
                self._flat[key] = copy.deepcopy(default_val)
        self._sync_profile_mirror()

    _PRESET_BACKED_KEYS: ClassVar[tuple[str, ...]] = (
        "polish_prompt",
        "sing_tag_prompt",
        "sing_direct_prompt",
        "sing_styles",
        "style_examples",
        "director_characters",
    )

    def check_schema_consistency(self, schema: Any) -> list[str]:
        """比较 schema 默认值与 Python 内置常量，漂移时记 WARNING。

        AstrBot 首次部署把 schema 默认值写进配置文件；代码内又按常量兜底。
        两处不一致会让「新装默认」与「清空后回退」表现不同，故启动自检。
        """
        if not isinstance(schema, dict):
            return []
        flat: dict[str, Any] = {}

        def walk(node: Any) -> None:
            for key, meta in (node.get("items") or {}).items():
                if isinstance(meta, dict) and meta.get("type") == "object":
                    walk(meta)
                elif isinstance(meta, dict):
                    flat[key] = meta.get("default")

        for group in schema.values():
            if isinstance(group, dict):
                walk(group)
        drifted = []
        for key in self._PRESET_BACKED_KEYS:
            if key not in flat:
                continue
            if flat[key] != self._SCHEMA_DEFAULTS.get(key):
                drifted.append(key)
                logger.warning(
                    "MiMO TTS: schema default drift detected for %s "
                    "(schema != builtin preset); update _conf_schema.json",
                    key,
                )
        if not drifted:
            logger.debug("MiMO TTS: schema defaults match builtin presets")
        return drifted
