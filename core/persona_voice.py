# -*- coding: utf-8 -*-
"""人格助手：读取 AstrBot 人格 prompt，编译成声音风格档案。

编译是**按钮触发**的一次性动作：点一次 → LLM 生成 → 用户改 → 保存。
运行时链路完全不读人格，因此零额外延迟、零隐式行为——人格只作为
「生成素材」，产出物保存后即与人格脱钩（仅保留 source_persona_id 溯源）。

编译出的文本有两条去向，对应 MiMO 的两条 user 消息通道：
    target="style"  → style_hint（自然语言风格指令，预置/克隆音色用）
    target="design" → design_description + preview_text（voicedesign 用）
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Optional

from astrbot.api import logger

# 官方预置音色（mimo-v2.5-tts），编译时作为候选单约束 LLM 选择
_PRESET_VOICES = "mimo_default / 冰糖 / 茉莉 / 苏打 / 白桦 / Mia / Chloe / Milo / Dean"

COMPILE_PROMPT_STYLE = (
    "你是资深语音导演。根据下面的人格设定，为 MiMO TTS 生成一份声音风格档案。\n\n"
    "人格设定：\n{persona}\n\n"
    "只输出一个 JSON 对象，禁止任何解释、禁止 Markdown 代码围栏：\n"
    "{{\n"
    '  "name": "档案名，不超过 10 个字",\n'
    '  "style_hint": "自然语言风格指令，60~110 字。写清说话人的身份感、音色质感、'
    "情绪基调、语速节奏、句间与尾音的处理。写成一段能直接发给 TTS 的表演指令，"
    "不要写成参数罗列，不要出现「语速=1.0」这类写法\",\n"
    f'  "voice": "从 {_PRESET_VOICES} 中选最贴合的一个",\n'
    '  "emotion": "一个情绪词，如 温柔/开心/平静/深沉/活泼/悲伤/严肃/俏皮",\n'
    '  "speed": 0.9,\n'
    '  "pitch": 0,\n'
    '  "audio_tags": "最多 2 个 MiMO 音频标签，如 [轻笑] [叹气]，不需要就留空字符串"\n'
    "}}\n\n"
    "规则：\n"
    "1. speed 取 0.5~2.0，pitch 取 -12~12\n"
    "2. style_hint 必须贴合人格，不要写与人格矛盾的特征\n"
    "3. 只输出 JSON"
)

COMPILE_PROMPT_DESIGN = (
    "你是音色设计师。根据下面的人格设定，为 MiMo voicedesign 生成音色描述与试听文本。\n\n"
    "人格设定：\n{persona}\n\n"
    "只输出一个 JSON 对象，禁止任何解释、禁止 Markdown 代码围栏：\n"
    "{{\n"
    '  "name": "音色名，不超过 10 个字",\n'
    '  "design_description": "音色设计描述，1~4 句。涵盖性别与年龄、音色质感、'
    "情绪语气、语速节奏，可加入角色人设与使用场景。不要写混响/回声/EQ 等后期词，"
    '不要用「普通」「正常」这类模糊词",\n'
    '  "preview_text": "试听文本，50~80 字。内容与音色气质吻合，能凸显这个音色的特色，'
    "可直接朗读的成品文字，不含任何标签或舞台指示\",\n"
    '  "speed": 0.95,\n'
    '  "pitch": 0\n'
    "}}\n\n"
    "规则：\n"
    "1. design_description 直接写描述本身，不要写「这个音色是……」\n"
    "2. preview_text 必须短小精悍、有画面感，让听者一句话听出音色个性\n"
    "3. speed 取 0.5~2.0，pitch 取 -12~12\n"
    "4. 只输出 JSON"
)

_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)


def _extract_json(text: str) -> Optional[dict]:
    """从 LLM 输出里抠出 JSON 对象；容忍围栏与前后说明文字。"""
    text = (text or "").strip()
    if not text:
        return None
    for candidate in (text, text.strip("`")):
        try:
            data = json.loads(candidate)
            return data if isinstance(data, dict) else None
        except (json.JSONDecodeError, ValueError):
            continue
    match = _JSON_BLOCK_RE.search(text)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except (json.JSONDecodeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _persona_field(persona: Any, *names: str) -> str:
    """兼容 Persona 对象 / dict 两种形态读字段。"""
    for name in names:
        if isinstance(persona, dict):
            value = persona.get(name)
        else:
            value = getattr(persona, name, None)
        if value:
            return str(value)
    return ""


async def list_personas(plugin) -> list[dict]:
    """列出 AstrBot 全部人格（id、名称、prompt 预览）。"""
    pm = getattr(plugin.context, "persona_manager", None)
    if pm is None:
        return []
    try:
        personas = await pm.get_all_personas()
    except Exception as e:
        logger.warning("MiMO TTS: failed to list personas: %s", e)
        return []
    out = []
    for persona in personas or []:
        pid = _persona_field(persona, "persona_id", "id")
        if not pid:
            continue
        prompt = _persona_field(persona, "system_prompt", "prompt")
        out.append(
            {
                "persona_id": pid,
                "name": _persona_field(persona, "name") or pid,
                "prompt_preview": prompt[:120],
                "prompt_length": len(prompt),
            }
        )
    return out


async def get_persona_system_prompt(plugin, persona_id: str) -> str:
    """取指定人格的 system_prompt；找不到返回空串。"""
    persona_id = str(persona_id or "").strip()
    if not persona_id:
        return ""
    pm = getattr(plugin.context, "persona_manager", None)
    if pm is None:
        return ""
    try:
        persona = await pm.get_persona(persona_id)
    except Exception as e:
        logger.warning("MiMO TTS: failed to get persona %s: %s", persona_id, e)
        return ""
    return _persona_field(persona, "system_prompt", "prompt")


async def resolve_session_persona(plugin, uid: str) -> dict:
    """解析某个会话当前生效的人格；未绑定或取不到时返回空档案。

    链路：user_state 里的 umo → 当前对话 id → conv.persona_id → persona。
    """
    empty = {"persona_id": "", "name": "", "prompt_preview": ""}
    umo = str(plugin.user_state.user_umo.get(uid, "") or "").strip()
    if not umo:
        return empty
    conv_mgr = getattr(plugin.context, "conversation_manager", None)
    pm = getattr(plugin.context, "persona_manager", None)
    if conv_mgr is None or pm is None:
        return empty
    try:
        conv_id = await conv_mgr.get_curr_conversation_id(umo)
        if not conv_id:
            return empty
        conv = await conv_mgr.get_conversation(umo, conv_id)
        persona_id = str(getattr(conv, "persona_id", "") or "") if conv else ""
        if not persona_id:
            return empty
        prompt = await get_persona_system_prompt(plugin, persona_id)
        if not prompt:
            return empty
        name = persona_id
        try:
            persona = await pm.get_persona(persona_id)
            name = _persona_field(persona, "name") or persona_id
        except Exception:
            pass
        return {
            "persona_id": persona_id,
            "name": name,
            "prompt_preview": prompt[:120],
        }
    except Exception as e:
        logger.debug("MiMO TTS: resolve session persona failed uid=%s: %s", uid, e)
        return empty


def _normalize_compile_payload(data: dict, target: str, persona_id: str) -> dict:
    """把 LLM 输出裁到档案字段；缺失项留空交给用户手填。"""
    name = str(data.get("name", "") or "").strip()[:50]
    speed = data.get("speed")
    try:
        speed = round(float(speed), 2)
        if not 0.5 <= speed <= 2.0:
            speed = 1.0
    except (TypeError, ValueError):
        speed = 1.0
    pitch = data.get("pitch")
    try:
        pitch = max(-12, min(12, int(round(float(pitch)))))
    except (TypeError, ValueError):
        pitch = 0

    payload = {
        "name": name,
        "speed": speed,
        "pitch": pitch,
        "source_persona_id": str(persona_id or "").strip()[:64],
    }
    if target == "design":
        payload["design_description"] = str(
            data.get("design_description", "") or ""
        ).strip()[:800]
        payload["preview_text"] = str(data.get("preview_text", "") or "").strip()[:300]
    else:
        payload["style_hint"] = str(data.get("style_hint", "") or "").strip()[:800]
        voice = str(data.get("voice", "") or "").strip()[:64]
        payload["voice"] = voice
        payload["emotion"] = str(data.get("emotion", "") or "").strip()[:20]
        payload["clone_audio_tags"] = str(data.get("audio_tags", "") or "").strip()[:200]
    return payload


async def compile_voice_profile(
    plugin,
    *,
    persona_id: str = "",
    raw_prompt: str = "",
    target: str = "style",
    uid: str = "",
) -> dict:
    """调一次 LLM，把人格 prompt 编译成声音风格档案草稿。

    返回 {"profile": {...}} 或 {"error": "..."}。target 决定走 style 还是
    design 通道；两者对应 MiMo 的两条 user 消息用途（见模块 docstring）。
    """
    target = "design" if str(target).strip().lower() == "design" else "style"
    persona_text = str(raw_prompt or "").strip()
    used_persona_id = str(persona_id or "").strip()
    if used_persona_id:
        persona_text = await get_persona_system_prompt(
            plugin, used_persona_id
        ) or persona_text
    persona_text = persona_text[:4000]
    if not persona_text:
        return {"error": "缺少人格内容：请选择人格或填写提示词"}

    provider_id = str(plugin.config.persona_llm_provider or "").strip()
    if not provider_id:
        try:
            provider_id = await plugin.context.get_current_chat_provider_id(uid)
        except Exception:
            provider_id = ""
    if not provider_id:
        return {"error": "未找到可用的 LLM Provider，请在配置中指定"}

    tpl = COMPILE_PROMPT_DESIGN if target == "design" else COMPILE_PROMPT_STYLE
    prompt = tpl.replace("{persona}", persona_text)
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
        return {"error": f"编译超时（{timeout}s），请重试或换用更快的模型"}
    except Exception as e:
        return {"error": f"LLM 调用失败: {e}"}

    data = _extract_json(raw)
    if not data:
        logger.warning("MiMO TTS: persona compile produced non-JSON output: %.200s", raw)
        return {"error": "模型未返回有效 JSON，请重试"}
    profile = _normalize_compile_payload(data, target, used_persona_id)
    if not any(
        str(profile.get(k, "") or "").strip()
        for k in ("style_hint", "design_description")
    ):
        return {"error": "模型未生成风格内容，请重试"}
    return {"profile": profile}
