# -*- coding: utf-8 -*-
"""自然语言触发唱歌：正则快路径（方案 B）+ LLM 工具兜底（方案 A）。

两路天然互斥：正则命中即 stop_event，LLM 管线不再执行；
正则未命中的自由措辞由 LLM 工具解析兜底（sing-mode-feature.md §12）。
"""

from __future__ import annotations

import asyncio
import re
import time

from astrbot.api.event import AstrMessageEvent, MessageChain

from ..core.adaptive_tts import CONTENT_EXPLICIT_SING
from ..core.synthesis_request import TTSRequest
from ._helpers import send_audio

NL_SING_STYLE_RE = re.compile(
    r"^(?:请)?用(?P<style>[\u4e00-\u9fffA-Za-z0-9_\-\.\u00b7]{1,24})的(?:声线|声音|嗓音|音色)(?:来)?唱(?P<lyrics>.+)$",
    re.IGNORECASE,
)
NL_SING_BARE_RE = re.compile(r"^(?:请)?唱(?:一首|一段)?(?P<lyrics>.+)$")

# 歌词长度上限（与 /sing 链路一致的输入卫生）
_NL_LYRICS_MAX = 500


def match_style(plugin, style_name: str):
    """风格名解析层（§12.5）：返回 ("profile", 档案dict) / ("group", 组dict) / (None, None)。"""
    from ..core.voice_profile import find_profile_by_name_or_id

    name = str(style_name or "").strip()
    if not name:
        return None, None
    prof = find_profile_by_name_or_id(plugin.config.voice_profiles, name)
    if prof:
        return "profile", prof
    group = plugin.config.find_sing_style_by_name(name)
    if group:
        return "group", group
    return None, None


def build_sing_overrides(
    plugin, style_name: str, free_as_prompt: bool
) -> tuple[dict, str]:
    """构造唱歌 overrides。

    free_as_prompt=True 时（LLM 工具路径），未命中档案/组的风格词
    降级为一次性提示词（如「温柔甜美」→ sing_prompt_override）。
    """
    from ..core.voice_profile import sing_overrides_from_profile

    overrides: dict = {"sing": True}
    kind, hit = match_style(plugin, style_name)
    if kind == "profile":
        overrides.update(sing_overrides_from_profile(hit))
        return overrides, "档案「%s」" % (hit.get("name") or hit.get("id"))
    if kind == "group":
        overrides["sing_style_override"] = hit["name"]
        return overrides, "风格组「%s」" % hit["name"]
    raw = str(style_name or "").strip()
    if free_as_prompt and raw:
        overrides["sing_prompt_override"] = raw[:200]
        return overrides, "自由风格「%s」" % raw[:20]
    return overrides, "默认链路"


def check_cooldown(plugin, uid: str) -> tuple[bool, float]:
    """会话级冷却检查，返回 (是否放行, 剩余秒数)。"""
    cooldown = plugin.config.nl_sing_cooldown
    last = plugin._nl_sing_last.get(uid, 0.0)
    elapsed = time.time() - last
    if cooldown and elapsed < cooldown:
        return False, cooldown - elapsed
    return True, 0.0


async def handle_nl_sing(plugin, event: AstrMessageEvent) -> None:
    """正则快路径：唤醒消息匹配「用X的声线唱<歌词>」等句式时直接演唱（零 LLM 依赖）。"""
    if not plugin.config.nl_sing_enabled:
        return
    if not getattr(event, "is_wake", False):
        return
    text = str(event.message_str or "").strip()
    if not text or text.startswith("/"):
        return

    m = NL_SING_STYLE_RE.match(text)
    style_name = ""
    if m:
        style_name = m.group("style").strip()
        lyrics = m.group("lyrics").strip()
    else:
        mb = NL_SING_BARE_RE.match(text)
        if not mb:
            return
        lyrics = mb.group("lyrics").strip()
        # 无风格名句式防误触：内容太短或疑问句（"你会唱歌吗"类）不触发
        if len(lyrics) < 4 or lyrics.rstrip().endswith(("？", "?", "吗", "呢")):
            return

    lyrics = lyrics.strip("\"'“”‘’ \u3000")
    if len(lyrics) < 2:
        return

    uid, _ = plugin._get_event_settings(event)

    ok, remain = check_cooldown(plugin, uid)
    if not ok:
        event.stop_event()
        await event.send(
            MessageChain().message("唱歌冷却中，请约 %d 秒后再试" % max(1, int(remain)))
        )
        return

    # 快路径严格模式：未命中档案/风格组直接提示（不猜测意图）
    if style_name:
        kind, _hit = match_style(plugin, style_name)
        if kind is None:
            event.stop_event()
            names = "、".join(
                (p.get("name") or p.get("id") or "").strip()
                for p in plugin.config.voice_profiles
            )
            groups = "、".join(s["name"] for s in plugin.config.sing_styles)
            parts = []
            if names:
                parts.append("可用档案：" + names)
            if groups:
                parts.append("可用风格组：" + groups)
            await event.send(
                MessageChain().message(
                    "未找到风格档案或风格组「%s」。%s"
                    % (
                        style_name,
                        "；".join(parts)
                        if parts
                        else "可在 Voice Studio「音色与风格档案」新建档案，或在插件配置「唱歌优化」添加风格组。",
                    )
                )
            )
            return
    overrides, _desc = build_sing_overrides(plugin, style_name, free_as_prompt=False)

    event.stop_event()
    plugin._nl_sing_last[uid] = time.time()
    await _sing_and_send(plugin, event, lyrics, uid, overrides)


async def handle_nl_sing_tool(
    plugin, event: AstrMessageEvent, style: str, lyrics: str
) -> str:
    """LLM 工具兜底路径：自由措辞由 LLM 解析为 (style, lyrics) 后调用。

    立即返回、后台合成（避免阻塞 agent 循环数十秒）；
    未命中的风格名降级为一次性提示词。必须返回 str（llm_tool 规范）。
    """
    if not plugin.config.nl_sing_enabled or not plugin.config.nl_sing_tool:
        return "唱歌功能未开启。"
    lyrics = str(lyrics or "").strip()[:_NL_LYRICS_MAX]
    style = str(style or "").strip()[:50]
    if len(lyrics) < 2:
        return "歌词为空，无法演唱。"

    uid, _ = plugin._get_event_settings(event)

    ok, remain = check_cooldown(plugin, uid)
    if not ok:
        return "唱歌冷却中，请约 %d 秒后再试。" % max(1, int(remain))

    overrides, desc = build_sing_overrides(plugin, style, free_as_prompt=True)
    plugin._nl_sing_last[uid] = time.time()
    preview = lyrics[:20] + ("…" if len(lyrics) > 20 else "")
    asyncio.create_task(_sing_and_send(plugin, event, lyrics, uid, overrides))
    return "正在演唱（%s）：%s" % (desc, preview)


async def _sing_and_send(plugin, event, lyrics: str, uid: str, overrides: dict) -> None:
    """后台合成并发送音频。"""
    try:
        audio_path = await plugin._synthesize(
            TTSRequest(
                text=lyrics,
                uid=uid,
                content_type=CONTENT_EXPLICIT_SING,
                settings_override=overrides,
                source="nl_sing",
            )
        )
        if not await send_audio(event, audio_path):
            await event.send(MessageChain().message("唱歌合成失败。"))
    except Exception as e:
        await event.send(MessageChain().message("! %s" % e))
