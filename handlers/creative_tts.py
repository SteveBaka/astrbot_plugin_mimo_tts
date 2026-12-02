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
import time
from typing import Optional

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, MessageChain
from astrbot.api.message_components import Record

from ..core.text_utils import strip_markdown_symbols

_BRIEF_MAX = 300
_STYLE_MAX = 50
_LENGTH_CHOICES = ("short", "medium", "long")
_LENGTH_HINT = {
    "short": "100 字以内，短小精悍",
    "medium": "200-300 字，完整但紧凑",
    "long": "400-600 字，有起承转合",
}
CREATIVE_PROMPT_DEFAULT = (
    "你是一位专业的有声内容创作者。请根据用户的要求创作一段适合朗读的文本。\n"
    "要求：\n"
    "1. 直接输出正文，不要标题、解释、代码围栏或思考过程\n"
    "2. 内容口语化、适合耳朵听；用标点控制停顿，不要 Markdown 符号\n"
    "3. 严格遵守篇幅要求，不要超出\n"
    "4. 语气与角色设定融入叙事本身，不要额外写「语气说明」\n\n"
    "篇幅：{length}\n"
    "用户要求：{brief}"
)


def _clamp_length(value: str) -> str:
    token = str(value or "medium").strip().lower()
    return token if token in _LENGTH_CHOICES else "medium"


def _creative_prompt(config, brief: str, length: str) -> str:
    tpl = str(config.creative_prompt or "").strip() or CREATIVE_PROMPT_DEFAULT
    return tpl.replace("{brief}", brief).replace("{length}", _LENGTH_HINT.get(length, ""))


def _check_cooldown(plugin, uid: str) -> tuple[bool, float]:
    cooldown = int(plugin.config.creative_cooldown or 0)
    if cooldown <= 0:
        return True, 0.0
    last = float(getattr(plugin, "_creative_last", {}).get(uid, 0.0))
    remain = cooldown - (time.time() - last)
    return (True, 0.0) if remain <= 0 else (False, remain)


async def _generate_story(
    plugin, umo: str, brief: str, length: str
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
            prompt=_creative_prompt(plugin.config, brief, length),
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
        return text[: int(plugin.config.creative_max_chars or 600)]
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
) -> None:
    story = await _generate_story(plugin, umo, brief, length)
    if not story:
        logger.warning("MiMO TTS: creative generation produced no text, skip voice")
        return

    await _add_message_pair(plugin, umo, brief, story)
    await event.send(MessageChain().message(story))

    try:
        audio_path = await plugin._do_tts(story, uid)
        if audio_path:
            chain = MessageChain()
            chain.chain.append(Record.fromFileSystem(str(audio_path)))
            await event.send(chain)
            logger.info(
                "MiMO TTS: creative voice sent uid=%s chars=%d", uid, len(story)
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
        _create_and_send(plugin, event, umo, uid, brief, length)
    )
    return "正在创作并合成语音（%s）：%s" % (
        ("风格：" + style) if style else _LENGTH_HINT[length],
        preview,
    )
