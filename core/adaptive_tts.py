# -*- coding: utf-8 -*-
"""自动配音决策与内容类型常量（Issue #15 / 语音链路三层重构）。

三层模型（详见 ``docs/voice-pipeline-refactor.md``）：
- 输入层：决定内容从哪来（显式朗读 / 显式唱歌 / 创作型 / LLM 回复）。
- 决策层：本模块，只回答「要不要读」，OR 合成出音来源。
- 合成层：按内容类型查适用矩阵，不问触发来源。

出音来源（``adaptive_triggers`` / ``parse_trigger_sources``）：
- ``voice_input``：用户发语音 → 本条 LLM 回复强制出音。
- ``dice``：按 ``probability`` 概率出音（经典行为，Issue #15 兼容选项）。
- ``nl_voice``：显式朗读管路开关（独立监听器，不进自动决策）。

非流式 decorate 与流式 llm_response 都走 ``resolve_tts_active`` 事件级缓存，
保证每条回复只掷一次骰。
"""

from __future__ import annotations

import random
import re
from typing import Any, Iterable

# 出音来源多选项（Dashboard / Studio chips 多选）
TRIGGER_SOURCE_CHOICES = ("voice_input", "nl_voice", "dice")
# 兼容旧键名
ADAPTIVE_TRIGGER_CHOICES = TRIGGER_SOURCE_CHOICES
# 配置存储：list[str]（兼容旧逗号分隔字符串）
_ADAPTIVE_SPLIT_RE = re.compile(r"[\s,，、]+")

# 内容类型：合成层适用矩阵的主键（docs/voice-pipeline-refactor.md §4.2）
CONTENT_EXPLICIT_READ = "explicit_read"
CONTENT_EXPLICIT_SING = "explicit_sing"
CONTENT_CREATIVE = "creative"
CONTENT_LLM_REPLY = "llm_reply"
CONTENT_TYPES = (
    CONTENT_EXPLICIT_READ,
    CONTENT_EXPLICIT_SING,
    CONTENT_CREATIVE,
    CONTENT_LLM_REPLY,
)

# 内容类型 × 合成阀门适用矩阵。
# 键：内容类型；值：(LLM 潤色, 導演注入, 唱歌編排, 模式路由, Markdown 清洗)
# explicit_read 保留导演注入：/direct 后接 /mimo_say 是 README 既有用法，
# 导演只改朗读表现、不改写用户原文，与「显式朗读不润色」不冲突。
VALVE_MATRIX: dict[str, tuple[bool, bool, bool, bool, bool]] = {
    CONTENT_EXPLICIT_READ: (False, True, False, True, True),
    CONTENT_EXPLICIT_SING: (False, True, True, False, False),
    CONTENT_CREATIVE: (True, True, False, True, True),
    CONTENT_LLM_REPLY: (True, True, False, True, True),
}


def valves_for(content_type: str) -> tuple[bool, bool, bool, bool, bool]:
    """返回该内容类型的 (润色, 导演, 唱歌编排, 模式路由, Markdown 清洗)。"""
    return VALVE_MATRIX.get(content_type, VALVE_MATRIX[CONTENT_LLM_REPLY])


def should_warn_double_polish(
    tts_mode: str, optimize_text_preview: bool, voice_polish_enabled: bool
) -> bool:
    """官方 voicedesign 润色与 LLM 音色润色仅在设计模式会叠加。"""
    return (
        str(tts_mode).strip().lower() == "design"
        and bool(optimize_text_preview)
        and bool(voice_polish_enabled)
    )


# NL 语音朗读白名单（严格句首匹配，避免「我想念你」类误触）
NL_VOICE_COMMAND_RE = re.compile(
    r"^(?:请|麻烦|帮忙)?"
    r"(?:"
    r"用语音(?:来)?(?:说|朗读|念)(?:一下)?|"
    r"语音(?:说|朗读|念)(?:一下)?|"
    r"用声音(?:说|朗读|念)(?:一下)?|"
    r"朗读(?:一下)?|"
    r"念一下"
    r")"
    r"(?P<content>.+)$",
    re.IGNORECASE,
)
_NL_CONTENT_MAX = 500
_NL_CONTENT_MIN = 2


def parse_trigger_sources(raw: Any) -> frozenset[str]:
    """归一化出音来源 → 仅含合法值的 frozenset（兼容旧字符串）。"""
    return _parse_sources(raw)


def parse_adaptive_triggers(raw: Any) -> frozenset[str]:
    """兼容旧函数名的别名。"""
    return _parse_sources(raw)


def _parse_sources(raw: Any) -> frozenset[str]:
    if raw is None:
        return frozenset()
    if isinstance(raw, (list, tuple, set, frozenset)):
        items: Iterable[Any] = raw
    else:
        items = _ADAPTIVE_SPLIT_RE.split(str(raw))
    allowed = set(TRIGGER_SOURCE_CHOICES)
    out: set[str] = set()
    for item in items:
        token = str(item or "").strip().lower()
        if token and token in allowed:
            out.add(token)
    return frozenset(out)


def message_has_record(segments: Any) -> bool:
    """顶层消息链是否含语音段（Record）。"""
    if not segments:
        return False
    for seg in segments:
        if seg is None:
            continue
        # 优先精确类型（运行时真 Record）
        try:
            from astrbot.api.message_components import Record

            if isinstance(seg, Record):
                return True
        except Exception:
            pass
        type_name = type(seg).__name__.lower()
        if type_name == "record":
            return True
        # enum / 字符串 type 字段兜底（单测桩、跨版本）
        t = getattr(seg, "type", None)
        if t is not None:
            name = getattr(t, "name", None)
            text = str(name if name is not None else t).lower()
            if "record" in text:
                return True
    return False


def is_voice_input(event: Any) -> bool:
    """用户消息是否为语音输入（含顶层 Record）。"""
    if event is None:
        return False
    msg = getattr(event, "message_obj", None)
    if msg is None:
        return False
    return message_has_record(getattr(msg, "message", None))


def match_nl_voice_command(text: Any) -> str | None:
    """命中 NL 语音朗读白名单时返回待朗读正文，否则 None。"""
    raw = str(text or "").strip()
    if not raw or raw.startswith("/"):
        return None
    m = NL_VOICE_COMMAND_RE.match(raw)
    if not m:
        return None
    content = m.group("content").strip().strip("\"'“”‘’ 　")
    if len(content) < _NL_CONTENT_MIN:
        return None
    return content[:_NL_CONTENT_MAX]


def _session_gates_ok(plugin, uid: str) -> bool:
    """全局 auto_tts + 会话 tts_enabled。"""
    if not plugin.config.get("auto_tts", True):
        return False
    settings = plugin._get_user_settings(uid)
    if not settings.get("tts_enabled", True):
        return False
    return True


def _dice_hit(plugin) -> bool:
    """概率出音来源：p<=0 恒不中，p>=1 恒中，否则掷一次。"""
    probability = plugin.config.probability
    if probability <= 0:
        return False
    if probability >= 1:
        return True
    return random.random() < probability


def nl_voice_enabled(plugin) -> bool:
    """显式朗读管路是否启用（出音来源含 nl_voice）。"""
    return "nl_voice" in parse_trigger_sources(
        getattr(plugin.config, "adaptive_triggers", None)
    )


def should_auto_tts(plugin, event: Any, uid: str) -> bool:
    """自动配音决策：出音来源 OR 合成，语音输入与掷骰可共存。"""
    if not _session_gates_ok(plugin, uid):
        return False

    sources = parse_trigger_sources(plugin.config.adaptive_triggers)
    if "voice_input" in sources and is_voice_input(event):
        return True
    if "dice" in sources and _dice_hit(plugin):
        return True
    return False
