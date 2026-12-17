# -*- coding: utf-8 -*-
"""合成请求对象：所有入口以同一结构进入合成层（docs/voice-pipeline-refactor.md §5.4）。

请求只携带「读什么、按什么内容类型读」，不携带触发来源——决策层已经
回答过「要不要读」，合成层只按 content_type 查适用矩阵。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .adaptive_tts import CONTENT_LLM_REPLY, VALVE_MATRIX, valves_for


@dataclass(frozen=True)
class TTSRequest:
    text: str
    uid: str
    content_type: str = CONTENT_LLM_REPLY
    emotion_override: Optional[str] = None
    settings_override: Optional[dict] = None
    format_override: Optional[str] = None
    source: str = ""

    def __post_init__(self) -> None:
        if self.content_type not in VALVE_MATRIX:
            object.__setattr__(self, "content_type", CONTENT_LLM_REPLY)

    @property
    def valves(self) -> tuple[bool, bool, bool, bool, bool]:
        return valves_for(self.content_type)


async def prepare_text(
    text: str,
    content_type: str,
    polish_enabled: bool,
    polisher=None,
    force_polish: bool = False,
) -> str:
    """按内容类型矩阵决定是否润色；polisher 由调用方注入，便于单测。

    force_polish 只放开矩阵的默认判定，不绕过 polish_enabled——
    单次请求的显式勾选仍需服从「润色总开关」。
    """
    if not polish_enabled or polisher is None:
        return text
    if not force_polish and not valves_for(content_type)[0]:
        return text
    return await polisher(text)
