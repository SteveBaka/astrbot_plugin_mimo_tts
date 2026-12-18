# -*- coding: utf-8 -*-
"""场景档案 AI 生成：自然语言场景描述 → 场景档案草稿（不落库）。

复用人格助手的 LLM provider 解析与超时配置；产物经 normalize_scene_profile
校验，字段为空时回退描述片段，失败返回 error 由前端提示。
"""

from __future__ import annotations

import asyncio
from typing import Any

from astrbot.api import logger

from .director_llm import extract_json_object
from .persona_voice import resolve_llm_provider_id
from .scene_profile import normalize_scene_profile

SCENE_COMPILE_PROMPT = (
    "你是资深配音导演。请把用户的场景描述整理成 MiMo TTS 导演模式的「场景风格档案」。\n"
    "场景描述：{description}\n\n"
    "只输出一个 JSON 对象，禁止任何解释、禁止 Markdown 代码围栏：\n"
    "{{\n"
    '  "name": "场景名，10 字以内，简短好认",\n'
    '  "character": "角色身份：谁在说话、什么语气感，1 句，30~60 字",\n'
    '  "scene": "场景环境与语境：在哪里、怎样的氛围，1 句，30~60 字",\n'
    '  "guidance": "朗读表演指导，60~120 字，可分「语速与顿挫 / 气声与实声 / 咬字肌理」写；'
    '不写身体动作，不使用 [] 或 () 标签",\n'
    '  "style_words": ["2~4 个风格词，如 温柔、磁性、轻声"]\n'
    "}}\n\n"
    "规则：\n"
    "1. 内容必须贴合用户描述，不要堆砌与描述冲突的特征；\n"
    "2. 全部使用简体中文；\n"
    "3. 不要输出音频标签；\n"
    "4. 只输出 JSON"
)

_DRAFT_FIELDS = ("name", "character", "scene", "guidance", "style_words")


def _normalize_draft(data: dict[str, Any], fallback_name: str) -> dict | None:
    name = str(data.get("name", "") or "").strip()[:50] or fallback_name[:10]
    payload = {
        "id": "__draft__",
        "name": name,
        "character": data.get("character", ""),
        "scene": data.get("scene", ""),
        "guidance": data.get("guidance", ""),
        "style_words": data.get("style_words", []),
    }
    draft = normalize_scene_profile(payload)
    if not draft:
        return None
    return {key: draft[key] for key in _DRAFT_FIELDS}


async def compile_scene_profile(
    plugin,
    *,
    description: str,
    provider_id: str = "",
    uid: str = "webui",
) -> dict:
    """把场景描述编译成场景档案草稿，返回 ``{"profile": {...}}`` 或 ``{"error": ...}``。"""
    text = str(description or "").strip()
    if not text:
        return {"error": "先描述你想要的场景"}
    text = text[:1500]

    provider_id = await resolve_llm_provider_id(plugin, uid, provider_id)
    if not provider_id:
        return {"error": "未找到可用的 LLM Provider，请在配置中指定"}

    prompt = SCENE_COMPILE_PROMPT.replace("{description}", text)
    timeout = max(0.0, float(plugin.config.persona_compile_timeout or 0))

    async def _call() -> str:
        resp = await plugin.context.llm_generate(
            chat_provider_id=provider_id,
            prompt=prompt,
        )
        return (resp.completion_text or "").strip()

    try:
        if timeout > 0:
            raw = await asyncio.wait_for(_call(), timeout=timeout)
        else:
            raw = await _call()
    except asyncio.TimeoutError:
        return {"error": f"生成超时（{timeout}s），请重试或换用更快的模型"}
    except Exception as e:
        return {"error": f"LLM 调用失败: {e}"}

    data = extract_json_object(raw)
    if not data:
        logger.warning("MiMO TTS: scene compile produced non-JSON output: %.200s", raw)
        return {"error": "模型未返回有效 JSON，请重试"}
    draft = _normalize_draft(data, text)
    if not draft:
        return {"error": "模型未生成有效场景内容，请重试"}
    return {"profile": draft}
