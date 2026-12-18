# -*- coding: utf-8 -*-
"""WebUI API：插件运行日志查询与统计。"""

from __future__ import annotations

from ..core.log_reader import AstrBotLogReader


def _get_log_reader(plugin) -> AstrBotLogReader:
    reader = getattr(plugin, "log_reader", None)
    if isinstance(reader, AstrBotLogReader):
        return reader
    reader = AstrBotLogReader()
    plugin.log_reader = reader
    return reader


def _parse_bool_flag(raw) -> bool:
    return str(raw or "").strip().lower() in ("1", "true", "yes", "on")


async def api_get_logs(plugin):
    from astrbot.api.web import json_response, request

    q = request.query
    tab = str(q.get("tab", "synth") or "synth").strip().lower()
    mode = str(q.get("mode", "") or "").strip().lower()
    source = str(q.get("source", "") or "").strip().lower()
    uid = str(q.get("uid", "") or "").strip()
    keyword = str(q.get("q", "") or "").strip()
    level = str(q.get("level", "") or "").strip().upper()
    include_debug = _parse_bool_flag(q.get("include_debug", ""))
    try:
        limit = max(1, min(int(q.get("limit", 100) or 100), 300))
    except (ValueError, TypeError):
        limit = 100
    try:
        window_hours = max(1.0, min(float(q.get("window_hours", 24) or 24), 168.0))
    except (ValueError, TypeError):
        window_hours = 24.0

    reader = _get_log_reader(plugin)
    payload = reader.query(
        tab=tab,
        mode=mode,
        source=source,
        uid=uid,
        q=keyword,
        level=level,
        include_debug=include_debug,
        limit=limit,
        window_hours=window_hours,
    )
    return json_response(payload)


async def api_log_stats(plugin):
    from astrbot.api.web import json_response, request

    try:
        window_hours = max(
            1.0, min(float(request.query.get("window_hours", 24) or 24), 168.0)
        )
    except (ValueError, TypeError):
        window_hours = 24.0
    reader = _get_log_reader(plugin)
    return json_response(reader.get_stats(window_hours=window_hours))
