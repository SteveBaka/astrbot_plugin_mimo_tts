# -*- coding: utf-8 -*-
"""WebUI API：合成工作台即时试听合成。"""

from __future__ import annotations

import base64

from ..core.adaptive_tts import CONTENT_EXPLICIT_READ, CONTENT_EXPLICIT_SING
from ..core.constants import SUPPORTED_AUDIO_FORMATS
from ..core.synthesis_request import TTSRequest


async def api_tts_synthesize(plugin):
    from astrbot.api.web import json_response, request

    body = await request.json()
    text = str(body.get("text", ""))[:5000]
    if not text.strip():
        return json_response({"error": "文本不能为空"}, status_code=400)

    uid = str(body.get("uid", "webui"))[:100]
    synth_source = "preview" if body.get("preview") else "webui"

    overrides = {}
    for key in (
        "emotion",
        "speed",
        "pitch",
        "voice",
        "breath",
        "stress",
        "laughter",
        "pause",
        "dialect",
        "volume",
        "tts_mode",
        "sing",
        "sing_style",
        "design_description",
        "clone_style_prompt",
        "clone_audio_tags",
        "clone_audio_path",
        "profile_id",
        "style_hint",
        "director_sticky",
        "director_pending",
        "tts_stream_synthesis",
    ):
        if key in body and body[key] is not None:
            overrides[key] = body[key]

    emotion_override = None
    if "emotion" in overrides:
        if overrides["emotion"] == "auto":
            emotion_override = None
        elif overrides["emotion"] == "off":
            overrides["emotion"] = ""
        else:
            emotion_override = overrides.pop("emotion")

    try:
        content_type = (
            CONTENT_EXPLICIT_SING if overrides.get("sing") else CONTENT_EXPLICIT_READ
        )
        # 试听页的「润色」是单次请求自带的显式勾选，优先于会话设置与矩阵默认值
        if body.get("voice_polish"):
            text = await plugin._prepare_tts_text(
                text,
                uid,
                content_type,
                polish_enabled=True,
                force_polish=True,
            )
        raw_fmt = str(body.get("format", "") or "").strip().lower()
        fmt_override = raw_fmt if raw_fmt in SUPPORTED_AUDIO_FORMATS else None
        audio_path = await plugin._synthesize(
            TTSRequest(
                text=text,
                uid=uid,
                content_type=content_type,
                emotion_override=emotion_override,
                settings_override=overrides or None,
                format_override=fmt_override,
                source=synth_source,
            )
        )
        if audio_path:
            audio_bytes = audio_path.read_bytes()
            b64 = base64.b64encode(audio_bytes).decode()
            fmt = audio_path.suffix.lstrip(".")
            mime = {
                "wav": "audio/wav",
                "mp3": "audio/mpeg",
                "ogg": "audio/ogg",
                "pcm": "audio/pcm",
            }.get(fmt, "audio/wav")
            last_meta = getattr(getattr(plugin, "synth", None), "last_meta", None) or {}
            meta = {
                "mode": str(last_meta.get("mode") or ""),
                "voice": str(last_meta.get("voice") or ""),
                "format": str(last_meta.get("format") or fmt),
                "profile_name": str(last_meta.get("profile_name") or ""),
                "stream": bool(last_meta.get("stream", False)),
            }
            return json_response(
                {"audio_b64": b64, "format": fmt, "mime": mime, "meta": meta}
            )
        return json_response({"error": "合成失败"}, status_code=500)
    except Exception as e:
        return json_response({"error": str(e)}, status_code=500)
