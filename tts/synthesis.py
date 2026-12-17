# -*- coding: utf-8 -*-
"""TTS synthesis orchestration for MiMO TTS plugin.

Handles voice resolution, mode switching, prompt building, and actual synthesis.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from astrbot.api import logger

from .synthesis_common import (
    apply_clone_audio_tags,
    merge_prompt_parts,
    normalize_tts_mode,
    tts_mode_label,
)
from .voice_routing import VoiceRoutingMixin

__all__ = [
    "TTSSynthesizer",
    "apply_clone_audio_tags",
    "merge_prompt_parts",
    "normalize_tts_mode",
    "tts_mode_label",
]

from ..core.adaptive_tts import (
    CONTENT_LLM_REPLY,
    should_warn_double_polish,
    valves_for,
)
from ..core.constants import MIMO_VOICE_LIST
from ..core.director_composer import apply_director_to_prompt, director_state_label
from ..core.style_lib import (
    EMOTION_TO_TAG,
    extract_style_words,
    match_style_entry_by_name,
    match_style_examples,
    style_words_to_hint,
)
from ..core.text_utils import log_tts_text, strip_markdown_symbols
from ..core.voice_profile import apply_voice_profile, profile_director_package
from ..tts.mimo_provider import MiMOProvider
from .sing import prepare_sing

if TYPE_CHECKING:
    from ..voice.voice_manager import VoiceManager


class TTSSynthesizer(VoiceRoutingMixin):

    """Orchestrates TTS synthesis: voice resolution, mode switching, prompt building."""

    def __init__(self, config, voice_manager: "VoiceManager", data_dir: Path):
        self._config = config
        self._voice_manager = voice_manager
        self._data_dir = data_dir
        self._provider: Optional[MiMOProvider] = None
        # 歌词润色回调（main.py 注入 _polish_lyrics_with_llm）：
        # None 或配置开关关闭时零影响（sing-mode-feature.md §4.3）
        self.lyrics_polisher = None
        # 流式首音落盘文件（provider 首片回调产出）；非流式恒 None
        self.last_first_audio: Optional[Path] = None
        # 最近一次合成的完整路由元数据，供上层在成功或异常时输出单条核心合成日志
        self.last_meta: dict = {}

    @property
    def provider(self) -> Optional[MiMOProvider]:
        return self._provider

    def ensure_provider(self) -> Optional[MiMOProvider]:
        """Get or create the TTS provider."""
        if self._provider is not None:
            return self._provider

        api_key = self._config.get("api_key", "")
        if not api_key:
            return None

        api_base_url = self._config.get("api_base_url", "")
        if not api_base_url:
            logger.warning(
                "MiMO TTS: api_base_url not configured. "
                "Please set your API Base URL in plugin config. "
                "Different MiMO plan types use different URLs."
            )
            return None

        self._provider = MiMOProvider(
            api_key=api_key,
            base_url=api_base_url,
            model=self._config.get("model", "mimo-v2.5-tts"),
            voice=self._config.get("default_voice", "mimo_default"),
            audio_format=self._config.get("audio_format", "wav"),
            timeout=self._config.get("timeout", 60),
            max_retries=self._config.get("max_retries"),
        )
        return self._provider

    async def close_provider(self) -> None:
        """Close the TTS provider session."""
        if self._provider is not None:
            try:
                await self._provider.close()
            except Exception:
                pass
            self._provider = None

    async def do_tts(
        self,
        text: str,
        uid: str,
        get_user_settings,
        get_effective_audio_format,
        format_override: Optional[str] = None,
        emotion_override: Optional[str] = None,
        settings_override: Optional[dict] = None,
        content_type: str = CONTENT_LLM_REPLY,
    ) -> Optional[Path]:
        """Run TTS and return the audio file path.

        ``content_type`` 只用于查 §4.2 适用矩阵（导演等阀门），
        合成层不据此推断触发来源。
        """
        valves = valves_for(content_type)
        provider = self.ensure_provider()
        if not provider:
            raise RuntimeError("API Key 未配置。请在配置中设置 api_key。")

        uset = get_user_settings(uid)
        # 风格档案层：会话引用 profile_id（或单次请求指定 profile_id）时档案字段
        # 覆盖会话字段，改档案即同步所有引用会话；单次 override 仍高于档案。
        override_profile_id = (
            str(settings_override.get("profile_id", "") or "").strip()
            if settings_override
            else ""
        )
        profile_id = override_profile_id or str(uset.get("profile_id", "") or "").strip()
        profile_name = ""
        profile = None
        if profile_id:
            profile = self._config.get_voice_profile(profile_id)
            if profile:
                uset = apply_voice_profile(uset, profile)
                profile_name = str(profile.get("name") or profile_id).strip()
            else:
                logger.warning(
                    "MiMO TTS: session %s references missing profile %s",
                    uid,
                    profile_id,
                )
        if settings_override:
            uset: dict = {**uset, **settings_override}
        prompt = self.build_prompt(
            uid, get_user_settings, emotion_override=emotion_override, uset=uset
        )
        requested_fmt = format_override or get_effective_audio_format(uid)
        fmt = requested_fmt

        if uset["sing"]:
            # 唱歌链路编排已模块化至 tts/sing.py
            final_text, prompt = await prepare_sing(
                self, text, uset, uid, get_user_settings, emotion_override, prompt
            )
        else:
            # Markdown 符号清洗（唱歌歌词豁免）：上游 LLM 常输出 **加粗**
            # 等符号，TTS 会原样读出；保留 (风格) 与 [音频标签]
            final_text = strip_markdown_symbols(text)

        # 说出口的正文 = final_text；director 标注便于对回场景（design 本不注入）
        profile_director = None
        if self._config.director_enabled and profile:
            profile_director = profile_director_package(
                profile, self._config.scene_profiles
            )
        director_mode = (
            director_state_label(
                uset, has_profile_director=bool(profile_director)
            )
            if self._config.director_enabled
            else ""
        )
        log_tts_text(
            uid,
            uset.get("tts_mode", "default"),
            uset["sing"],
            final_text,
            director=director_mode,
        )

        if uset["sing"]:
            # 唱歌仅 mimo-v2.5-tts（预置音色）支持：强制回退 default 模型，
            # 跳过 design/clone 路由与其 prompt 增强；自定义克隆/设计音色 ID
            # 不被基础模型接受，需兜底到预置音色（default_voice > mimo_default）。
            voice_id = uset.get("voice") or ""
            if not any(v["id"] == voice_id for v in MIMO_VOICE_LIST):
                for raw_candidate in (
                    self._config.default_voice.strip(),
                    "mimo_default",
                ):
                    candidate = self._map_sing_voice_candidate(raw_candidate)
                    if candidate and any(v["id"] == candidate for v in MIMO_VOICE_LIST):
                        voice_id = candidate
                        break
                uset["voice"] = voice_id
            model_override = None
            mode = "default"
            clone_audio_path = None
            logger.debug(
                "MiMO TTS: singing forces default model with preset voice=%s", voice_id
            )
        else:
            voice_id, model_override, mode, clone_audio_path = (
                self.resolve_synthesis_target(uid, get_user_settings, uset=uset)
            )
            if mode == "clone":
                prompt = self.build_clone_prompt(
                    prompt,
                    style_prompt=self.resolve_clone_style_prompt(
                        voice_id, uset.get("clone_style_prompt")
                    ),
                )
                clone_tags = self.resolve_clone_audio_tags(
                    voice_id, uset.get("clone_audio_tags")
                )
                if clone_tags:
                    final_text = apply_clone_audio_tags(final_text, clone_tags)
                    logger.debug(
                        "MiMO TTS: clone audio tags applied to assistant text: %s",
                        clone_tags,
                    )
            elif mode == "design":
                design_description = self.resolve_design_description(
                    uid, get_user_settings, uset.get("design_description")
                )
                # 方案 A（§14.5）：设计描述精确等于示例池分类名 → 条目直取，
                # 用该条目全部 words 生成词表提示 + 全部例句注入（快速切换 name）
                entry = match_style_entry_by_name(
                    design_description, self._config.style_examples
                )
                if entry:
                    words = [
                        w for w in (entry.get("words") or []) if str(w or "").strip()
                    ]
                    parts = [design_description]
                    hint = style_words_to_hint(words)
                    if hint:
                        parts.append(hint)
                    examples = [
                        e for e in (entry.get("examples") or []) if str(e or "").strip()
                    ][:2]
                    if examples:
                        parts.append("参考示例：" + "；".join(examples))
                    design_description = merge_prompt_parts(*parts)
                    logger.debug(
                        "MiMO TTS: voicedesign style entry matched: %s "
                        "(words=%s, examples=%d)",
                        entry.get("name"),
                        words,
                        len(examples),
                    )
                else:
                    # 自由文本链路：官方词自动提取追加结构化提示
                    design_words = extract_style_words(design_description)
                    if design_words:
                        design_description = merge_prompt_parts(
                            design_description,
                            style_words_to_hint(design_words),
                        )
                        logger.debug(
                            "MiMO TTS: voicedesign style words enhanced: %s",
                            design_words,
                        )
                        # 风格示例池（§14 导演模式先导，P1）：命中词对应的
                        # 画面感例句直接并入描述（"参考示例：…"），零 LLM
                        examples = match_style_examples(
                            design_description, self._config.style_examples
                        )
                        if examples:
                            design_description = merge_prompt_parts(
                                design_description,
                                "参考示例：" + "；".join(examples),
                            )
                            logger.debug(
                                "MiMO TTS: style examples matched: %s", examples
                            )
                design_prompt = self.build_prompt(
                    uid,
                    get_user_settings,
                    emotion_override=emotion_override,
                    uset=uset,
                    include_style_hint=False,
                )
                prompt = merge_prompt_parts(design_description, design_prompt)
                # 官方 voicedesign 智能润色参数（仅设计模式生效）；
                # 与插件 LLM 润色同时开启时提示二选一，避免双重润色
                if should_warn_double_polish(
                    mode,
                    self._config.optimize_text_preview,
                    self._config.enable_voice_polish,
                ):
                    logger.warning(
                        "MiMO TTS: optimize_text_preview 与 LLM 音色润色同时开启，"
                        "可能双重润色，建议在配置中二选一"
                    )
                if self._config.optimize_text_preview:
                    logger.debug(
                        "MiMO TTS: optimize_text_preview=true (voicedesign 官方润色)"
                    )
            elif mode == "default" and self._config.tts_example_inject:
                # 风格示例池普通 TTS 注入（§14.9 P2，默认关）：按 emotion →
                # 官方词映射匹配示例池，命中即并入 user 控制通道（零 LLM）
                emotion = str(uset.get("emotion") or "").strip().lower()
                tag = EMOTION_TO_TAG.get(emotion)
                if tag:
                    examples = match_style_examples(tag, self._config.style_examples)
                    if examples:
                        prompt = merge_prompt_parts(
                            prompt, "参考示例：" + "；".join(examples)
                        )
                        logger.debug(
                            "MiMO TTS: tts style examples matched: %s (emotion=%s)",
                            examples,
                            emotion,
                        )

        # 导演模式（§16.10 / P3b）：default + clone + 唱歌（唱歌强制 default）；
        # design 仍排除（user=音色身份，见 §16.2）。优先级：pending > sticky > 档案默认。
        if valves[1] and mode in ("default", "clone") and self._config.director_enabled:
            before = prompt
            prompt = apply_director_to_prompt(
                prompt,
                uset,
                characters=getattr(self, "director_characters", None),
                scene_profiles=self._config.scene_profiles,
                profile=profile,
            )
            if prompt != before:
                logger.debug(
                    "MiMO TTS: director prompt applied mode=%s sing=%s",
                    mode,
                    bool(uset.get("sing")),
                )

        # P3：仅 default 朗读路径尝试 API 流式；唱歌短句走原非流式更稳。
        # WebUI/命令可用 settings_override.tts_stream_synthesis 覆盖全局。
        stream_flag = uset.get("tts_stream_synthesis")
        if stream_flag is None:
            stream_flag = self._config.tts_stream_synthesis
        use_stream = bool(stream_flag and mode == "default" and not uset.get("sing"))

        effective_mode = "sing" if uset.get("sing") else mode
        self.last_meta = {
            "mode": effective_mode,
            "profile_id": profile_id,
            "profile_name": profile_name,
            "voice": voice_id or "",
            "format": str(fmt or "").lower(),
            "stream": use_stream,
            "director": director_mode,
            "text": final_text,
        }

        tmp_dir = self._data_dir / "temp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        ts = int(time.time() * 1000)

        # 流式首音：首个完整容器分片到达即落盘，由回调方先发出去，
        # 把首音延迟从「整段合成时长」压到「首片到达时间」。
        first_audio: Optional[Path] = None

        def _on_first_ready(chunk: bytes, chunk_fmt: str) -> None:
            nonlocal first_audio
            path = tmp_dir / f"mimo_{ts}_head.{chunk_fmt or actual_fmt_fallback}"
            path.write_bytes(chunk)
            first_audio = path

        actual_fmt_fallback = str(fmt or "wav").lower()

        raw = await provider.synthesize(
            text=final_text,
            voice=voice_id or None,
            control_prompt=prompt if prompt else None,
            audio_format=fmt,
            model=model_override,
            clone_audio_path=clone_audio_path,
            temperature=self._config.temperature,
            top_p=self._config.top_p,
            optimize_text_preview=(
                self._config.optimize_text_preview and mode == "design"
            ),
            use_stream=use_stream,
            stream_timeout=self._config.stream_tts_timeout,
            on_first_ready=_on_first_ready if use_stream else None,
        )
        if not raw:
            raise RuntimeError(provider.last_error or "MiMO TTS 合成失败，请查看日志。")

        actual_fmt = str(provider.last_output_format or fmt or "mp3").lower()
        self.last_meta["format"] = actual_fmt
        if requested_fmt == "wav" and actual_fmt != "wav":
            logger.warning(
                "MiMO TTS: 请求 wav 格式但接口返回了 %s，建议通过 /ttsformat 切换到 wav 或检查平台兼容性",
                actual_fmt,
            )
        elif requested_fmt != actual_fmt:
            logger.debug(
                "MiMO TTS: 请求 %s 格式，实际返回 %s",
                requested_fmt,
                actual_fmt,
            )

        tmp_dir = self._data_dir / "temp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        ts = int(time.time() * 1000)
        out = tmp_dir / f"mimo_{ts}.{actual_fmt}"
        out.write_bytes(raw)
        self.last_first_audio = first_audio
        return out
