# -*- coding: utf-8 -*-
"""音色/风格目标解析与 Prompt 构建（TTSSynthesizer 路由 mixin）。

从 tts/synthesis.py 拆出，集中处理音色回退、克隆/设计/唱歌选择与
克隆风格提示词增强；synthesis.py 只保留 Provider 与 do_tts 主流程。
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from astrbot.api import logger

from ..core.constants import MIMO_VOICE_LIST
from ..core.style_lib import (
    extract_style_words,
    match_style_entry_by_name,
    match_style_examples,
    style_words_to_hint,
)
from .prompt_builder import build_control_prompt
from .synthesis_common import merge_prompt_parts, normalize_tts_mode


class VoiceRoutingMixin:
    def resolve_voice(self, voice_id: str) -> str:
        """Resolve voice ID to a valid voice."""
        info = self._voice_manager.get_voice(voice_id)
        if info:
            return voice_id
        for v in MIMO_VOICE_LIST:
            if v["id"] == voice_id:
                return voice_id
        return self._config.get("default_voice", "mimo_default")

    def resolve_design_description(
        self,
        uid: str,
        get_user_settings,
        design_description: Optional[str] = None,
    ) -> str:
        """Resolve the voice design description for the given uid.

        ``design_description``（非空）优先——WebUI 试听一键保存（v2.2.5）
        合成页「设计描述」实时 override，保证"试听的即保存的"；否则回退
        该设计音色 per-voice description（v2.2.9 起从配置
        ``design_style_pool`` 读取——配置面板联动权威数据源，留空 = 用
        全局）> 注册表旧描述（惰性迁移并入池）> 配置 design_voice_description。

        描述可填 style_examples 分类名（方案 A 精确引用），do_tts 设计分支
        自动补全词表提示与画面感例句。
        """
        if str(design_description or "").strip():
            return str(design_description).strip()
        uset = get_user_settings(uid)
        current_voice = self.resolve_voice(uset["voice"])
        # 配置池权威（联动 conf_schema）
        entry = self._config.get_design_pool_entry(current_voice)
        if entry is not None:
            desc = entry.get("description", "").strip()
            if desc:
                return desc
            # 条目存在但描述为空 = 显式清空 → 回退全局
            return self._config.design_voice_description.strip()
        # 惰性迁移：注册表旧描述（/voicedesign 写入）→ 池
        current_voice_info = self._voice_manager.get_voice(current_voice) or {}
        if str(current_voice_info.get("model", "")).lower() == "voicedesign":
            legacy = str(current_voice_info.get("description", "") or "").strip()
            if legacy:
                self._config.upsert_design_pool_entry(current_voice, legacy)
                return legacy
        return self._config.design_voice_description.strip()

    def resolve_synthesis_target(
        self, uid: str, get_user_settings, uset: Optional[dict] = None
    ) -> tuple[str, Optional[str], str, Optional[str]]:
        """Resolve final voice, model, mode, and clone audio path."""
        if uset is None:
            uset = get_user_settings(uid)
        mode = normalize_tts_mode(uset.get("tts_mode", "default"))
        current_voice = self.resolve_voice(uset["voice"])
        current_voice_info = self._voice_manager.get_voice(current_voice) or {}

        if mode == "clone":
            # 风格档案自带的参考音频优先（单轨风格档案模式）；未配置时回退旧注册表
            raw_clone_path = str(uset.get("clone_audio_path", "") or "").strip()
            if raw_clone_path:
                try:
                    resolved_clone = self.resolve_clone_audio_path(raw_clone_path)
                    if resolved_clone.exists() and resolved_clone.is_file():
                        label = (
                            str(uset.get("profile_id", "") or "").strip()
                            or current_voice
                            or "profile_clone"
                        )
                        return (
                            label,
                            self._config.clone_model,
                            mode,
                            str(resolved_clone),
                        )
                except PermissionError:
                    raise
                except Exception:
                    pass
            # 旧注册表兼容兜底（未迁移的老用户仍可正常合成）
            if str(current_voice_info.get("model", "")).lower() == "voiceclone":
                clone_audio_path = self._voice_manager.get_clone_audio_path(
                    current_voice
                )
                if clone_audio_path:
                    return (
                        current_voice,
                        self._config.clone_model,
                        mode,
                        clone_audio_path,
                    )
            clone_voice_id = self._config.clone_voice_id.strip()
            if clone_voice_id:
                clone_audio_path = self._voice_manager.get_clone_audio_path(
                    clone_voice_id
                )
                if clone_audio_path:
                    return (
                        clone_voice_id,
                        self._config.clone_model,
                        mode,
                        clone_audio_path,
                    )
            raise RuntimeError(
                '当前已切换到"克隆"输出，但未找到可用的本地参考音频。请在 WebUI 音色管理（风格档案）上传或选择参考音频。'
            )

        if mode == "design":
            description = self.resolve_design_description(
                uid, get_user_settings, uset.get("design_description")
            )
            if description:
                return "", self._config.design_model, mode, None
            raise RuntimeError(
                '当前已切换到"设计"输出，但未配置 design_voice_description，也未选中带描述的设计音色。'
            )

        custom_model = str(current_voice_info.get("model", "")).lower()
        if custom_model == "voiceclone":
            clone_audio_path = self._voice_manager.get_clone_audio_path(current_voice)
            if clone_audio_path:
                return (
                    current_voice,
                    self._config.clone_model,
                    "clone",
                    clone_audio_path,
                )
            raise RuntimeError(
                f"当前音色 {current_voice} 是克隆音色，但未找到可用参考音频。请重新执行 /voiceclone {current_voice} <音频路径>。"
            )

        if custom_model == "voicedesign":
            description = self.resolve_design_description(
                uid, get_user_settings, uset.get("design_description")
            )
            if description:
                return "", self._config.design_model, "design", None
            raise RuntimeError(
                f"当前音色 {current_voice} 是设计音色，但缺少可用描述文本。请重新执行 /voicedesign {current_voice} <描述>。"
            )

        return current_voice, None, mode, None

    def _map_sing_voice_candidate(self, candidate: str) -> str:
        """唱歌音色候选映射：风格库名 → 该组绑定 voice；预置音色/其他值原样返回。"""
        name = str(candidate or "").strip()
        if not name or any(v["id"] == name for v in MIMO_VOICE_LIST):
            return name
        group = self._config.find_sing_style_by_name(name)
        if group and group.get("voice"):
            return str(group["voice"]).strip()
        return name

    def build_prompt(
        self,
        uid: str,
        get_user_settings,
        emotion_override: Optional[str] = None,
        uset: Optional[dict] = None,
        include_style_hint: bool = True,
    ) -> str:
        """Build the user-role control prompt.

        Args:
            uset: 已合并 settings_override 的设置副本；None 时回读持久化设置。
                  传入合并副本是必须的：否则 /mimo_say、WebUI 的单次参数
                  覆盖不会进入控制提示词（v2.1.2 修复）。
            include_style_hint: design 模式自带 design_description 定义音色与风格，
                  需跳过写给预置/克隆用的 style_hint，避免双重指令污染音色。
        """
        if uset is None:
            uset = get_user_settings(uid)
        style = (
            str(uset.get("style_hint") or self._config.style_hint or "")
            if include_style_hint
            else ""
        )
        return build_control_prompt(
            emotion=emotion_override
            if emotion_override is not None
            else (uset["emotion"] or None),
            speed=uset["speed"],
            pitch=uset["pitch"],
            breath=uset["breath"],
            sing=False,
            stress=uset["stress"],
            laughter=uset["laughter"],
            pause=uset["pause"],
            dialect=uset["dialect"],
            volume=uset["volume"],
            style_hint=style or None,
        )

    def resolve_clone_style_prompt(self, voice_id: str, override: str = "") -> str:
        """Resolve the clone style control text for the given voice.

        ``override``（非空）优先——WebUI 试听一键保存（v2.2.6）合成页
        「克隆音色风格控制」实时 override（仅本次合成不落库），保证"试听的
        即保存的"；否则回退该克隆音色 per-voice style_prompt（v2.2.8 起
        从配置 ``clone_style_pool`` 读取——配置面板联动权威数据源）>
        配置 clone_style_prompt。

        兼容迁移：pool 无该音色但注册表旧条目（v2.2.7 写入的
        style_prompt）存在时，惰性并入 pool（config 联动）并返回。
        """
        if str(override or "").strip():
            return str(override).strip()
        entry = self._config.get_clone_pool_entry(voice_id)
        if entry is not None:
            value = entry.get("style", "").strip()
            if value:
                return value
            # 条目存在但风格为空 = 显式清空 → 回退全局（与"留空=用全局"一致）
            return self._config.clone_style_prompt.strip()
        # 惰性迁移：v2.2.7 registry per-voice 旧数据 → pool
        info = self._voice_manager.get_voice(voice_id) or {}
        if str(info.get("model", "")).lower() == "voiceclone":
            legacy = str(info.get("style_prompt", "") or "").strip()
            legacy_tags = str(info.get("audio_tags", "") or "").strip()
            if legacy or legacy_tags:
                self._config.upsert_clone_pool_entry(voice_id, legacy, legacy_tags)
                return legacy
        return self._config.clone_style_prompt.strip()

    def resolve_clone_audio_tags(self, voice_id: str, override: str = "") -> str:
        """Resolve the clone audio tags text for the given voice.

        ``override``（非空）优先——WebUI 试听（v2.2.7）实时 override；
        否则回退该克隆音色 per-voice audio_tags（v2.2.8 起从配置
        ``clone_style_pool`` 读取，联动权威数据源）> 全局 clone_audio_tags。
        """
        if str(override or "").strip():
            return str(override).strip()
        entry = self._config.get_clone_pool_entry(voice_id)
        if entry is not None:
            value = entry.get("audio_tags", "").strip()
            if value:
                return value
            # 条目存在但标签为空 = 显式清空 → 回退全局
            return self._config.clone_audio_tags.strip()
        # 惰性迁移：v2.2.7 registry per-voice 旧数据 → pool
        info = self._voice_manager.get_voice(voice_id) or {}
        if str(info.get("model", "")).lower() == "voiceclone":
            legacy_tags = str(info.get("audio_tags", "") or "").strip()
            legacy_style = str(info.get("style_prompt", "") or "").strip()
            if legacy_tags or legacy_style:
                self._config.upsert_clone_pool_entry(
                    voice_id, legacy_style, legacy_tags
                )
                return legacy_tags
        return self._config.clone_audio_tags.strip()

    def build_clone_prompt(
        self,
        base_prompt: str,
        style_prompt: Optional[str] = None,
        audio_tags: Optional[str] = None,
    ) -> str:
        """Build clone-specific user-role natural language style prompt.

        ``style_prompt`` 为已解析的克隆风格控制文本（调用方
        ``resolve_clone_style_prompt`` 已处理 override > per-voice > 全局
        的回退链）；缺省（None）时回退读全局 clone_style_prompt，显式传空
        字符串表示"无风格增强"（零追加）。

        ``audio_tags`` 保留参数仅为向后兼容：按 MiMo-V2.5-TTS 规范，音频标签
        控制应注入 assistant 播报文本（见 ``apply_clone_audio_tags``），不再写入
        user 控制指令。
        """
        del audio_tags
        if style_prompt is None:
            style_prompt = self._config.clone_style_prompt
        style_prompt = str(style_prompt or "").strip()
        # 风格示例池方案 A（§14.9 P2）：精确等于示例池分类名 → 条目直取
        # （全部 words 词表提示 + 例句注入，与 design 同构）
        entry = match_style_entry_by_name(style_prompt, self._config.style_examples)
        if entry:
            words = [w for w in (entry.get("words") or []) if str(w or "").strip()]
            parts = [style_prompt]
            hint = style_words_to_hint(words)
            if hint:
                parts.append(hint)
            examples = [
                e for e in (entry.get("examples") or []) if str(e or "").strip()
            ][:2]
            if examples:
                parts.append("参考示例：" + "；".join(examples))
            style_prompt = merge_prompt_parts(*parts)
            logger.info(
                "MiMO TTS: clone style entry matched: %s (words=%s, examples=%d)",
                entry.get("name"),
                words,
                len(examples),
            )
        else:
            # 风格词表赋能（v2.2.0）：克隆风格文本中的官方词（温柔/磁性…）
            # 自动提取并追加结构化提示，让服务端以词表语言理解风格
            style_words = extract_style_words(style_prompt)
            if style_words:
                style_prompt = merge_prompt_parts(
                    style_prompt, style_words_to_hint(style_words)
                )
                logger.info("MiMO TTS: clone style words enhanced: %s", style_words)
                # 风格示例池（§14.9 P2）：命中词对应例句并入（零 LLM）
                examples = match_style_examples(
                    style_prompt, self._config.style_examples
                )
                if examples:
                    style_prompt = merge_prompt_parts(
                        style_prompt, "参考示例：" + "；".join(examples)
                    )
                    logger.info("MiMO TTS: clone style examples matched: %s", examples)

        return merge_prompt_parts(base_prompt, style_prompt)

    def resolve_clone_audio_path(self, raw_path: str) -> Path:
        """Resolve reference audio path with path traversal protection."""
        text = str(raw_path or "").strip().strip('"').strip("'")
        if not text:
            return Path(text)

        raw = Path(text)
        plugin_dir = Path(__file__).resolve().parent.parent
        data_clone_dir = self._data_dir / "clone"
        legacy_clone_dir = plugin_dir / "clone"

        allowed_roots: list[Path] = [
            data_clone_dir,
            legacy_clone_dir,
        ]

        candidates: list[Path] = []

        if raw.is_absolute():
            candidates.append(raw)
        else:
            candidates.extend(
                [
                    data_clone_dir / raw,
                    data_clone_dir / raw.name,
                    legacy_clone_dir / raw,
                    legacy_clone_dir / raw.name,
                    raw,
                ]
            )

        for candidate in candidates:
            try:
                resolved = candidate.resolve(strict=False)
                if not resolved.exists():
                    continue
                if any(
                    resolved.is_relative_to(root.resolve())
                    for root in allowed_roots
                    if root.exists()
                ):
                    return resolved
            except Exception:
                continue

        raise PermissionError(
            f"路径 {raw_path!r} 解析后不在允许的克隆音频目录范围内。"
            f"请将参考音频放入: {data_clone_dir}"
        )
