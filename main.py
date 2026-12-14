# -*- coding: utf-8 -*-

from __future__ import annotations

import re
import time
from functools import partial
from pathlib import Path
from typing import Optional

from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.provider import LLMResponse
from astrbot.api.star import Context, Star, StarTools

from .core.adaptive_tts import CONTENT_LLM_REPLY, should_auto_tts
from .core.config import ConfigManager, migrate_sing_styles
from .core.constants import SEGMENT_PATTERNS, SKIP_PATTERNS
from .core.director_characters import CharacterStore
from .core.plugin_logger import PluginLogger
from .core.polish import polish_text_with_llm
from .core.stream_compat import VoiceDedupStore
from .core.synthesis_request import TTSRequest, prepare_text
from .core.text_utils import should_skip, split_text
from .core.user_state import UserStateManager
from .handlers.auto_tts import handle_auto_tts
from .handlers.characters import handle_char
from .handlers.control import (
    handle_text,
    handle_tts_help,
    handle_tts_off,
    handle_tts_on,
    handle_tts_restore,
)
from .handlers.creative_tts import handle_creative_tool
from .handlers.director import handle_direct
from .handlers.llm_response_tts import handle_llm_response_tts
from .handlers.nl_sing import handle_nl_sing, handle_nl_sing_tool
from .handlers.nl_voice import handle_nl_voice
from .handlers.params import (
    handle_breath,
    handle_dialect,
    handle_emotion,
    handle_emotions,
    handle_laughter,
    handle_pause,
    handle_pitch,
    handle_speed,
    handle_stress,
    handle_volume,
)
from .handlers.preset import handle_preset, handle_presetlist
from .handlers.settings import handle_ttsconfig, handle_ttsformat, handle_ttsinfo
from .handlers.singstyle import (
    handle_singstyle_list,
    handle_singstyle_reset,
    handle_singstyle_set,
    handle_singstyle_show,
)
from .handlers.tts import handle_mimo_say, handle_sing, handle_ttsraw
from .handlers.voice import (
    handle_ttsswitch,
    handle_voice,
    handle_voiceclone,
    handle_voicedesign,
    handle_voices,
)
from .tts.sing import polish_lyrics_with_llm
from .tts.synthesis import TTSSynthesizer, normalize_tts_mode, tts_mode_label
from .voice.voice_manager import VoiceManager
from .webapi import register_web_apis


class MiMoTTSPlugin(Star):
    """AstrBot Plugin: MiMO TTS — fine-grained voice synthesis with emotion control."""

    def __init__(self, context: Context, config: Optional[dict] = None):
        super().__init__(context)

        self.config = ConfigManager(config or {})
        self.config.check_schema_consistency(getattr(config, "schema", None))
        migrate_sing_styles(self.config, config)
        self._plugin_dir = Path(__file__).resolve().parent
        self._data_dir = Path(StarTools.get_data_dir())
        # 跨钩子共享语音去重（decorate / on_llm_response / background）
        self._voice_dedup = VoiceDedupStore()

        # ── Core modules ──
        self._voice_manager = VoiceManager(data_dir=self._data_dir)
        self.user_state = UserStateManager(self._data_dir, self.config)
        self.synth = TTSSynthesizer(self.config, self._voice_manager, self._data_dir)
        # 歌词润色回调注入：所有唱歌入口（命令/WebUI/NL）共用同一润色链路
        self.synth.lyrics_polisher = partial(polish_lyrics_with_llm, self)
        # 角色库：配置 director_characters 权威（保存即生效）；file 仅迁移兜底
        self.director_characters = CharacterStore(
            config=self.config, data_dir=self._data_dir
        )
        self.synth.director_characters = self.director_characters

        # ── Plugin logger (WebUI log page) ──
        self.plog = PluginLogger(self._data_dir, config_ref=self.config)
        self.plog.cleanup_old_logs()

        self.user_state.load()
        self.user_state.cleanup_temp_dir()
        self.director_characters.load()

        register_web_apis(context, self)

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
        )

    async def _do_tts(
        self,
        text: str,
        uid: str,
        format_override: Optional[str] = None,
        emotion_override: Optional[str] = None,
        settings_override: Optional[dict] = None,
        content_type: str = CONTENT_LLM_REPLY,
    ) -> Optional[Path]:
        """Run TTS and return the audio file path."""
        self.plog.info("TTS", f"合成开始 uid={uid} len={len(text)}")
        self.synth.last_first_audio = None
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
            self.plog.error("TTS", f"合成失败: {e}")
            raise
        if audio_path:
            size_kb = round(audio_path.stat().st_size / 1024, 1)
            self.plog.info("TTS", f"合成完成 {size_kb}KB → {audio_path.name}")
            self.user_state.recent_files.append((time.time(), audio_path))
            self.user_state.cleanup_recent_files()
            # 导演 once：只消费 pending；sticky 常驻层保留（失败保留便于重试）
            uset = self._get_user_settings(uid)
            if str(uset.get("director_pending") or "").strip():
                uset["director_pending"] = ""
                self._persist_current_state()
        return audio_path

    async def terminate(self) -> None:
        """Clean up resources when unloaded."""
        self.plog.info("Lifecycle", "插件卸载，清理资源")
        await self.synth.close_provider()

    @filter.on_decorating_result(priority=100)
    async def on_decorating_result(self, event: AstrMessageEvent):
        """回复消息前拦截 LLM 输出，自动生成语音回复。支持文本分段、LLM 音色润色、概率触发。"""
        await handle_auto_tts(self, event)

    @filter.on_llm_response()
    async def on_llm_response(self, event: AstrMessageEvent, resp: LLMResponse):
        """LLM 响应后：仅流式路径补自动语音；非流式交回 decorate（main 语义）。"""
        await handle_llm_response_tts(self, event, resp)

    @filter.event_message_type(filter.EventMessageType.ALL, priority=99)
    async def on_nl_sing(self, event: AstrMessageEvent):
        """自然语言触发唱歌（快路径）：唤醒消息匹配「用X的声线唱<歌词>」等句式时直接演唱。"""
        await handle_nl_sing(self, event)

    @filter.event_message_type(filter.EventMessageType.ALL, priority=98)
    async def on_nl_voice(self, event: AstrMessageEvent):
        """自然语言语音朗读（Issue #11）：「用语音说/朗读/念…」→ 等同 /mimo_say。"""
        await handle_nl_voice(self, event)

    @filter.llm_tool()
    async def mimo_sing_song(self, event: AstrMessageEvent, style: str, lyrics: str):
        """用指定歌声风格演唱一段歌词。仅在用户明确要求"唱歌/唱一段/用XX声线唱"时调用，歌词必须一字不改。

        Args:
            style(string): 唱歌风格组或音色名称（如"小雪"、"茉莉"），用户未指定时传空字符串；自由风格词（如"温柔甜美"）也可传入
            lyrics(string): 歌词原文，一字不改
        """
        return await handle_nl_sing_tool(self, event, style, lyrics)

    @filter.llm_tool()
    async def mimo_story_tts(
        self,
        event: AstrMessageEvent,
        brief: str,
        length: str = "medium",
        style: str = "",
    ):
        """创作一段文字并朗读成语音。仅当用户要求「讲/读/编一段…」「用XX的语气读一段睡前小故事」等需要 LLM 先创作内容时调用；只朗读已有原文请用 /mimo_say 或「用语音说…」，唱歌请用 mimo_sing_song。

        Args:
            brief(string): 用户的创作要求原文，含内容与语气/角色要求
            length(string): 篇幅 short=约100字 / medium=约130字 / long=约180字，也可传「短/中/长」
            style(string): 可选风格词（如「温柔」「深夜电台」），未指定传空字符串
        """
        return await handle_creative_tool(self, event, brief, length, style)

    # ── Command Handlers (delegated to handlers/) ──

    # ── Public commands (no permission required) ──

    @filter.command("mimo_say")
    async def cmd_mimo_say(self, event: AstrMessageEvent):
        """即时合成语音 /mimo_say <文本> [-emotion 情感] [-speed 速度] [-pitch 音高] [-voice 音色]"""
        async for item in handle_mimo_say(self, event):
            yield item

    @filter.command("sing")
    async def cmd_sing(self, event: AstrMessageEvent):
        """唱歌模式 /sing [-s 档案名|风格组] [-p 提示词] <歌词>，支持 (风格) 括号简写"""
        async for item in handle_sing(self, event):
            yield item

    @filter.command("direct")
    async def cmd_direct(self, event: AstrMessageEvent):
        """导演模式 /direct <场景|角色名|三维稿> | once | off — 设置本对话朗读场景"""
        async for item in handle_direct(self, event):
            yield item

    @filter.command("char")
    async def cmd_char(self, event: AstrMessageEvent):
        """导演角色库 /char [show|add|set|del <名>] — 查询与管理角色；应用用 /direct <角色名>"""
        async for item in handle_char(self, event):
            yield item

    @filter.command_group("singstyle")
    def singstyle(self):
        """唱歌风格组管理（/singstyle show|list|set|reset，管理类命令）"""

    @singstyle.command("show")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def singstyle_show(self, event: AstrMessageEvent):
        """查看当前对话的唱歌风格设置"""
        async for item in handle_singstyle_show(self, event):
            yield item

    @singstyle.command("list")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def singstyle_list(self, event: AstrMessageEvent):
        """列出全部可用的唱歌风格组"""
        async for item in handle_singstyle_list(self, event):
            yield item

    @singstyle.command("set")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def singstyle_set(self, event: AstrMessageEvent):
        """切换当前对话的唱歌风格组 /singstyle set <组名>"""
        async for item in handle_singstyle_set(self, event):
            yield item

    @singstyle.command("reset")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def singstyle_reset(self, event: AstrMessageEvent):
        """恢复当前对话跟随全局唱歌风格"""
        async for item in handle_singstyle_reset(self, event):
            yield item

    @filter.command("ttsinfo")
    async def cmd_ttsinfo(self, event: AstrMessageEvent):
        """查看插件版本与功能信息"""
        async for item in handle_ttsinfo(self, event):
            yield item

    # ── Admin commands (requires AstrBot admin permission) ──

    @filter.command("ttsraw")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_ttsraw(self, event: AstrMessageEvent):
        """纯文本合成（不带情感） /ttsraw <文本>"""
        async for item in handle_ttsraw(self, event):
            yield item

    @filter.command("ttsoff")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_ttsoff(self, event: AstrMessageEvent):
        """关闭当前对话自动 TTS"""
        async for item in handle_tts_off(self, event):
            yield item

    @filter.command("ttson")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_ttson(self, event: AstrMessageEvent):
        """开启当前对话自动 TTS"""
        async for item in handle_tts_on(self, event):
            yield item

    @filter.command("text")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_text(self, event: AstrMessageEvent):
        """控制自动 TTS 是否同步发送文字 /text <on|off>"""
        async for item in handle_text(self, event):
            yield item

    @filter.command("ttshelp")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_ttshelp(self, event: AstrMessageEvent):
        """快速查看常用 TTS 指令"""
        async for item in handle_tts_help(self, event):
            yield item

    @filter.command("ttsrestore")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_ttsrestore(self, event: AstrMessageEvent):
        """将当前对话配置恢复为插件默认设置"""
        async for item in handle_tts_restore(self, event):
            yield item

    @filter.command("emotion")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_emotion(self, event: AstrMessageEvent):
        """设置情感 /emotion <情感名|auto|off>"""
        async for item in handle_emotion(self, event):
            yield item

    @filter.command("emotions")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_emotions(self, event: AstrMessageEvent):
        """列出所有支持的情感"""
        async for item in handle_emotions(self, event):
            yield item

    @filter.command("speed")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_speed(self, event: AstrMessageEvent):
        """设置语速 /speed <0.5~2.0>"""
        async for item in handle_speed(self, event):
            yield item

    @filter.command("pitch")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_pitch(self, event: AstrMessageEvent):
        """设置音高 /pitch <-12~+12>"""
        async for item in handle_pitch(self, event):
            yield item

    @filter.command("breath")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_breath(self, event: AstrMessageEvent):
        """开关呼吸声 /breath <on|off>"""
        async for item in handle_breath(self, event):
            yield item

    @filter.command("stress")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_stress(self, event: AstrMessageEvent):
        """开关重音模式 /stress <on|off>"""
        async for item in handle_stress(self, event):
            yield item

    @filter.command("dialect")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_dialect(self, event: AstrMessageEvent):
        """设置方言口音 /dialect <方言名|off>"""
        async for item in handle_dialect(self, event):
            yield item

    @filter.command("volume")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_volume(self, event: AstrMessageEvent):
        """设置音量 /volume <轻声|正常|大声|off>"""
        async for item in handle_volume(self, event):
            yield item

    @filter.command("laughter")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_laughter(self, event: AstrMessageEvent):
        """开关笑声 /laughter <on|off>"""
        async for item in handle_laughter(self, event):
            yield item

    @filter.command("pause")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_pause(self, event: AstrMessageEvent):
        """开关停顿模式 /pause <on|off>"""
        async for item in handle_pause(self, event):
            yield item

    @filter.command("preset")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_preset(self, event: AstrMessageEvent):
        """查看/应用预设 /preset [预设名]"""
        async for item in handle_preset(self, event):
            yield item

    @filter.command("presetlist")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_presetlist(self, event: AstrMessageEvent):
        """列出所有预设"""
        async for item in handle_presetlist(self, event):
            yield item

    @filter.command("voice")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_voice(self, event: AstrMessageEvent):
        """查看/切换音色 /voice [音色ID]"""
        async for item in handle_voice(self, event):
            yield item

    @filter.command("voices")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_voices(self, event: AstrMessageEvent):
        """列出所有内置音色"""
        async for item in handle_voices(self, event):
            yield item

    @filter.command("ttsswitch")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_ttsswitch(self, event: AstrMessageEvent):
        """切换 TTS 输出模式 /ttsswitch <default|design|clone>"""
        async for item in handle_ttsswitch(self, event):
            yield item

    @filter.command("voiceclone")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_voiceclone(self, event: AstrMessageEvent):
        """切换克隆风格档案 /voiceclone [档案名]（管理在 WebUI 音色管理）"""
        async for item in handle_voiceclone(self, event):
            yield item

    @filter.command("voicedesign")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_voicedesign(self, event: AstrMessageEvent):
        """切换设计风格档案 /voicedesign [档案名]（管理在 WebUI 音色管理）"""
        async for item in handle_voicedesign(self, event):
            yield item

    @filter.command("ttsformat")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_ttsformat(self, event: AstrMessageEvent):
        """设置音频输出格式 /ttsformat <mp3|wav|ogg>"""
        async for item in handle_ttsformat(self, event):
            yield item

    @filter.command("ttsconfig")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def cmd_ttsconfig(self, event: AstrMessageEvent):
        """查看当前会话 TTS 配置"""
        async for item in handle_ttsconfig(self, event):
            yield item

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
