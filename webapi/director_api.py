# -*- coding: utf-8 -*-
"""WebUI API：导演模式场景、角色、会话状态解析与应用。"""

from __future__ import annotations

from ._common import _director_uid


async def api_director_scenes(plugin):
    """导演控制台：内置场景 + 角色列表 + 场景档案 + 全局开关状态。"""
    from astrbot.api.web import json_response

    from ..core.director_assets import BUILTIN_SCENES

    scenes = [
        {
            "name": item.get("name", ""),
            "character": item.get("character", ""),
            "scene": item.get("scene", ""),
            "guidance": item.get("guidance", ""),
            "style_words": list(item.get("style_words", ())),
        }
        for item in BUILTIN_SCENES.values()
    ]
    store = getattr(plugin, "director_characters", None)
    characters = store.list_api_items() if store else []
    return json_response(
        {
            "enabled": plugin.config.director_enabled,
            "parse_llm": plugin.config.director_parse_llm,
            "characters_enabled": plugin.config.director_characters_enabled,
            "scenes": scenes,
            "characters": characters,
            "scene_profiles": plugin.config.scene_profiles,
        }
    )


async def api_director_characters(plugin):
    """角色库列表（控制台下拉；与配置池同源）。"""
    from astrbot.api.web import json_response

    store = getattr(plugin, "director_characters", None)
    items = store.list_api_items() if store else []
    return json_response(
        {
            "enabled": plugin.config.director_enabled
            and plugin.config.director_characters_enabled,
            "source": store.source if store else "empty",
            "characters": items,
        }
    )


async def api_director_state(plugin):
    """读取指定 uid 的导演会话状态（双层：pending / sticky + 快照）。"""
    from astrbot.api.web import json_response, request

    from ..core.director_composer import resolve_effective_director
    from ..core.director_package import loads_package
    from ..core.voice_profile import profile_director_package

    uid = _director_uid(request.query.get("uid"))
    uset = plugin._get_user_settings(uid)
    sticky = loads_package(uset.get("director_sticky"))
    pending = loads_package(uset.get("director_pending"))
    profile = plugin.config.get_voice_profile(
        str(uset.get("profile_id", "") or "").strip()
    )
    scene_profiles = plugin.config.scene_profiles
    _pkg, layer = resolve_effective_director(
        uset,
        characters=getattr(plugin, "director_characters", None),
        scene_profiles=scene_profiles,
        profile=profile,
    )
    profile_pkg = (
        profile_director_package(profile, scene_profiles) if profile else None
    )
    snap = uset.get("director_snapshot") or None
    snapshot = None
    if isinstance(snap, dict) and snap:
        snapshot = {
            "voice": str(snap.get("voice") or ""),
            "tts_mode": str(snap.get("tts_mode") or ""),
        }
    return json_response(
        {
            "uid": uid,
            "enabled": plugin.config.director_enabled,
            "effective": layer,
            "profile_id": str(uset.get("profile_id", "") or ""),
            "profile_name": str((profile or {}).get("name") or ""),
            "profile_scene": {
                "scene_name": profile_pkg.scene_name if profile_pkg else "",
                "summary": profile_pkg.summary() if profile_pkg else "",
                "guidance_source": profile_pkg.guidance_source if profile_pkg else "",
                "scene_profile_id": profile_pkg.scene_profile_id if profile_pkg else "",
            }
            if profile_pkg
            else None,
            "pending": {
                "scene_name": pending.scene_name if pending else "",
                "summary": pending.summary() if pending else "",
                "guidance_source": pending.guidance_source if pending else "",
                "character_id": pending.character_id if pending else "",
            }
            if pending
            else None,
            "sticky": {
                "scene_name": sticky.scene_name if sticky else "",
                "summary": sticky.summary() if sticky else "",
                "guidance_source": sticky.guidance_source if sticky else "",
                "character_id": sticky.character_id if sticky else "",
            }
            if sticky
            else None,
            "has_state": bool(pending or sticky),
            "snapshot": snapshot,
            # 兼容旧前端字段：effective 层摘要
            "mode": layer,
            "scene_name": (_pkg.scene_name if _pkg else ""),
            "summary": (_pkg.summary() if _pkg else ""),
            "guidance_source": (_pkg.guidance_source if _pkg else ""),
            "character_id": (_pkg.character_id if _pkg else ""),
        }
    )


async def api_director_parse(plugin):
    """把自由描述解析为 ScenePackage JSON（不写入会话）。"""
    from astrbot.api.web import json_response, request

    from ..core.director_llm import parse_director_with_llm
    from ..core.director_package import dumps_package
    from ..core.director_parser import parse_director_input

    body = await request.json() or {}
    text = str(body.get("text") or "")[:800].strip()
    uid = _director_uid(body.get("uid"))
    if not text:
        return json_response({"error": "缺少场景描述"}, status_code=400)

    pkg = parse_director_input(text)
    if not pkg and plugin.config.director_parse_llm:
        try:
            pkg = await parse_director_with_llm(plugin, text, uid)
        except Exception as e:
            return json_response({"error": f"LLM 解析失败: {e}"}, status_code=500)
    if not pkg:
        return json_response(
            {
                "error": "无法识别该场景",
                "hint": "可用内置场景名、三维稿，或开启 LLM 自由解析后重试",
            }
        , status_code=400)
    payload = dumps_package(pkg)
    if not payload:
        return json_response({"error": "场景过长"}, status_code=400)
    return json_response(
        {
            "payload": payload,
            "scene_name": pkg.scene_name,
            "summary": pkg.summary(),
            "guidance_source": pkg.guidance_source,
        }
    )


async def api_director_apply(plugin):
    """把场景/角色应用到指定 uid 会话（session/once）。控制台主路径。"""
    from astrbot.api.web import json_response, request

    from astrbot.api import logger

    from ..core.director_characters import (
        apply_character_binding,
        character_to_package,
        format_director_applied,
    )
    from ..core.director_llm import parse_director_with_llm
    from ..core.director_package import dumps_package, loads_package
    from ..core.director_parser import parse_director_input
    from ..core.scene_profile import scene_profile_to_package

    if not plugin.config.director_enabled:
        return json_response({"error": "导演模式未启用，请先在插件配置中打开"}, status_code=400)

    body = await request.json() or {}
    uid = _director_uid(body.get("uid"))
    mode = str(body.get("mode") or "session").strip().lower()
    if mode not in ("once", "session"):
        return json_response({"error": "mode 须为 session 或 once"}, status_code=400)

    payload = str(body.get("payload") or "").strip()
    text = str(body.get("text") or "")[:800].strip()
    character_id = str(body.get("character_id") or "").strip()
    scene_profile_id = str(body.get("scene_profile_id") or "").strip()

    pkg = loads_package(payload) if payload else None
    voice_note = ""
    if not pkg and character_id:
        if not plugin.config.director_characters_enabled:
            return json_response({"error": "角色库未启用，请在配置中打开"}, status_code=400)
        store = getattr(plugin, "director_characters", None)
        entry = store.get(character_id) if store else None
        if not entry:
            return json_response({"error": f"未找到角色: {character_id}"}, status_code=400)
        pkg = character_to_package(entry)
        uset = plugin._get_user_settings(uid)
        voice_note = apply_character_binding(plugin, uset, entry)
        logger.info(
            "MiMO TTS: character apply uid=%s id=%s layer=%s voice=%s source=webui",
            uid,
            entry.get("id"),
            "pending" if mode == "once" else "sticky",
            uset.get("voice") or entry.get("voice") or "",
        )
    if not pkg and scene_profile_id:
        scene_entry = plugin.config.get_scene_profile(scene_profile_id)
        if not scene_entry:
            return json_response({"error": f"未找到场景档案: {scene_profile_id}"}, status_code=400)
        pkg = scene_profile_to_package(scene_entry)
        logger.info(
            "MiMO TTS: scene profile apply uid=%s id=%s layer=%s source=webui",
            uid,
            scene_profile_id,
            "pending" if mode == "once" else "sticky",
        )
    if not pkg:
        if not text:
            return json_response(
                {"error": "缺少 payload / character_id / scene_profile_id / text"}
            , status_code=400)
        pkg = parse_director_input(text)
        if not pkg and plugin.config.director_parse_llm:
            try:
                pkg = await parse_director_with_llm(plugin, text, uid)
            except Exception as e:
                return json_response({"error": f"LLM 解析失败: {e}"}, status_code=500)
        if not pkg:
            return json_response({"error": "无法识别该场景"}, status_code=400)

    final_payload = dumps_package(pkg)
    if not final_payload:
        return json_response({"error": "场景过长"}, status_code=400)

    uset = plugin._get_user_settings(uid)
    # 双层：session→sticky，once→pending；互不覆盖
    if mode == "session":
        uset["director_sticky"] = final_payload
    else:
        uset["director_pending"] = final_payload
    plugin._persist_current_state()
    logger.info(
        "MiMO TTS: director set uid=%s layer=%s scene=%s source=%s character_id=%s scene_profile_id=%s origin=webui",
        uid,
        "sticky" if mode == "session" else "pending",
        pkg.scene_name or "(custom)",
        pkg.guidance_source,
        pkg.character_id or "-",
        pkg.scene_profile_id or "-",
    )
    message = format_director_applied(
        plugin,
        pkg,
        mode,
        voice_id=str(uset.get("voice") or ""),
        voice_note=voice_note,
    )
    return json_response(
        {
            "status": "ok",
            "uid": uid,
            "mode": mode,
            "layer": "sticky" if mode == "session" else "pending",
            "summary": pkg.summary(),
            "character_id": pkg.character_id,
            "scene_profile_id": pkg.scene_profile_id,
            "guidance_source": pkg.guidance_source,
            "message": message,
        }
    )


async def api_director_clear(plugin):
    """清除指定 uid 的导演会话状态；有快照且双层清空则恢复进入前音色/模式。

    body 可选 ``layer``：``all``（默认）/ ``sticky`` / ``pending``。
    """
    from astrbot.api.web import json_response, request

    from ..core.director_characters import clear_director_layer

    uid_raw = None
    layer = "all"
    if request.method == "GET":
        uid_raw = request.query.get("uid")
        layer = request.query.get("layer") or "all"
    else:
        body = await request.json() or {}
        uid_raw = body.get("uid")
        layer = body.get("layer") or "all"
    uid = _director_uid(uid_raw)
    layer = str(layer or "all").strip().lower()
    if layer not in ("all", "sticky", "pending"):
        return json_response({"error": "layer 须为 all / sticky / pending"}, status_code=400)

    uset = plugin._get_user_settings(uid)
    result = clear_director_layer(uset, layer)
    plugin._persist_current_state()
    if layer == "all":
        message = "已清除导演场景（常驻 + 一次性）"
    else:
        label = "常驻" if layer == "sticky" else "一次性"
        message = f"已清除导演场景（{label}）"
    if result.get("restored"):
        message += (
            f"；已恢复音色 {result.get('voice') or '—'}"
            f" / 模式 {result.get('tts_mode') or 'default'}"
        )
    return json_response(
        {
            "status": "ok",
            "uid": uid,
            "layer": layer,
            "cleared": result.get("cleared", []),
            "message": message,
            "restored": result.get("restored", False),
        }
    )
