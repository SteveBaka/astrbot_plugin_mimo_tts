# -*- coding: utf-8 -*-
"""ConfigManager 只读属性与查询访问器 mixin（从 core/config.py 拆出）。"""

from __future__ import annotations

import re
from typing import Any, Optional

from .config_presets import (
    STYLE_EXAMPLES_PRESET,
    find_clone_pool_entry,
    find_design_pool_entry,
    find_sing_style,
    normalize_clone_style_pool,
    normalize_design_style_pool,
    normalize_sing_styles,
    normalize_style_examples,
)
from .constants import SUPPORTED_AUDIO_FORMATS
from .scene_profile import find_scene_profile, normalize_scene_profiles
from .voice_profile import find_voice_profile, normalize_voice_profiles

class ConfigAccessorsMixin:
    @property
    def api_key(self) -> str:
        # 常见粘贴带空格/换行，直接用于鉴权会 401
        return str(self._flat.get("api_key", "") or "").strip()

    @property
    def api_base_url(self) -> str:
        return str(self._flat.get("api_base_url", "") or "").strip()

    @property
    def model(self) -> str:
        return str(self._flat.get("model", "mimo-v2.5-tts"))

    @property
    def default_voice(self) -> str:
        return str(self._flat.get("default_voice", "mimo_default"))

    @property
    def sing_styles(self) -> list[dict]:
        """归一化后的唱歌风格库（JSON 字符串/行式/list 双格式，见 normalize_sing_styles）。"""
        return normalize_sing_styles(self._flat.get("sing_styles", "[]"))

    def find_sing_style_by_name(self, name: str) -> Optional[dict]:
        return find_sing_style(self.sing_styles, name)

    @property
    def sing_lyrics_polish(self) -> bool:
        return bool(self._flat.get("sing_lyrics_polish", False))

    @property
    def sing_polish_llm_provider(self) -> str:
        """唱歌润色专用 Provider：留空回退通用润色 Provider，再留空用当前对话模型。"""
        return str(self._flat.get("sing_polish_llm_provider", "") or "")

    @property
    def sing_style_source(self) -> str:
        """唱歌风格注入源：prompt=user 自然语言描述（默认，官方唱歌风格通道，实测稳定）；
        tag=assistant 括号风格标签（实验：实测 (唱歌 词…) 多风格组合会朗读，供未来模型/格式验证）；
        off=关闭风格注入。"""
        return str(self._flat.get("sing_style_source", "prompt") or "prompt")

    @property
    def sing_polish_timeout(self) -> int:
        """润色 LLM 超时（秒，0=不限制）。"""
        try:
            value = int(self._flat.get("sing_polish_timeout", 20) or 0)
        except (ValueError, TypeError):
            value = 20
        return max(0, value)

    @property
    def sing_polish_cache_ttl(self) -> int:
        """润色结果缓存 TTL（秒，0=关闭）。"""
        try:
            value = int(self._flat.get("sing_polish_cache_ttl", 600) or 0)
        except (ValueError, TypeError):
            value = 600
        return max(0, value)

    @property
    def sing_tag_prompt(self) -> str:
        """标签筛选 LLM 模板（第 3 层兜底；留空用内置 SING_TAG_PROMPT）。"""
        return str(self._flat.get("sing_tag_prompt", "") or "")

    @property
    def sing_direct_prompt(self) -> str:
        return str(self._flat.get("sing_direct_prompt", "") or "")

    @property
    def nl_sing_enabled(self) -> bool:
        return bool(self._flat.get("nl_sing_enabled", False))

    @property
    def nl_sing_tool(self) -> bool:
        """NL 唱歌 LLM 工具兜底开关（需与 nl_sing_enabled 同时开启）。"""
        return bool(self._flat.get("nl_sing_tool", False))

    @property
    def creative_enabled(self) -> bool:
        return bool(self._flat.get("creative_enabled", False))

    @property
    def creative_llm_provider(self) -> str:
        """创作专用 Provider：留空使用当前对话模型。"""
        return str(self._flat.get("creative_llm_provider", "") or "")

    @property
    def creative_prompt(self) -> str:
        return str(self._flat.get("creative_prompt", "") or "")

    @property
    def creative_max_chars(self) -> int:
        try:
            value = int(self._flat.get("creative_max_chars", 220))
        except (ValueError, TypeError):
            value = 220
        return max(50, min(2000, value))

    @property
    def creative_inline_tags(self) -> bool:
        """创作提示词直出 TTS 标签，跳过二次 LLM 润色。"""
        return bool(self._flat.get("creative_inline_tags", True))

    @property
    def creative_cooldown(self) -> int:
        try:
            value = int(self._flat.get("creative_cooldown", 30))
        except (ValueError, TypeError):
            value = 30
        return max(0, min(3600, value))

    @property
    def creative_timeout(self) -> int:
        try:
            value = int(self._flat.get("creative_timeout", 30))
        except (ValueError, TypeError):
            value = 30
        return max(0, min(300, value))

    @property
    def nl_sing_cooldown(self) -> int:
        try:
            value = int(self._flat.get("nl_sing_cooldown", 30))
        except (ValueError, TypeError):
            value = 30
        return max(0, min(3600, value))

    @property
    def probability(self) -> float:
        try:
            value = float(self._flat.get("probability", 0.8))
        except (ValueError, TypeError):
            value = 0.8
        return max(0.0, min(1.0, value))

    @property
    def adaptive_triggers(self) -> list:
        """出音来源（list+checkbox；兼容旧字符串）。"""
        raw = self._flat.get("adaptive_triggers", ["voice_input"])
        if isinstance(raw, (list, tuple)):
            return [str(x) for x in raw]
        return [p.strip() for p in re.split(r"[\s,，、]+", str(raw or "")) if p.strip()]

    @property
    def default_speed(self) -> float:
        try:
            value = float(self._flat.get("default_speed", 1.0))
        except (ValueError, TypeError):
            value = 1.0
        return max(0.5, min(2.0, value))

    @property
    def send_text_with_tts(self) -> bool:
        return bool(self._flat.get("send_text_with_tts", True))

    @property
    def send_text_async(self) -> bool:
        return bool(self._flat.get("send_text_async", False))

    @property
    def default_pitch(self) -> int:
        try:
            value = int(self._flat.get("default_pitch", 0))
        except (ValueError, TypeError):
            value = 0
        return max(-12, min(12, value))

    @property
    def emotion_override(self) -> str:
        return str(self._flat.get("emotion_override", ""))

    @property
    def style_hint(self) -> str:
        return str(self._flat.get("style_hint", ""))

    @property
    def director_enabled(self) -> bool:
        return bool(self._flat.get("director_enabled", False))

    @property
    def director_characters_enabled(self) -> bool:
        return bool(self._flat.get("director_characters_enabled", False))

    @property
    def character_voice_policy(self) -> str:
        value = (
            str(self._flat.get("character_voice_policy", "keep") or "keep")
            .strip()
            .lower()
        )
        return value if value in ("keep", "force") else "keep"

    @property
    def character_mode_policy(self) -> str:
        value = (
            str(self._flat.get("character_mode_policy", "keep") or "keep")
            .strip()
            .lower()
        )
        return value if value in ("keep", "bind") else "keep"

    @property
    def director_characters(self) -> Any:
        """角色库原始配置（JSON 字符串或列表）；解析见 CharacterStore。"""
        return self._flat.get("director_characters", "")

    @property
    def scene_profiles(self) -> list[dict]:
        """场景风格档案库：list[SceneProfile]，详见 core/scene_profile.py。"""
        stores = getattr(self, "_profile_stores", None)
        if stores is not None:
            return stores.scene.list()
        return normalize_scene_profiles(self._flat.get("scene_profiles", "[]"))

    def get_scene_profile(self, scene_id: str) -> Optional[dict]:
        return find_scene_profile(self.scene_profiles, scene_id)

    @property
    def director_parse_llm(self) -> bool:
        return bool(self._flat.get("director_parse_llm", False))

    @property
    def director_parse_llm_provider(self) -> str:
        return str(self._flat.get("director_parse_llm_provider", "") or "")

    @property
    def director_parse_prompt(self) -> str:
        return str(self._flat.get("director_parse_prompt", "") or "")

    @property
    def director_timeout(self) -> int:
        try:
            value = int(self._flat.get("director_timeout", 8) or 0)
        except (TypeError, ValueError):
            value = 8
        return max(0, value)

    @property
    def director_cache_ttl(self) -> int:
        try:
            value = int(self._flat.get("director_cache_ttl", 300) or 0)
        except (TypeError, ValueError):
            value = 300
        return max(0, value)

    @property
    def breath_enabled(self) -> bool:
        return bool(self._flat.get("breath_enabled", False))

    @property
    def stress_enabled(self) -> bool:
        return bool(self._flat.get("stress_enabled", False))

    @property
    def laughter_enabled(self) -> bool:
        return bool(self._flat.get("laughter_enabled", False))

    @property
    def pause_enabled(self) -> bool:
        return bool(self._flat.get("pause_enabled", False))

    @property
    def clone_enabled(self) -> bool:
        return bool(self._flat.get("clone_enabled", True))

    @property
    def clone_model(self) -> str:
        return str(self._flat.get("clone_model", "mimo-v2.5-tts-voiceclone"))

    @property
    def clone_voice_id(self) -> str:
        return str(self._flat.get("clone_voice_id", ""))

    @property
    def clone_style_prompt(self) -> str:
        return str(self._flat.get("clone_style_prompt", ""))

    @property
    def clone_audio_tags(self) -> str:
        return str(self._flat.get("clone_audio_tags", ""))

    @property
    def clone_style_pool(self) -> list[dict]:
        """克隆音色风格控制池（v2.2.8）：list[{name, style, audio_tags}]。

        name = 克隆音色 voice_id；作为 per-voice 风格/标签的配置权威数据源，
        与合成链路联动（resolve_clone_style_prompt / resolve_clone_audio_tags）。
        """
        return normalize_clone_style_pool(self._flat.get("clone_style_pool", "[]"))

    def get_clone_pool_entry(self, voice_id: str) -> Optional[dict]:
        """按克隆音色 voice_id 查风格控制池条目（未配置返回 None）。"""
        return find_clone_pool_entry(self.clone_style_pool, voice_id)

    @property
    def design_style_pool(self) -> list[dict]:
        """设计音色风格控制池（v2.2.9）：list[{name, description}]。

        name = 设计音色 voice_id；作为 design 音色描述的配置权威数据源，
        与合成链路联动（resolve_design_description）。描述可填
        style_examples 分类名（方案 A 精确引用），供导演模式素材复用。
        """
        return normalize_design_style_pool(self._flat.get("design_style_pool", "[]"))

    def get_design_pool_entry(self, voice_id: str) -> Optional[dict]:
        """按设计音色 voice_id 查风格控制池条目（未配置返回 None）。"""
        return find_design_pool_entry(self.design_style_pool, voice_id)

    @property
    def voice_profiles(self) -> list[dict]:
        """风格档案列表：list[VoiceProfile]，详见 core/voice_profile.py。"""
        stores = getattr(self, "_profile_stores", None)
        if stores is not None:
            return stores.voice.list()
        return normalize_voice_profiles(self._flat.get("voice_profiles", "[]"))

    def get_voice_profile(self, profile_id: str) -> Optional[dict]:
        return find_voice_profile(self.voice_profiles, profile_id)

    @property
    def persona_enabled(self) -> bool:
        return bool(self._flat.get("persona_enabled", True))

    @property
    def persona_llm_provider(self) -> str:
        """人格编译用 LLM Provider；空 = 跟随当前对话 provider。"""
        return str(self._flat.get("persona_llm_provider", ""))

    @property
    def persona_compile_timeout(self) -> float:
        """人格编译超时（秒）；0 = 不限制。支持小数以便短超时。"""
        try:
            return max(0.0, float(self._flat.get("persona_compile_timeout", 15)))
        except (TypeError, ValueError):
            return 15.0

    @property
    def design_enabled(self) -> bool:
        return bool(self._flat.get("design_enabled", True))

    @property
    def design_model(self) -> str:
        return str(self._flat.get("design_model", "mimo-v2.5-tts-voicedesign"))

    @property
    def tts_output_mode(self) -> str:
        return str(self._flat.get("tts_output_mode", "default"))

    @property
    def tts_example_inject(self) -> bool:
        """普通 TTS 风格示例注入开关（§14.9 P2，默认关）。"""
        return bool(self._flat.get("tts_example_inject", False))

    @property
    def design_voice_description(self) -> str:
        return str(self._flat.get("design_voice_description", ""))

    @property
    def style_examples(self) -> list[dict]:
        """风格示例池（§14 导演模式先导）：list[{name, words, examples}]。"""
        return normalize_style_examples(
            self._flat.get("style_examples", STYLE_EXAMPLES_PRESET)
        )

    @property
    def design_voice_id(self) -> str:
        return self._design_voice_id

    @design_voice_id.setter
    def design_voice_id(self, value: str) -> None:
        self._design_voice_id = str(value or "").strip()

    @property
    def audio_format(self) -> str:
        value = str(self._flat.get("audio_format", "wav") or "").lower().strip()
        return value if value in SUPPORTED_AUDIO_FORMATS else "wav"

    @property
    def min_text_length(self) -> int:
        try:
            value = int(self._flat.get("min_text_length", 5))
        except (ValueError, TypeError):
            value = 5
        return max(0, value)

    @property
    def max_text_length(self) -> int:
        try:
            value = int(self._flat.get("max_text_length", 500))
        except (ValueError, TypeError):
            value = 500
        # min > max 会让 should_skip 永久命中：至少保留 1 字余量
        return max(self.min_text_length + 1, value)

    @property
    def timeout(self) -> int:
        try:
            value = int(self._flat.get("timeout", 60))
        except (ValueError, TypeError):
            value = 60
        return max(1, value)

    @property
    def max_retries(self) -> int:
        try:
            value = int(self._flat.get("max_retries", 2))
        except (ValueError, TypeError):
            value = 2
        return max(0, value)

    @property
    def enable_segmentation(self) -> bool:
        return bool(self._flat.get("enable_segmentation", False))

    @property
    def segment_pattern(self) -> str:
        return str(self._flat.get("segment_pattern", "sentence") or "sentence")

    @property
    def segment_max_count(self) -> int:
        try:
            value = int(self._flat.get("segment_max_count", 10))
        except (ValueError, TypeError):
            value = 10
        return max(0, value)

    @property
    def segment_voice_probability(self) -> float:
        try:
            value = float(self._flat.get("segment_voice_probability", 1.0))
        except (ValueError, TypeError):
            value = 1.0
        return max(0.0, min(1.0, value))

    @property
    def segment_text_fallback(self) -> bool:
        """无语音段（掷骰未命中/合成失败）是否用纯文本兜底，防内容丢失。"""
        return bool(self._flat.get("segment_text_fallback", True))

    @property
    def enable_voice_polish(self) -> bool:
        return bool(self._flat.get("enable_voice_polish", False))

    @property
    def display_polished_text(self) -> bool:
        """展示文字使用润色后文本，与语音内容一致（兜底小模型改写原文）。"""
        return bool(self._flat.get("display_polished_text", False))

    @property
    def stream_llm_tts_compat(self) -> bool:
        """AstrBot LLM 流式输出开启时，是否仍自动出语音（P1）。"""
        return bool(self._flat.get("stream_llm_tts_compat", True))

    @property
    def tts_stream_synthesis(self) -> bool:
        """P3：default 模型是否尝试 MiMO API 流式合成（默认关）。"""
        return bool(self._flat.get("tts_stream_synthesis", False))

    @property
    def stream_tts_timeout(self) -> int:
        try:
            value = int(self._flat.get("stream_tts_timeout", 60))
        except (ValueError, TypeError):
            value = 60
        return max(5, value)

    @property
    def polish_llm_provider(self) -> str:
        return str(self._flat.get("polish_llm_provider", "") or "")

    @property
    def polish_prompt(self) -> str:
        return str(self._flat.get("polish_prompt", "") or "")

    @property
    def polish_timeout(self) -> int:
        """润色 LLM 超时（秒，0=不限制）。超时降级为不润色直接合成。"""
        try:
            value = int(self._flat.get("polish_timeout", 8) or 0)
        except (ValueError, TypeError):
            value = 8
        return max(0, value)

    @property
    def optimize_text_preview(self) -> bool:
        """官方 voicedesign 智能润色参数（与服务端，与插件 LLM 润色建议二选一）。"""
        return bool(self._flat.get("optimize_text_preview", False))

    @property
    def temperature(self) -> float:
        """采样温度。较高值使输出更随机，较低值使输出更确定。TTS 默认 0.6。"""
        try:
            value = float(self._flat.get("temperature", 0.6))
        except (ValueError, TypeError):
            value = 0.6
        return max(0.0, min(1.5, value))

    @property
    def top_p(self) -> float:
        """核采样概率阈值。值越高生成多样性越高。默认 0.95。"""
        try:
            value = float(self._flat.get("top_p", 0.95))
        except (ValueError, TypeError):
            value = 0.95
        return max(0.01, min(1.0, value))
