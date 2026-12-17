# -*- coding: utf-8 -*-
"""Plugin 共享状态访问与合成入口桥接。

handlers 通过插件实例调用这些方法；从 main.py 拆出，让主类只保留
Star 生命周期、钩子、LLM 工具与命令路由。
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Optional

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent

from .adaptive_tts import CONTENT_LLM_REPLY, should_auto_tts
from .constants import SEGMENT_PATTERNS, SKIP_PATTERNS
from .log_reader import format_synth_log
from .polish import polish_text_with_llm
from .synthesis_request import TTSRequest, prepare_text
from .text_utils import should_skip, split_text
from ..tts.synthesis import normalize_tts_mode, tts_mode_label


class PluginBridgeMixin:
    # ── Shared accessors (used by handlers via plugin instance) ──

    @property
    def _user_format(self) -> dict[str, str]:
        return self.user_state.user_format

    @property
    def _state_file(self) -> Path:
        return self.user_state._state_file

    @property
    def _nl_sing_last(self) -> dict[str, float]:
        """自然语言唱歌冷却时间戳（存储与淘汰归 user_state 管）。"""
        return self.user_state.nl_sing_last

    def _get_user_settings(self, uid: str) -> dict:
        return self.user_state.get_settings(uid, normalize_tts_mode)

    def _get_event_settings(self, event: AstrMessageEvent) -> tuple[str, dict]:
        return self.user_state.get_event_settings(event, normalize_tts_mode)

    def _should_send_text_with_tts(self, uid: str) -> bool:
        return self.user_state.should_send_text_with_tts(uid, normalize_tts_mode)

    def _should_send_text_async(self, uid: str) -> bool:
        return self.user_state.should_send_text_async(uid, normalize_tts_mode)

    def _segmentation_enabled(self, uid: str) -> bool:
        return self.user_state.segmentation_enabled(uid, normalize_tts_mode)

    def _voice_polish_enabled(self, uid: str) -> bool:
        return self.user_state.voice_polish_enabled(uid, normalize_tts_mode)

    def _get_effective_audio_format(self, uid: str) -> str:
        return self.user_state.get_effective_audio_format(uid)

    def _should_auto_tts(self, event: AstrMessageEvent, uid: str) -> bool:
        """统一自动配音决策（出音来源 OR 合成）。"""
        return should_auto_tts(self, event, uid)

    def _resolve_voice(self, voice_id: str) -> str:
        return self.synth.resolve_voice(voice_id)

    def _normalize_tts_mode(self, mode: Optional[str]) -> str:
        return normalize_tts_mode(mode)

    def _resolve_tts_mode(self, uid: str) -> str:
        return normalize_tts_mode(self._get_user_settings(uid).get("tts_mode"))

    def _tts_mode_label(self, mode: str) -> str:
        return tts_mode_label(mode)

    def _ensure_provider(self):
        return self.synth.ensure_provider()

    def _persist_current_state(self) -> None:
        self.user_state.persist()

    def _restore_user_state(self, uid: str) -> None:
        self.user_state.restore(uid)

    def _reset_persistent_state(self) -> None:
        self.user_state.reset_all()

    def _resolve_clone_audio_path(self, raw_path: str) -> Path:
        return self.synth.resolve_clone_audio_path(raw_path)

    def _split_text(self, text: str) -> list[str]:
        return split_text(
            text,
            self.config.segment_pattern,
            SEGMENT_PATTERNS,
            self.config.segment_max_count,
        )

    def _should_skip(self, text: str) -> bool:
        return should_skip(
            text,
            self.config.min_text_length,
            self.config.max_text_length,
            SKIP_PATTERNS,
        )

    async def _polish_text_with_llm(self, text: str, uid: str) -> str:
        """Use LLM to inject MiMO audio tags into text before TTS."""
        return await polish_text_with_llm(self, text, uid)

    async def _prepare_tts_text(
        self,
        text: str,
        uid: str,
        content_type: str = CONTENT_LLM_REPLY,
        polish_enabled: Optional[bool] = None,
        force_polish: bool = False,
    ) -> str:
        """按内容类型矩阵决定是否润色（判断只在这一处）。

        polish_enabled 供 WebUI 试听这类「单次请求自带开关」的入口覆盖会话设置；
        force_polish 让调用方的显式勾选优先于矩阵默认值。
        """
        if polish_enabled is None:
            polish_enabled = self._voice_polish_enabled(uid)
        return await prepare_text(
            text,
            content_type,
            polish_enabled=polish_enabled,
            polisher=lambda t: self._polish_text_with_llm(t, uid),
            force_polish=force_polish,
        )

    async def _synthesize(self, request: TTSRequest) -> Optional[Path]:
        """所有入口的统一合成出口。"""
        return await self._do_tts(
            request.text,
            request.uid,
            format_override=request.format_override,
            emotion_override=request.emotion_override,
            settings_override=request.settings_override,
            content_type=request.content_type,
            source=request.source,
        )

    async def _do_tts(
        self,
        text: str,
        uid: str,
        format_override: Optional[str] = None,
        emotion_override: Optional[str] = None,
        settings_override: Optional[dict] = None,
        content_type: str = CONTENT_LLM_REPLY,
        source: str = "",
    ) -> Optional[Path]:
        """Run TTS and return the audio file path."""
        self.synth.last_first_audio = None
        self.synth.last_meta = {}
        t0 = time.monotonic()
        try:
            audio_path = await self.synth.do_tts(
                text=text,
                uid=uid,
                get_user_settings=self._get_user_settings,
                get_effective_audio_format=self._get_effective_audio_format,
                format_override=format_override,
                emotion_override=emotion_override,
                settings_override=settings_override,
                content_type=content_type,
            )
        except Exception as e:
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            meta = getattr(self.synth, "last_meta", None) or {}
            logger.error(
                format_synth_log(
                    ok=False,
                    uid=uid,
                    source=source or content_type,
                    mode=str(meta.get("mode") or "default"),
                    profile=str(meta.get("profile_name") or ""),
                    voice=str(meta.get("voice") or ""),
                    audio_format=str(meta.get("format") or format_override or ""),
                    duration_ms=elapsed_ms,
                    stream=bool(meta.get("stream")),
                    director=str(meta.get("director") or ""),
                    text=str(meta.get("text") or text),
                    error=str(e),
                )
            )
            raise
        if audio_path:
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            size_kb = round(audio_path.stat().st_size / 1024, 1)
            meta = getattr(self.synth, "last_meta", None) or {}
            logger.info(
                format_synth_log(
                    ok=True,
                    uid=uid,
                    source=source or content_type,
                    mode=str(meta.get("mode") or "default"),
                    profile=str(meta.get("profile_name") or ""),
                    voice=str(meta.get("voice") or ""),
                    audio_format=str(
                        meta.get("format") or audio_path.suffix.lstrip(".")
                    ),
                    duration_ms=elapsed_ms,
                    size_kb=size_kb,
                    stream=bool(meta.get("stream")),
                    director=str(meta.get("director") or ""),
                    text=str(meta.get("text") or text),
                )
            )
            self.user_state.recent_files.append((time.time(), audio_path))
            self.user_state.cleanup_recent_files()
            # 导演 once：只消费 pending；sticky 常驻层保留（失败保留便于重试）
            uset = self._get_user_settings(uid)
            if str(uset.get("director_pending") or "").strip():
                uset["director_pending"] = ""
                self._persist_current_state()
        return audio_path

    # ── Helpers (private) ──

    @staticmethod
    def _parse_opt(text: str, flag: str) -> tuple[str, str]:
        """Parse -flag value from text. Returns (remaining_text, value)."""
        m = re.search(rf"{flag}\s+(\S+)", text)
        if m:
            val = m.group(1).strip('"').strip("'")
            return text[: m.start()].strip() + " " + text[m.end() :].strip(), val
        return text, ""

    @staticmethod
    def _parse_cmd(event: AstrMessageEvent, cmd: str) -> str:
        """从消息中提取命令参数部分（兼容 @bot 后缀与无斜杠写法）。"""
        raw = str(event.message_str or "").strip()
        base = cmd.lstrip("/")
        m = re.match(rf"^/?{re.escape(base)}(?:@[^\s]+)?(?:\s+|$)", raw, re.IGNORECASE)
        if m:
            return raw[m.end() :].strip()
        return raw[len(cmd) :].strip()
