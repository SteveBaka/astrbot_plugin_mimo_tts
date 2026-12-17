# -*- coding: utf-8 -*-
"""WebUI API：会话级 TTS 设置列表与读写。"""

from __future__ import annotations

from ..core.constants import SUPPORTED_AUDIO_FORMATS
from ..tts.synthesis import normalize_tts_mode


async def api_list_sessions(plugin):
    from astrbot.api.web import json_response

    sessions = {}
    for uid, settings in plugin.user_state.user_settings.items():
        sessions[uid] = {
            "settings": settings,
            "format": plugin.user_state.user_format.get(uid, ""),
            "effective_format": plugin.user_state.get_effective_audio_format(uid),
            "umo": plugin.user_state.user_umo.get(uid, ""),
        }
    return json_response({"sessions": sessions})


async def api_update_session(plugin):
    from astrbot.api.web import json_response, request

    body = await request.json() or {}
    uid = body.get("uid", "")
    settings = body.get("settings", {})
    if not uid:
        return json_response({"error": "缺少 uid"}, status_code=400)
    allowed = {
        "voice",
        "emotion",
        "speed",
        "pitch",
        "breath",
        "stress",
        "laughter",
        "pause",
        "dialect",
        "volume",
        "tts_mode",
        "tts_enabled",
        "text_enabled",
        "text_async",
        "enable_segmentation",
        "enable_voice_polish",
        "sing_style",
        # 风格档案与风格通道（v2.6.0）：profile_id 非空时档案字段优先
        "style_hint",
        "profile_id",
        "clone_style_prompt",
        "clone_audio_tags",
        "design_description",
    }
    filtered = {k: v for k, v in (settings or {}).items() if k in allowed}
    uset = plugin.user_state.get_settings(uid, normalize_tts_mode)
    uset.update(filtered)
    if "format" in body or "format" in (settings or {}):
        raw_fmt = body.get("format") if "format" in body else (settings or {}).get("format")
        fmt_val = str(raw_fmt or "").strip().lower()
        if fmt_val in SUPPORTED_AUDIO_FORMATS:
            plugin.user_state.user_format[uid] = fmt_val
        elif fmt_val in ("", "global"):
            plugin.user_state.user_format.pop(uid, None)
        else:
            return json_response({"error": f"不支持的音频格式: {fmt_val}"}, status_code=400)
    plugin.user_state.persist()
    return json_response({"status": "ok"})


async def api_delete_session(plugin):
    from astrbot.api.web import json_response, request

    body = await request.json()
    uid = body.get("uid", "")
    if not uid:
        return json_response({"error": "缺少 uid"}, status_code=400)
    plugin.user_state.user_settings.pop(uid, None)
    plugin.user_state.user_format.pop(uid, None)
    plugin.user_state.persist()
    return json_response({"status": "ok"})


async def api_reset_session(plugin):
    from astrbot.api.web import json_response, request

    body = await request.json()
    uid = body.get("uid", "")
    if not uid:
        return json_response({"error": "缺少 uid"}, status_code=400)
    plugin.user_state.restore(uid)
    return json_response({"status": "ok"})
