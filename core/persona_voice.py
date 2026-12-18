# -*- coding: utf-8 -*-
"""人格助手：读取 AstrBot 人格 prompt，编译成声音风格档案。

编译是**按钮触发**的一次性动作：点一次 → LLM 生成 → 用户改 → 保存。
运行时链路完全不读人格，因此零额外延迟、零隐式行为——人格只作为
「生成素材」，产出物保存后即与人格脱钩（仅保留 source_persona_id 溯源）。

一次编译同时产出两条通道的内容，由档案的可用模式决定谁真正生效：
    style_hint          → 预置/克隆音色的 user 控制稿
    design_description  → voicedesign 的音色身份描述（preview_text 为其试听文本）
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Optional

from astrbot.api import logger

from .scene_profile import normalize_style_words

# 官方预置音色（mimo-v2.5-tts），编译时作为候选单约束 LLM 选择
_PRESET_VOICES = "mimo_default / 冰糖 / 茉莉 / 苏打 / 白桦 / Mia / Chloe / Milo / Dean"

COMPILE_PROMPT_FULL = (
    "你是资深语音导演。根据下面的人格设定，为 MiMO TTS 生成一份声音风格档案。\n\n"
    "人格设定：\n{persona}\n\n"
    "只输出一个 JSON 对象，禁止任何解释、禁止 Markdown 代码围栏：\n"
    "{{\n"
    '  "name": "档案名，不超过 10 个字",\n'
    '  "style_hint": "自然语言朗读风格指令，60~110 字。写清说话人的身份感、音色质感、'
    "情绪基调、语速节奏、句间与尾音的处理。写成一段能直接发给 TTS 的表演指令，"
    "不要写成参数罗列，不要出现「语速=1.0」这类写法\",\n"
    '  "design_description": "音色设计描述，1~4 句。涵盖性别与年龄、音色质感、'
    "情绪语气、语速节奏，可加入角色人设与使用场景。不要写混响/回声/EQ 等后期词，"
    '不要用「普通」「正常」这类模糊词",\n'
    '  "preview_text": "试听文本，50~80 字。内容与音色气质吻合，能凸显这个音色的特色，'
    "可直接朗读的成品文字，不含任何标签或舞台指示\",\n"
    f'  "voice": "从 {_PRESET_VOICES} 中选最贴合的一个",\n'
    '  "emotion": "一个情绪词，如 温柔/开心/平静/深沉/活泼/悲伤/严肃/俏皮",\n'
    '  "speed": 0.9,\n'
    '  "pitch": 0,\n'
    '  "director_character": "导演场景的角色身份，1 句、30 字内，贴合人格，不写身体动作",\n'
    '  "director_scene": "导演默认场景/语境，1 句、40 字内，可空字符串",\n'
    '  "director_guidance": "导演表演指导，60~120 字，可含语速与顿挫、气声与实声、'
    "咬字肌理要点；不写身体动作，不使用 [] 或 () 标签\",\n"
    '  "director_style_words": ["从 磁性/温柔/深沉/轻快/治愈/清冷 中选 2~4 个风格词"]\n'
    "}}\n\n"
    "规则：\n"
    "1. speed 取 0.5~2.0，pitch 取 -12~12\n"
    "2. style_hint 与 design_description 都要写，必须贴合人格，不要写与人格矛盾的特征\n"
    "3. director_* 是可选导演场景字段（仅 default/克隆/唱歌注入，设计模式不注入）；"
    "写清这个声音在什么语境下怎么表演，不要与 style_hint 重复堆砌同义词\n"
    "4. 不要输出音频标签（如 [轻笑]、(温柔)），标签由插件播报链路决定\n"
    "5. 只输出 JSON"
)

_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)

# 润色只认这三个字段：音频标签由播报链路自己决定，不在录入侧定制。
POLISH_FIELD_LABELS: dict[str, str] = {
    "style_hint": "朗读风格（预置音色与克隆音色都会读）",
    "clone_style_prompt": "克隆补充风格（仅克隆音色读取）",
    "design_description": "音色描述（仅设计音色读取）",
}

POLISH_PROMPT = (
    "你是资深配音导演，负责把下面这段配音风格描述改得更适合 TTS 表演。\n"
    "{persona_block}"
    "待优化字段：\n{fields}\n"
    "要求：\n"
    "1. 保持原意，不要新增与原意冲突的特征\n"
    "2. 写得更具体、有画面感：能听出语速、气口、尾音和情绪变化\n"
    "3. 长度控制在原文上下 20% 以内，单字段不超过 120 字\n"
    "4. 不要写参数（如「语速=1.0」），不要写混响、回声、EQ 这类后期词\n"
    "5. 不要添加任何音频标签，如 [轻笑]、(温柔)——标签由别处决定\n"
    "6. 只输出 JSON 对象，键名与输入一致，不要解释、不要 Markdown 围栏"
)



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


def _normalize_compile_payload(data: dict, persona_id: str) -> dict:
    """把 LLM 输出裁到档案字段；缺失项留空交给用户手填。

    一次编译同时产出两条通道的内容：``style_hint`` 供预置/克隆音色读取，
    ``design_description`` 供设计音色读取，是否启用哪条由档案的可用模式决定。
    """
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

    director_character = str(data.get("director_character", "") or "").strip()[:200]
    director_scene = str(data.get("director_scene", "") or "").strip()[:200]
    director_guidance = str(data.get("director_guidance", "") or "").strip()[:400]
    director_words = normalize_style_words(data.get("director_style_words"), 8)

    payload = {
        "name": name,
        "speed": speed,
        "pitch": pitch,
        "source_persona_id": str(persona_id or "").strip()[:64],
        "style_hint": str(data.get("style_hint", "") or "").strip()[:800],
        "design_description": str(data.get("design_description", "") or "").strip()[:800],
        "preview_text": str(data.get("preview_text", "") or "").strip()[:300],
        "voice": str(data.get("voice", "") or "").strip()[:64],
        "emotion": str(data.get("emotion", "") or "").strip()[:20],
        "director_character": director_character,
        "director_scene": director_scene,
        "director_guidance": director_guidance,
        "director_style_words": director_words,
    }
    return payload


async def resolve_llm_provider_id(plugin, uid: str, override: str = "") -> str:
    """解析要用哪个 LLM：请求显式指定 > 插件配置 > 会话当前 provider。"""
    provider_id = str(override or "").strip()
    if provider_id:
        return provider_id
    provider_id = str(plugin.config.persona_llm_provider or "").strip()
    if provider_id:
        return provider_id
    try:
        return str(await plugin.context.get_current_chat_provider_id(uid) or "")
    except Exception:
        return ""


async def _generate_text(plugin, provider_id: str, prompt: str) -> str:
    """单轮裸调用：不传 system_prompt / contexts，避免继承会话上下文。"""
    resp = await plugin.context.llm_generate(
        chat_provider_id=provider_id,
        prompt=prompt,
    )
    return (resp.completion_text or "").strip()


async def compile_voice_profile(
    plugin,
    *,
    persona_id: str = "",
    raw_prompt: str = "",
    uid: str = "",
    provider_id: str = "",
) -> dict:
    """调一次 LLM，把人格 prompt 编译成声音风格档案草稿。

    返回 {"profile": {...}} 或 {"error": "..."}。一次同时产出朗读风格
    （预置/克隆音色读）与音色描述（设计音色读）两条通道的内容，
    ``provider_id`` 非空时覆盖配置里的默认模型，供 WebUI 自选。
    """
    persona_text = str(raw_prompt or "").strip()
    used_persona_id = str(persona_id or "").strip()
    if used_persona_id:
        persona_text = await get_persona_system_prompt(
            plugin, used_persona_id
        ) or persona_text
    persona_text = persona_text[:4000]
    if not persona_text:
        return {"error": "缺少人格内容：请选择人格或填写提示词"}

    provider_id = await resolve_llm_provider_id(plugin, uid, provider_id)
    if not provider_id:
        return {"error": "未找到可用的 LLM Provider，请在配置中指定"}

    prompt = COMPILE_PROMPT_FULL.replace("{persona}", persona_text)
    timeout = max(0.0, float(plugin.config.persona_compile_timeout or 0))

    async def _call() -> str:
        return await _generate_text(plugin, provider_id, prompt)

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
    profile = _normalize_compile_payload(data, used_persona_id)
    if not any(
        str(profile.get(k, "") or "").strip()
        for k in ("style_hint", "design_description")
    ):
        return {"error": "模型未生成风格内容，请重试"}
    return {"profile": profile}


async def polish_profile_text(
    plugin,
    *,
    texts: dict,
    persona_id: str = "",
    uid: str = "",
    provider_id: str = "",
) -> dict:
    """润色用户已经写好的风格文本，返回同键的新文本（不落库）。

    与 compile 的区别：compile 是从人格生成整张表，这里只改写手里这段字，
    所以人格是可选参考；音频标签一律不碰。
    """
    fields: dict[str, str] = {}
    for key, value in (texts or {}).items():
        if key not in POLISH_FIELD_LABELS:
            continue
        text = str(value or "").strip()
        if text:
            fields[key] = text[:800]
    if not fields:
        return {"error": "先填一段风格文本再优化"}

    persona_text = ""
    if str(persona_id or "").strip():
        persona_text = await get_persona_system_prompt(plugin, str(persona_id).strip())
    persona_block = f"人格参考（用于对齐语气，不要照抄）：\n{persona_text[:2000]}\n\n" if persona_text else ""

    blocks = [
        f"### {POLISH_FIELD_LABELS[key]}\n键名: {key}\n原文: {text}"
        for key, text in fields.items()
    ]
    prompt = POLISH_PROMPT.replace("{persona_block}", persona_block).replace(
        "{fields}", "\n\n".join(blocks)
    )

    provider_id = await resolve_llm_provider_id(plugin, uid, provider_id)
    if not provider_id:
        return {"error": "未找到可用的 LLM Provider，请在配置中指定"}

    timeout = max(0.0, float(plugin.config.persona_compile_timeout or 0))

    async def _call() -> str:
        return await _generate_text(plugin, provider_id, prompt)

    try:
        if timeout > 0:
            raw = await asyncio.wait_for(_call(), timeout=timeout)
        else:
            raw = await _call()
    except asyncio.TimeoutError:
        return {"error": f"优化超时（{timeout}s），请重试或换用更快的模型"}
    except Exception as e:
        return {"error": f"LLM 调用失败: {e}"}

    data = _extract_json(raw)
    if not data:
        logger.warning("MiMO TTS: polish produced non-JSON output: %.200s", raw)
        return {"error": "模型未返回有效 JSON，请重试"}

    polished: dict[str, str] = {}
    for key in fields:
        value = str(data.get(key, "") or "").strip()[:800]
        if value:
            polished[key] = value
    if not polished:
        return {"error": "模型没有返回可用文本，已保留原文"}
    return {"fields": polished}

