# -*- coding: utf-8 -*-
"""WebUI API：人格助手、模型列表、风格档案/场景档案与旧数据迁移。"""

from __future__ import annotations

import base64
import re as _re
from pathlib import Path

from ..core.log_reader import PERSONA_PREFIX
from ._common import _cleanup_orphan_avatar, _director_uid, _encode_avatar_data_url


def _profile_write_error_response(plugin, kind: str):
    from astrbot.api.web import json_response

    err = plugin.config.profile_store_error(kind)
    label = "风格" if kind == "voice" else "场景"
    return json_response(
        {"error": f"写入{label}档案数据文件失败{('：' + err) if err else ''}"},
        status_code=500,
    )


async def api_profile_summary(plugin):
    """风格档案分类计数摘要（供 Voice Studio 引擎配置页只读展示）。"""
    from astrbot.api.web import json_response

    profiles = plugin.config.voice_profiles
    counts = {"default": 0, "clone": 0, "design": 0, "sing": 0}
    for p in profiles:
        modes = p.get("modes")
        if not isinstance(modes, list) or not modes:
            modes = ["default"]
        for m in modes:
            if m in counts:
                counts[m] += 1
    return json_response(
        {
            "total": len(profiles),
            "counts": counts,
            "scene_total": len(plugin.config.scene_profiles),
        }
    )


async def api_list_personas(plugin):
    """列出 AstrBot 人格（供 WebUI 选择生成素材）。"""
    from astrbot.api.web import json_response

    from ..core.persona_voice import list_personas

    return json_response({"personas": await list_personas(plugin)})


async def api_compile_persona(plugin):
    """按钮触发：把人格 prompt 编译成声音风格档案草稿（不落库）。

    一次同时产出朗读风格与音色描述两条通道的字段，前端按需取用。
    """
    from astrbot.api.web import json_response, request

    from ..core.persona_voice import compile_voice_profile

    if not plugin.config.persona_enabled:
        return json_response({"error": "人格助手未启用，请先在配置中打开"}, status_code=400)

    from astrbot.api import logger

    body = await request.json() or {}
    uid = str(body.get("uid", "") or "webui")[:100]
    logger.info(
        "%s 编译请求 uid=%s persona=%s",
        PERSONA_PREFIX,
        uid,
        body.get("persona_id") or "-",
    )
    result = await compile_voice_profile(
        plugin,
        persona_id=str(body.get("persona_id", "") or ""),
        raw_prompt=str(body.get("raw_prompt", "") or ""),
        uid=uid,
        provider_id=str(body.get("provider_id", "") or ""),
    )
    if result.get("error"):
        return json_response(result, status_code=400)
    return json_response({"status": "ok", **result})


async def api_list_providers(plugin):
    """列出 AstrBot 里可用的对话模型，供 WebUI 自选生成/润色用的 LLM。"""
    from astrbot.api.web import json_response

    pm = getattr(plugin.context, "provider_manager", None)
    insts = []
    if pm is not None:
        for getter in ("get_insts", "inst_map"):
            value = getattr(pm, getter, None)
            if value is None:
                continue
            try:
                value = value() if callable(value) else value.values()
                insts = list(value or [])
                break
            except Exception:
                continue

    providers = []
    for inst in insts:
        try:
            meta = inst.meta()
        except Exception:
            continue
        ptype = getattr(meta, "provider_type", "")
        ptype = str(getattr(ptype, "value", ptype) or "")
        if ptype and ptype != "chat_completion":
            continue
        pid = str(getattr(meta, "id", "") or "")
        if not pid:
            continue
        providers.append(
            {
                "id": pid,
                "model": str(getattr(meta, "model", "") or ""),
                "type": str(getattr(meta, "type", "") or ""),
            }
        )
    providers.sort(key=lambda item: item["id"])
    fallback_model = ""
    try:
        fallback_model = str(await plugin.context.get_current_chat_provider_id("") or "").strip()
    except Exception:
        fallback_model = ""
    return json_response(
        {
            "providers": providers,
            "default": str(plugin.config.persona_llm_provider or "").strip(),
            "fallback_model": fallback_model,
        }
    )


async def api_polish_persona(plugin):
    """润色档案里已写好的风格文本；只改写传入字段，不落库、不碰音频标签。"""
    from astrbot.api.web import json_response, request

    from ..core.persona_voice import polish_profile_text

    if not plugin.config.persona_enabled:
        return json_response({"error": "人格助手未启用，请先在配置中打开"}, status_code=400)

    body = await request.json() or {}
    texts = body.get("texts") or {}
    if not isinstance(texts, dict):
        return json_response({"error": "texts 必须是对象"}, status_code=400)

    uid = str(body.get("uid", "") or "webui")[:100]
    result = await polish_profile_text(
        plugin,
        texts=texts,
        persona_id=str(body.get("persona_id", "") or ""),
        uid=uid,
        provider_id=str(body.get("provider_id", "") or ""),
    )
    if result.get("error"):
        return json_response(result, status_code=400)
    return json_response({"status": "ok", **result})


async def api_session_persona(plugin):
    """查某会话当前绑定的人格（umo → 对话 → persona）。"""
    from astrbot.api.web import json_response, request

    from ..core.persona_voice import resolve_session_persona

    uid = str(request.query.get("uid", "") or "")[:100]
    return json_response(await resolve_session_persona(plugin, uid))


async def api_list_profiles(plugin):
    """风格档案列表。

    附带 ``usage``、头像 data URL 与克隆参考音频文件名，供前端卡片墙直接渲染。
    """
    from astrbot.api.web import json_response

    from ..core.director_migration import character_migration_status
    from ..core.voice_profile import count_profile_usage

    usage = count_profile_usage(plugin.user_state.user_settings)
    profiles = []
    for p in plugin.config.voice_profiles:
        item = {**p, "usage": usage.get(str(p.get("id", "") or ""), 0)}
        avatar_path = str(p.get("avatar", "") or "").strip()
        if not avatar_path and p.get("voice"):
            legacy = plugin._voice_manager.get_voice(str(p.get("voice"))) or {}
            avatar_path = str(legacy.get("avatar", "") or "").strip()
        avatar_b64, avatar_name = _encode_avatar_data_url(avatar_path)
        if avatar_b64:
            item["avatar_b64"] = avatar_b64
            item["avatar_filename"] = avatar_name

        audio_path = str(p.get("clone_audio_path", "") or "").strip()
        if audio_path:
            audio_obj = Path(audio_path)
            exists = audio_obj.exists() and audio_obj.is_file()
            if not exists:
                fallback = plugin._data_dir / "clone" / audio_obj.name
                if fallback.exists() and fallback.is_file():
                    exists = True
                    audio_obj = fallback
            item["has_clone_audio"] = exists
            item["clone_audio_filename"] = audio_obj.name
        else:
            item["has_clone_audio"] = False
            item["clone_audio_filename"] = ""
        profiles.append(item)
    return json_response(
        {
            "profiles": profiles,
            "legacy_characters": character_migration_status(plugin),
        }
    )


async def api_save_profile(plugin):
    """新增或更新风格档案（引用式：改档案即同步所有引用它的会话）。"""
    from astrbot.api.web import json_response, request

    body = await request.json() or {}
    entry = body.get("profile") or {}
    if not isinstance(entry, dict) or not entry:
        return json_response({"error": "缺少 profile 对象"}, status_code=400)
    raw_clone_path = str(entry.get("clone_audio_path", "") or "").strip()
    if raw_clone_path:
        synth = getattr(plugin, "_synth", None)
        if synth is not None:
            try:
                resolved = synth.resolve_clone_audio_path(raw_clone_path)
                entry = {**entry, "clone_audio_path": str(resolved)}
            except PermissionError as exc:
                return json_response({"error": str(exc)}, status_code=403)
    if not plugin.config.upsert_voice_profile(entry):
        if plugin.config.profile_store_error("voice"):
            return _profile_write_error_response(plugin, "voice")
        return json_response({"error": "档案无效：缺少 id 或字段非法"}, status_code=400)
    return json_response({"status": "ok", "profiles": plugin.config.voice_profiles})


async def api_delete_profile(plugin):
    """删除风格档案；引用它的会话自动回退全局配置。"""
    from astrbot.api.web import json_response, request

    body = await request.json() or {}
    profile_id = str(body.get("profile_id", "") or "")
    existing = plugin.config.get_voice_profile(profile_id)
    if not plugin.config.remove_voice_profile(profile_id):
        if plugin.config.profile_store_error("voice"):
            return _profile_write_error_response(plugin, "voice")
        return json_response({"error": f"未找到档案: {profile_id}"}, status_code=404)
    if existing and existing.get("avatar"):
        _cleanup_orphan_avatar(plugin, str(existing.get("avatar", "")))
    return json_response({"status": "ok"})


async def api_profile_avatar(plugin):
    """上传或移除风格档案的人物头像（png/jpg/webp ≤ 3MB）。"""
    import time as _time

    from astrbot.api.web import json_response, request

    body = await request.json() or {}
    profile_id = str(body.get("profile_id", "") or "").strip()
    existing = plugin.config.get_voice_profile(profile_id) if profile_id else None

    if body.get("remove"):
        old_path = str((existing or {}).get("avatar", "") or body.get("avatar_path", "") or "")
        if existing is not None:
            if not plugin.config.upsert_voice_profile({**existing, "avatar": ""}):
                return _profile_write_error_response(plugin, "voice")
        if old_path:
            _cleanup_orphan_avatar(plugin, old_path)
        return json_response({"status": "ok", "removed": True})

    file_b64 = str(body.get("file_b64", "") or "").strip()
    if not file_b64:
        return json_response({"error": "缺少图片数据"}, status_code=400)
    if len(file_b64) > 4 * 1024 * 1024:
        return json_response({"error": "图片过大（最大约 3MB）"}, status_code=400)
    filename = str(body.get("filename", "avatar.png") or "avatar.png")
    suffix = Path(filename).suffix.lower()
    if suffix not in (".png", ".jpg", ".jpeg", ".webp"):
        return json_response({"error": "仅支持 png/jpg/webp 图片"}, status_code=400)
    try:
        img_bytes = base64.b64decode(file_b64)
    except Exception:
        return json_response({"error": "图片数据 Base64 解码失败"}, status_code=400)

    safe_stem = _re.sub(
        r"[^a-zA-Z0-9_\-\u4e00-\u9fff]", "", profile_id or ""
    ) or f"profile_{int(_time.time() * 1000)}"
    avatar_dir = plugin._data_dir / "avatars"
    avatar_dir.mkdir(parents=True, exist_ok=True)
    save_path = (avatar_dir / f"{safe_stem}{suffix}").resolve()
    save_path.write_bytes(img_bytes)

    old_path = str((existing or {}).get("avatar", "") or "")
    if existing is not None:
        if not plugin.config.upsert_voice_profile(
            {**existing, "avatar": str(save_path)}
        ):
            return _profile_write_error_response(plugin, "voice")
        if old_path and old_path != str(save_path):
            _cleanup_orphan_avatar(plugin, old_path)

    avatar_b64, avatar_name = _encode_avatar_data_url(str(save_path))
    return json_response(
        {
            "status": "ok",
            "avatar_path": str(save_path),
            "avatar_filename": avatar_name,
            "avatar_b64": avatar_b64,
        }
    )


async def api_profile_clone_audio(plugin):
    """上传或校验风格档案的克隆参考音频，落盘 _data_dir/clone/。"""
    import time as _time

    from astrbot.api.web import json_response, request

    body = await request.json() or {}
    profile_id = str(body.get("profile_id", "") or "").strip()
    existing = plugin.config.get_voice_profile(profile_id) if profile_id else None
    file_b64 = str(body.get("file_b64", "") or "").strip()
    raw_audio_path = str(body.get("audio_path", "") or "").strip()

    if file_b64:
        filename = str(body.get("filename", "audio.wav") or "audio.wav")
        if len(file_b64) > 20 * 1024 * 1024:
            return json_response({"error": "文件过大（最大约 15MB）"}, status_code=400)
        suffix = Path(filename).suffix.lower()
        if suffix not in (".mp3", ".wav"):
            return json_response({"error": "仅支持 mp3/wav 格式"}, status_code=400)
        try:
            audio_bytes = base64.b64decode(file_b64)
        except Exception:
            return json_response({"error": "音频数据 Base64 解码失败"}, status_code=400)
        stem_hint = str(body.get("stem", "") or profile_id or Path(filename).stem)
        safe_stem = _re.sub(r"[^a-zA-Z0-9_\-\u4e00-\u9fff]", "", stem_hint)[:40]
        if not safe_stem:
            safe_stem = f"clone_{int(_time.time() * 1000)}"
        clone_dir = plugin._data_dir / "clone"
        clone_dir.mkdir(parents=True, exist_ok=True)
        save_path = (clone_dir / f"{safe_stem}{suffix}").resolve()
        save_path.write_bytes(audio_bytes)
        final_path = str(save_path)
    elif raw_audio_path:
        synth = getattr(plugin, "_synth", None)
        if synth is not None:
            try:
                resolved = synth.resolve_clone_audio_path(raw_audio_path)
            except PermissionError as exc:
                return json_response({"error": str(exc)}, status_code=403)
        else:
            resolved = Path(raw_audio_path)
        if not resolved.exists() or not resolved.is_file():
            return json_response({"error": f"参考音频文件不存在: {raw_audio_path}"}, status_code=400)
        if resolved.suffix.lower() not in (".mp3", ".wav"):
            return json_response({"error": "仅支持 mp3/wav 格式"}, status_code=400)
        final_path = str(resolved)
    else:
        return json_response({"error": "请上传音频文件或选择已有音频"}, status_code=400)

    if existing is not None:
        if not plugin.config.upsert_voice_profile(
            {**existing, "clone_audio_path": final_path}
        ):
            return _profile_write_error_response(plugin, "voice")
    return json_response(
        {
            "status": "ok",
            "audio_path": final_path,
            "audio_filename": Path(final_path).name,
        }
    )


async def api_profile_migration_status(plugin):
    """检测是否存在尚未迁移的旧版自定义音色与风格池。"""
    from astrbot.api.web import json_response

    from ..core.profile_migration import inspect_legacy_voices

    return json_response(inspect_legacy_voices(plugin))


async def api_profile_migrate(plugin):
    """一键将旧版自定义音色与风格池迁移为风格档案。"""
    from astrbot.api.web import json_response

    from ..core.profile_migration import migrate_legacy_to_profiles

    result = migrate_legacy_to_profiles(plugin)
    status_code = 500 if result.get("status") == "error" else 200
    return json_response(
        {**result, "profiles": plugin.config.voice_profiles}, status_code=status_code
    )


async def api_migrate_characters_to_profiles(plugin):
    """把旧导演角色库条目幂等迁移为风格档案（不清空原角色库）。"""
    from astrbot.api.web import json_response

    from ..core.director_migration import migrate_characters_to_voice_profiles

    result = migrate_characters_to_voice_profiles(plugin)
    return json_response(
        {
            "status": "ok",
            "created": result.get("created", 0),
            "skipped": result.get("skipped", 0),
            "total": result.get("total", 0),
            "profiles": plugin.config.voice_profiles,
        }
    )


async def api_list_scene_profiles(plugin):
    """场景风格档案库列表。"""
    from astrbot.api.web import json_response

    return json_response({"scene_profiles": plugin.config.scene_profiles})


async def api_save_scene_profile(plugin):
    """新增/更新场景档案（角色/场景/指导/风格词）。"""
    from astrbot.api.web import json_response, request

    body = await request.json() or {}
    entry = body.get("scene_profile") or body.get("profile") or {}
    if not isinstance(entry, dict) or not entry:
        return json_response({"error": "缺少 scene_profile 对象"}, status_code=400)
    if not plugin.config.upsert_scene_profile(entry):
        if plugin.config.profile_store_error("scene"):
            return _profile_write_error_response(plugin, "scene")
        return json_response(
            {"error": "场景档案无效：需要名称，且角色/场景/指导/风格词至少填一项"}
        , status_code=400)
    return json_response(
        {"status": "ok", "scene_profiles": plugin.config.scene_profiles}
    )


async def api_delete_scene_profile(plugin):
    """删除场景档案；引用它的档案与内联快照在合成时自动回退。"""
    from astrbot.api.web import json_response, request

    body = await request.json() or {}
    sid = str(body.get("scene_profile_id", "") or "").strip()
    if not plugin.config.remove_scene_profile(sid):
        if plugin.config.profile_store_error("scene"):
            return _profile_write_error_response(plugin, "scene")
        return json_response({"error": f"未找到场景档案: {sid}"}, status_code=404)
    return json_response(
        {"status": "ok", "scene_profiles": plugin.config.scene_profiles}
    )


async def api_scene_profile_from_text(plugin):
    """把自定义描述/三维稿解析并保存为场景档案（会话导演区自定义场景入口）。"""
    from astrbot.api.web import json_response, request

    from ..core.director_llm import parse_director_with_llm
    from ..core.director_parser import parse_director_input

    body = await request.json() or {}
    text = str(body.get("text") or "")[:800].strip()
    name = str(body.get("name") or "")[:50].strip()
    if not text:
        return json_response({"error": "缺少场景描述"}, status_code=400)
    uid = _director_uid(body.get("uid"))
    pkg = parse_director_input(text)
    if not pkg and plugin.config.director_parse_llm:
        try:
            pkg = await parse_director_with_llm(plugin, text, uid)
        except Exception as e:
            return json_response({"error": f"LLM 解析失败: {e}"}, status_code=500)
    if not pkg:
        return json_response({"error": "无法识别该场景描述"}, status_code=400)
    entry = {
        "name": name or pkg.scene_name or text[:20],
        "character": pkg.character,
        "scene": pkg.scene,
        "guidance": pkg.guidance,
        "style_words": list(pkg.style_words),
        "note": "由会话自定义描述保存",
    }
    if not plugin.config.upsert_scene_profile(entry):
        if plugin.config.profile_store_error("scene"):
            return _profile_write_error_response(plugin, "scene")
        return json_response({"error": "场景内容为空，未保存"}, status_code=400)
    saved = next(
        (
            p
            for p in reversed(plugin.config.scene_profiles)
            if p.get("name") == entry["name"]
        ),
        None,
    )
    return json_response(
        {
            "status": "ok",
            "scene_profile": saved or entry,
            "scene_profiles": plugin.config.scene_profiles,
        }
    )


async def api_generate_scene_profile(plugin):
    """用 LLM 把自然语言场景描述生成场景档案草稿（不落库）。"""
    from astrbot.api.web import json_response, request

    from ..core.scene_llm import compile_scene_profile

    body = await request.json() or {}
    description = str(body.get("description") or "").strip()
    if not description:
        return json_response({"error": "请先输入场景描述"}, status_code=400)
    result = await compile_scene_profile(
        plugin,
        description=description,
        provider_id=str(body.get("provider_id") or "").strip(),
        uid=str(body.get("uid") or "webui")[:100],
    )
    if result.get("error"):
        return json_response(result, status_code=400)
    return json_response({"status": "ok", **result})
