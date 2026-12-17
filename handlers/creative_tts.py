# -*- coding: utf-8 -*-
"""创作型自然语言语音：LLM 工具 ``mimo_story_tts``（Issue #15 链路重构）。

链路：用户自由措辞 → AstrBot LLM 决定调用工具 → 工具立即返回 str
→ 后台由 AstrBot LLM 创作正文 → 写入当前对话历史（仅 LLM 生成内容）
→ 先发文字、再走统一合成阀门润色/导演 → TTS 语音。

不做正则快路径：创作请求的正文在句式之外，正则截获后仍须 LLM 生成，
且「创作 vs 显式朗读」判别歧义大（详见 docs/voice-pipeline-refactor.md §6.1）。
"""

from __future__ import annotations

import asyncio
import re
import time
from typing import Optional

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, MessageChain

from ..core.adaptive_tts import CONTENT_CREATIVE
from ..core.synthesis_request import TTSRequest
from ..core.text_utils import strip_markdown_symbols, strip_tts_tags
from ._helpers import send_audio

_BRIEF_MAX = 300
_STYLE_MAX = 50
_LENGTH_CHOICES = ("short", "medium", "long")
# LLM 工具参数常传中文篇幅词，直接落回 medium 会超出用户预期
_LENGTH_ALIASES = {
    "短": "short",
    "简短": "short",
    "中": "medium",
    "中等": "medium",
    "长": "long",
    "详细": "long",
}
_LENGTH_HINT = {
    "short": "80-120 字，短小紧凑",
    "medium": "100-160 字，完整但紧凑",
    "long": "160-200 字，有起承转合",
}
CREATIVE_PROMPT_DEFAULT = (
    "你是一位专业的有声内容创作者。请根据用户的要求创作一段适合朗读的文本。\n"
    "要求：\n"
    "1. 直接输出正文，不要标题、解释、代码围栏或思考过程\n"
    "2. 内容口语化、适合耳朵听；用标点控制停顿，不要 Markdown 符号\n"
    "3. 开头用一个 (风格) 标签点明整体气质（如 (温柔)）；在语气起伏处插入 "
    "0-2 个音频标签（[轻笑]、[叹气]、[气声]、[停顿] 等），宁缺毋滥；"
    "除这两类标签外不要出现其它括号\n"
    "4. 严格遵守篇幅要求，不要超出\n"
    "5. 不要单独写「语气说明」行，语气用标签和叙事本身表达\n\n"
    "篇幅：{length}\n"
    "用户要求：{brief}"
)

_SENTENCE_END_RE = re.compile(r"[。！？!?…；;]")
_TAG_PAIRS = (("[", "]"), ("(", ")"), ("【", "】"), ("（", "）"))


def _truncate_safe(text: str, limit: int) -> str:
    """截断到 limit 且不切断标签、尽量落在句末。"""
    if limit <= 0 or len(text) <= limit:
        return text
    window = text[:limit]
    cut_at = -1
    for m in _SENTENCE_END_RE.finditer(window):
        cut_at = m.end()
    if cut_at >= limit // 2:
        return window[:cut_at].rstrip()
    for open_ch, close_ch in _TAG_PAIRS:
        if window.rfind(open_ch) > window.rfind(close_ch):
            window = window[: window.rfind(open_ch)]
    return window.rstrip()


def _clamp_length(value: str) -> str:
    token = str(value or "medium").strip().lower()
    if token in _LENGTH_CHOICES:
        return token
    return _LENGTH_ALIASES.get(token, "medium")


def _creative_prompt(config, brief: str, length: str, style: str = "") -> str:
    tpl = str(config.creative_prompt or "").strip() or CREATIVE_PROMPT_DEFAULT
    prompt = tpl.replace("{brief}", brief).replace(
        "{length}", _LENGTH_HINT.get(length, "")
    )
    if style:
        prompt += f"\n风格要求：{style}"
    return prompt


def _check_cooldown(plugin, uid: str) -> tuple[bool, float]:
    cooldown = int(plugin.config.creative_cooldown or 0)
    if cooldown <= 0:
        return True, 0.0
    last = float(getattr(plugin, "_creative_last", {}).get(uid, 0.0))
    remain = cooldown - (time.time() - last)
    return (True, 0.0) if remain <= 0 else (False, remain)


async def _generate_story(
    plugin, umo: str, brief: str, length: str, style: str = ""
) -> Optional[str]:
    """AstrBot LLM 创作正文；失败返回 None（工具不阻塞、失败不发语音）。"""
    provider_id = str(plugin.config.creative_llm_provider or "").strip()
    if not provider_id:
        try:
            provider_id = await plugin.context.get_current_chat_provider_id(umo)
        except Exception:
            logger.warning("MiMO TTS: creative: no chat provider, skip")
            return None
    if not provider_id:
        return None

    async def _call() -> str:
        resp = await plugin.context.llm_generate(
            chat_provider_id=provider_id,
            prompt=_creative_prompt(plugin.config, brief, length, style),
        )
        return str(resp.completion_text or "")

    try:
        timeout = int(plugin.config.creative_timeout or 0)
        raw = (
            await asyncio.wait_for(_call(), timeout=timeout)
            if timeout > 0
            else await _call()
        )
        text = strip_markdown_symbols(raw.strip())
        if not text:
            return None
        return _truncate_safe(text, int(plugin.config.creative_max_chars or 220))
    except asyncio.TimeoutError:
        logger.warning("MiMO TTS: creative generation timeout, skip")
        return None
    except Exception as e:
        logger.warning("MiMO TTS: creative generation failed: %s", e)
        return None


async def _add_message_pair(plugin, umo: str, brief: str, story: str) -> None:
    """把「用户请求 + AstrBot LLM 生成正文」写入当前对话历史（§6.2）。

    仅写入 LLM 生成的实质内容；工具回执、失败提示、润色文本均不写入。
    导入放在函数内，避免测试环境无 AstrBot 完整包时影响工具模块导入。
    """
    try:
        from astrbot.core.agent.message import (
            AssistantMessageSegment,
            TextPart,
            UserMessageSegment,
        )

        conv_mgr = plugin.context.conversation_manager
        cid = await conv_mgr.get_curr_conversation_id(umo)
        if not cid:
            logger.warning("MiMO TTS: creative: no conversation id, history not written")
            return
        await conv_mgr.add_message_pair(
            cid=cid,
            user_message=UserMessageSegment(content=[TextPart(text=brief)]),
            assistant_message=AssistantMessageSegment(content=[TextPart(text=story)]),
        )
        logger.info("MiMO TTS: creative story appended to conversation history")
    except Exception as e:
        logger.warning("MiMO TTS: creative history append failed: %s", e)


async def _create_and_send(
    plugin,
    event: AstrMessageEvent,
    umo: str,
    uid: str,
    brief: str,
    length: str,
    style: str = "",
) -> None:
    story = await _generate_story(plugin, umo, brief, length, style)
    if not story:
        logger.warning("MiMO TTS: creative generation produced no text, skip voice")
        return

    # 创作直出标签时，正文已自带语气；展示与历史都要剥掉标签，
    # 否则用户看到 (温柔)[叹气]、LLM 上下文也会被标签污染。
    inline_tags = bool(plugin.config.creative_inline_tags)
    display = strip_tts_tags(story) if inline_tags else story

    await _add_message_pair(plugin, umo, brief, display)
    await event.send(MessageChain().message(display))

    try:
        if inline_tags:
            tts_text = story
        else:
            tts_text = await plugin._prepare_tts_text(story, uid, CONTENT_CREATIVE)
        audio_path = await plugin._synthesize(
            TTSRequest(
                text=tts_text,
                uid=uid,
                content_type=CONTENT_CREATIVE,
                settings_override={"style_hint": style} if style else None,
                source="creative",
            )
        )
        if await send_audio(event, audio_path):
            logger.info(
                "MiMO TTS: creative voice sent uid=%s chars=%d",
                uid,
                len(display),
            )
        else:
            logger.warning("MiMO TTS: creative TTS returned no audio")
    except Exception as e:
        logger.warning("MiMO TTS: creative TTS failed: %s", e)


async def handle_creative_tool(
    plugin,
    event: AstrMessageEvent,
    brief: str,
    length: str = "medium",
    style: str = "",
) -> str:
    """LLM 工具入口：立即返回 str，创作与合成在后台执行（llm_tool 契约）。"""
    if not plugin.config.creative_enabled:
        return "创作型语音功能未开启。"
    brief = str(brief or "").strip()[:_BRIEF_MAX]
    if len(brief) < 2:
        return "创作要求为空，无法生成语音。"
    length = _clamp_length(length)
    style = str(style or "").strip()[:_STYLE_MAX]

    uid, _ = plugin._get_event_settings(event)
    umo = str(getattr(event, "unified_msg_origin", "") or "")
    ok, remain = _check_cooldown(plugin, uid)
    if not ok:
        return "创作型语音冷却中，请约 %d 秒后再试。" % max(1, int(remain))

    if not hasattr(plugin, "_creative_last"):
        plugin._creative_last = {}
    plugin._creative_last[uid] = time.time()

    preview = brief[:20] + ("…" if len(brief) > 20 else "")
    asyncio.create_task(
        _create_and_send(plugin, event, umo, uid, brief, length, style)
    )
    return "正在创作并合成语音（%s）：%s" % (
        ("风格：" + style) if style else _LENGTH_HINT[length],
        preview,
    )
