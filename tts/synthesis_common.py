# -*- coding: utf-8 -*-
"""合成层共享纯函数：模式归一化、提示词拼接、克隆音频标签注入。"""

from __future__ import annotations

import re
from typing import Optional


def normalize_tts_mode(mode: Optional[str]) -> str:
    """Normalize TTS mode string to canonical form."""
    mapping = {
        "default": "default",
        "默认": "default",
        "normal": "default",
        "design": "design",
        "设计": "design",
        "voicedesign": "design",
        "clone": "clone",
        "克隆": "clone",
        "voiceclone": "clone",
    }
    return mapping.get(str(mode or "").strip().lower(), "default")


def tts_mode_label(mode: str) -> str:
    """Return human-readable label for TTS mode."""
    return {
        "default": "默认",
        "design": "设计",
        "clone": "克隆",
    }.get(mode, "[未知]")


def merge_prompt_parts(*parts: Optional[str]) -> str:
    """Merge multiple prompt parts with Chinese comma separator."""
    merged: list[str] = []
    for part in parts:
        text = str(part or "").strip().strip("，,")
        if text:
            merged.append(text)
    return "，".join(merged)

_BRACKET_TAG_RE = re.compile(r"(\[[^\[\]]+\]|【[^【】]+】|\([^()]+\)|（[^（）]+）)")


def apply_clone_audio_tags(text: str, audio_tags: str) -> str:
    """将克隆音色音频标签注入 assistant 播报文本开头。

    MiMo-V2.5-TTS 规范要求音频标签控制落在 assistant 消息内容中，
    而非 user 自然语言控制通道：
    - 已带括号的标签（如 ``[轻笑]``、``(温柔)``）按原样前置；
    - 裸词（如 ``温柔 甜美``）包装为 ``(温柔 甜美)`` 前置；
    - 若文本已以相同前缀开头则跳过，避免重复叠加。
    """
    raw_tags = str(audio_tags or "").strip()
    if not raw_tags or not text:
        return text

    bracketed = [m.group(1).strip() for m in _BRACKET_TAG_RE.finditer(raw_tags)]
    remainder = _BRACKET_TAG_RE.sub(" ", raw_tags)
    remainder = re.sub(r"[，、,]+", " ", remainder)
    remainder = re.sub(r"\s+", " ", remainder).strip()

    pieces: list[str] = []
    if remainder:
        pieces.append(f"({remainder})")
    pieces.extend(bracketed)
    prefix = "".join(pieces)
    if not prefix:
        return text
    if text.lstrip().startswith(prefix):
        return text
    return f"{prefix}{text}"
