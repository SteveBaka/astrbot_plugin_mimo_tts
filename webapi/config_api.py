# -*- coding: utf-8 -*-
"""WebUI API：健康检查、插件配置读写、情感与常量查询。"""

from __future__ import annotations

from pathlib import Path


def _plugin_version() -> str:
    """Read version from metadata.yaml (plugin root is parent of this file's package)."""
    from ..core.plugin_meta import read_plugin_version

    return read_plugin_version(Path(__file__).resolve().parent.parent)


async def api_health(plugin):
    from astrbot.api.web import json_response

    return json_response({"status": "ok", "version": _plugin_version()})


async def api_get_config(plugin):
    from astrbot.api.web import json_response

    # 先与磁盘/最新对象对齐，避免 WebUI 拿到过期快照
    plugin.config.refresh()
    return json_response({"config": dict(plugin.config._flat)})


async def api_update_config(plugin):
    from astrbot.api.web import json_response, request

    body = await request.json()
    allowed_keys = set(plugin.config._SCHEMA_DEFAULTS.keys())
    patch = {k: v for k, v in (body or {}).items() if k in allowed_keys}
    persisted = plugin.config.bulk_update(patch) if patch else False
    if patch and not persisted:
        return json_response({"error": "配置写入失败（无法保存到磁盘）"}, status_code=500)
    return json_response({"status": "ok", "updated": sorted(patch)})


async def api_list_emotions(plugin):
    from astrbot.api.web import json_response

    from ..core.constants import SUPPORTED_EMOTIONS

    return json_response({"emotions": list(SUPPORTED_EMOTIONS)})


async def api_get_constants(plugin):
    from astrbot.api.web import json_response

    from ..core.constants import (
        MIMO_VOICE_LIST,
        SUPPORTED_AUDIO_FORMATS,
        SUPPORTED_EMOTIONS,
    )

    return json_response(
        {
            "voices": MIMO_VOICE_LIST,
            "emotions": list(SUPPORTED_EMOTIONS),
            "formats": list(SUPPORTED_AUDIO_FORMATS),
        }
    )
