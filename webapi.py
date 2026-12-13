# -*- coding: utf-8 -*-
"""Voice Studio WebUI 的 REST API 处理器（从 main.py 迁出，模块化重构）。

所有函数签名为 async def api_xxx(plugin)，由 main.py 注册时以
functools.partial(api_xxx, plugin_instance) 绑定插件实例。
"""

from __future__ import annotations

from functools import partial

import base64
import re as _re
from pathlib import Path

from .core.adaptive_tts import CONTENT_EXPLICIT_READ, CONTENT_EXPLICIT_SING
from .core.config import (
    merge_pool_entries,
    parse_clone_pool_payload,
    parse_design_pool_payload,
)
from .core.synthesis_request import TTSRequest
from .tts.synthesis import normalize_tts_mode


def _plugin_version() -> str:
    """Read version from metadata.yaml (plugin root is parent of this file's package)."""
    from .core.plugin_meta import read_plugin_version

    return read_plugin_version(Path(__file__).resolve().parent)


async def api_health(plugin):
    from quart import jsonify

    return jsonify({"status": "ok", "version": _plugin_version()})


async def api_get_config(plugin):
    from quart import jsonify

    # 先与磁盘/最新对象对齐，避免 WebUI 拿到过期快照
    plugin.config.refresh()
    return jsonify({"config": dict(plugin.config._flat)})


async def api_update_config(plugin):
    from quart import jsonify, request

    body = await request.json
    allowed_keys = set(plugin.config._SCHEMA_DEFAULTS.keys())
    patch = {k: v for k, v in (body or {}).items() if k in allowed_keys}
    persisted = plugin.config.bulk_update(patch) if patch else False
    if patch and not persisted:
        return jsonify({"error": "配置写入失败（无法保存到磁盘）"}), 500
    return jsonify({"status": "ok", "updated": sorted(patch)})


async def api_tts_synthesize(plugin):
    from quart import jsonify, request

    body = await request.json
    text = str(body.get("text", ""))[:5000]
    if not text.strip():
        return jsonify({"error": "文本不能为空"}), 400

    uid = str(body.get("uid", "webui"))[:100]
    plugin.plog.info(
        "WebUI-TTS",
        f"合成请求 uid={uid} len={len(text)} polish={body.get('voice_polish', False)}",
    )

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
        "sing_voice_override",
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
        audio_path = await plugin._synthesize(
            TTSRequest(
                text=text,
                uid=uid,
                content_type=content_type,
                emotion_override=emotion_override,
                settings_override=overrides or None,
            )
        )
        if audio_path:
            audio_bytes = audio_path.read_bytes()
            b64 = base64.b64encode(audio_bytes).decode()
            fmt = audio_path.suffix.lstrip(".")
            mime = {"wav": "audio/wav", "mp3": "audio/mpeg", "ogg": "audio/ogg"}.get(
                fmt, "audio/wav"
            )
            return jsonify({"audio_b64": b64, "format": fmt, "mime": mime})
        return jsonify({"error": "合成失败"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def _encode_avatar_data_url(avatar_path: str) -> tuple[str, str]:
    """把本地头像文件转成 data URL，供卡片与编辑浮层直接渲染。"""
    raw = str(avatar_path or "").strip()
    if not raw:
        return "", ""
    p = Path(raw)
    if not p.exists() or not p.is_file():
        return "", ""
    try:
        suffix = p.suffix.lower().lstrip(".")
        mime = {
            "png": "image/png",
            "jpg": "image/jpeg",
            "jpeg": "image/jpeg",
            "webp": "image/webp",
        }.get(suffix, "image/png")
        b64 = base64.b64encode(p.read_bytes()).decode()
        return f"data:{mime};base64,{b64}", p.name
    except OSError:
        return "", ""


def _cleanup_orphan_avatar(plugin, avatar_path: str) -> None:
    """删除 _data_dir/avatars/ 下已不再被任何档案或旧音色引用的头像文件。"""
    raw = str(avatar_path or "").strip()
    if not raw:
        return
    p = Path(raw)
    if p.parent.name != "avatars":
        return
    try:
        target = str(p.resolve())
    except OSError:
        target = raw
    for prof in plugin.config.voice_profiles:
        other = str(prof.get("avatar", "") or "").strip()
        if other:
            try:
                if str(Path(other).resolve()) == target:
                    return
            except OSError:
                if other == raw:
                    return
    for v in plugin._voice_manager.list_voices():
        other = str(v.get("avatar", "") or "").strip()
        if other:
            try:
                if str(Path(other).resolve()) == target:
                    return
            except OSError:
                if other == raw:
                    return
    try:
        p.unlink(missing_ok=True)
    except OSError:
        pass


async def api_list_voices(plugin):
    from quart import jsonify

    from .core.constants import MIMO_VOICE_LIST

    builtin = [{**v, "type": "default"} for v in MIMO_VOICE_LIST]
    registered = plugin._voice_manager.list_voices()
    custom = []
    for v in registered:
        model = str(v.get("model", "voiceclone")).lower()
        vtype = "design" if model == "voicedesign" else "clone"
        vid = v.get("voice_id", "")
        entry = {
            "id": vid,
            "name": v.get("name", vid),
            "type": vtype,
        }
        if vtype == "design":
            pool_entry = plugin.config.get_design_pool_entry(vid) or {}
            entry["description"] = pool_entry.get("description", "") or str(
                v.get("description", "")
            )
        else:
            pool_entry = plugin.config.get_clone_pool_entry(vid) or {}
            entry["style"] = pool_entry.get("style", "") or str(
                v.get("style_prompt", "")
            )
            entry["audio_tags"] = pool_entry.get("audio_tags", "") or str(
                v.get("audio_tags", "")
            )
            audio_path = plugin._voice_manager.get_clone_audio_path(vid)
            entry["has_audio"] = bool(audio_path)
            entry["audio_path"] = audio_path
            entry["audio_filename"] = Path(audio_path).name if audio_path else ""
        avatar_b64, avatar_name = _encode_avatar_data_url(str(v.get("avatar", "") or ""))
        if avatar_b64:
            entry["avatar_b64"] = avatar_b64
            entry["avatar_filename"] = avatar_name
        custom.append(entry)
    return jsonify(
        {
            "builtin": builtin,
            "registered": custom,
            "all": builtin + custom,
        }
    )


async def api_clone_init(plugin):
    from quart import jsonify, request

    body = await request.json
    voice_id = body.get("voice_id", "").strip()
    voice_id = _re.sub(r"[^a-zA-Z0-9_\-\u4e00-\u9fff]", "", voice_id)
    if not voice_id:
        return jsonify({"error": "缺少 voice_id"}), 400
    plugin._pending_clone_voice_id = voice_id
    return jsonify({"status": "ok"})


async def api_clone_file(plugin):
    from quart import jsonify, request

    voice_id = getattr(plugin, "_pending_clone_voice_id", "")
    if not voice_id:
        return jsonify({"error": "请先调用 clone-init"}), 400
    voice_id = _re.sub(r"[^a-zA-Z0-9_\-\u4e00-\u9fff]", "", voice_id)
    if not voice_id:
        return jsonify({"error": "无效的 voice_id"}), 400
    body = await request.json
    file_b64 = body.get("file_b64", "")
    filename = body.get("filename", "audio.wav")
    if not file_b64:
        return jsonify({"error": "缺少音频数据"}), 400
    if len(file_b64) > 20 * 1024 * 1024:
        return jsonify({"error": "文件过大（最大约 15MB）"}), 400
    suffix = Path(filename).suffix.lower()
    if suffix not in (".mp3", ".wav"):
        return jsonify({"error": "仅支持 mp3/wav 格式"}), 400
    clone_dir = plugin._data_dir / "clone"
    clone_dir.mkdir(parents=True, exist_ok=True)
    save_path = clone_dir / f"{voice_id}{suffix}"
    audio_bytes = base64.b64decode(file_b64)
    save_path.write_bytes(audio_bytes)
    plugin._voice_manager.register_voice(
        voice_id,
        name=voice_id,
        model="voiceclone",
        audio_path=str(save_path),
    )
    plugin._pending_clone_voice_id = ""
    return jsonify({"status": "ok", "voice_id": voice_id, "path": str(save_path)})


async def api_clone_audio(plugin):
    """设置克隆音色参考音频：音色不存在时一并创建（上传或指定允许目录内的本地路径）。"""
    from quart import jsonify, request

    body = await request.json or {}
    voice_id = _re.sub(
        r"[^a-zA-Z0-9_\-\u4e00-\u9fff]", "", str(body.get("voice_id", "")).strip()
    )
    if not voice_id:
        return jsonify({"error": "缺少 voice_id"}), 400
    info = plugin._voice_manager.get_voice(voice_id)
    if info and str(info.get("model", "")).lower() != "voiceclone":
        return jsonify({"error": f"{voice_id} 已存在且不是克隆音色，请换一个 ID"}), 400

    existing_name = str((info or {}).get("name", voice_id) or voice_id)
    file_b64 = str(body.get("file_b64", "") or "").strip()
    raw_audio_path = str(body.get("audio_path", "") or "").strip()

    if file_b64:
        filename = str(body.get("filename", "audio.wav") or "audio.wav")
        if len(file_b64) > 20 * 1024 * 1024:
            return jsonify({"error": "文件过大（最大约 15MB）"}), 400
        suffix = Path(filename).suffix.lower()
        if suffix not in (".mp3", ".wav"):
            return jsonify({"error": "仅支持 mp3/wav 格式"}), 400
        try:
            audio_bytes = base64.b64decode(file_b64)
        except Exception:
            return jsonify({"error": "音频数据 Base64 解码失败"}), 400
        clone_dir = plugin._data_dir / "clone"
        clone_dir.mkdir(parents=True, exist_ok=True)
        save_path = clone_dir / f"{voice_id}{suffix}"
        save_path.write_bytes(audio_bytes)
        final_path = str(save_path.resolve())
    elif raw_audio_path:
        synth = getattr(plugin, "_synth", None)
        if synth is not None:
            try:
                resolved = synth.resolve_clone_audio_path(raw_audio_path)
            except PermissionError as exc:
                return jsonify({"error": str(exc)}), 403
        else:
            resolved = Path(raw_audio_path)
        if not resolved.exists() or not resolved.is_file():
            return jsonify({"error": f"参考音频文件不存在: {raw_audio_path}"}), 400
        if resolved.suffix.lower() not in (".mp3", ".wav"):
            return jsonify({"error": "仅支持 mp3/wav 格式"}), 400
        final_path = str(resolved)
    else:
        return jsonify({"error": "请上传音频文件或提供本地音频路径"}), 400

    try:
        plugin._voice_manager.register_voice(
            voice_id,
            name=existing_name,
            model="voiceclone",
            audio_path=final_path,
        )
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403

    return jsonify(
        {
            "status": "ok",
            "voice_id": voice_id,
            "created": info is None,
            "audio_path": final_path,
            "audio_filename": Path(final_path).name,
        }
    )


async def api_clone_audio_files(plugin):
    """列出允许目录内的克隆参考音频文件，标注是否已被某个音色占用。"""
    from quart import jsonify

    roots = [plugin._data_dir / "clone", Path(__file__).resolve().parent / "clone"]

    used: dict[str, str] = {}
    for v in plugin._voice_manager.list_voices():
        if str(v.get("model", "")).lower() != "voiceclone":
            continue
        path = plugin._voice_manager.get_clone_audio_path(v.get("voice_id", ""))
        if path:
            used[str(Path(path).resolve())] = str(v.get("voice_id", ""))
    for prof in plugin.config.voice_profiles:
        raw_path = str(prof.get("clone_audio_path", "") or "").strip()
        if not raw_path:
            continue
        try:
            key = str(Path(raw_path).resolve())
        except OSError:
            continue
        label = str(prof.get("name") or prof.get("id") or "")
        if label:
            used[key] = label

    files = []
    seen: set[str] = set()
    for root in roots:
        if not root.exists() or not root.is_dir():
            continue
        for item in sorted(root.iterdir()):
            if not item.is_file() or item.suffix.lower() not in (".mp3", ".wav"):
                continue
            resolved = item.resolve()
            key = str(resolved)
            if key in seen:
                continue
            seen.add(key)
            files.append(
                {
                    "filename": item.name,
                    "path": key,
                    "used_by": used.get(key, ""),
                }
            )
    return jsonify({"files": files})


async def api_voice_avatar(plugin):
    """上传/移除音色人物头像（png/jpg/webp，落盘数据目录 avatars/）。"""
    from quart import jsonify, request

    body = await request.json or {}
    voice_id = _re.sub(
        r"[^a-zA-Z0-9_\-\u4e00-\u9fff]", "", str(body.get("voice_id", "")).strip()
    )
    if not voice_id:
        return jsonify({"error": "缺少 voice_id"}), 400
    info = plugin._voice_manager.get_voice(voice_id)
    if not info:
        return jsonify({"error": f"未找到音色: {voice_id}"}), 404

    old_path = str(info.get("avatar", "") or "")

    def _drop_old_file(path_str: str) -> None:
        if not path_str:
            return
        try:
            p = Path(path_str)
            if p.parent.name == "avatars":
                p.unlink(missing_ok=True)
        except OSError:
            pass

    if body.get("remove"):
        plugin._voice_manager.set_avatar(voice_id, "")
        _drop_old_file(old_path)
        return jsonify({"status": "ok", "removed": True})

    file_b64 = str(body.get("file_b64", "") or "").strip()
    if not file_b64:
        return jsonify({"error": "缺少图片数据"}), 400
    if len(file_b64) > 4 * 1024 * 1024:
        return jsonify({"error": "图片过大（最大约 3MB）"}), 400
    filename = str(body.get("filename", "avatar.png") or "avatar.png")
    suffix = Path(filename).suffix.lower()
    if suffix not in (".png", ".jpg", ".jpeg", ".webp"):
        return jsonify({"error": "仅支持 png/jpg/webp 图片"}), 400
    try:
        img_bytes = base64.b64decode(file_b64)
    except Exception:
        return jsonify({"error": "图片数据 Base64 解码失败"}), 400

    avatar_dir = plugin._data_dir / "avatars"
    avatar_dir.mkdir(parents=True, exist_ok=True)
    save_path = (avatar_dir / f"{voice_id}{suffix}").resolve()
    save_path.write_bytes(img_bytes)
    if old_path and old_path != str(save_path):
        _drop_old_file(old_path)
    plugin._voice_manager.set_avatar(voice_id, str(save_path))
    return jsonify(
        {"status": "ok", "voice_id": voice_id, "avatar_filename": save_path.name}
    )


async def api_design_voice(plugin):
    """注册设计音色 / 保存 per-voice 设计描述（WebUI 一键保存 + 设计池行内编辑）。

    description 允许为空（设计池行内清空 = 回退全局 design_voice_description）；
    v2.2.9 起写入配置「设计音色风格控制池」（与配置面板联动权威数据源）。
    """
    from quart import jsonify, request

    body = await request.json
    voice_id = _re.sub(
        r"[^a-zA-Z0-9_\-\u4e00-\u9fff]", "", body.get("voice_id", "").strip()
    )
    description = body.get("description", "").strip()[:500]
    name = _re.sub(
        r"[^a-zA-Z0-9_\-\u4e00-\u9fff]", "", body.get("name", voice_id).strip()
    )[:50]
    if not voice_id:
        return jsonify({"error": "缺少 voice_id"}), 400
    plugin._voice_manager.register_voice(
        voice_id,
        name=name,
        model="voicedesign",
        description=description,
    )
    # v2.2.9：写入配置「设计音色风格控制池」（与配置面板联动权威数据源）
    plugin.config.upsert_design_pool_entry(voice_id, description)
    return jsonify({"status": "ok", "voice_id": voice_id})


async def api_design_style_pool(plugin):
    """设计音色风格控制池（v2.2.9）：全局描述 + 各设计音色 per-voice 描述。

    数据源为配置 ``design_style_pool``（与配置面板联动）；描述可填
    style_examples 分类名（方案 A），供 WebUI 音色管理页查看/行内编辑。
    """
    from quart import jsonify

    registered = {
        v.get("voice_id", ""): v.get("name", v.get("voice_id", ""))
        for v in plugin._voice_manager.list_voices()
        if str(v.get("model", "")).lower() == "voicedesign"
    }
    voices = []
    pool = plugin.config.design_style_pool
    for entry in pool:
        if entry.get("name") in registered:
            voices.append(
                {
                    "voice_id": entry.get("name", ""),
                    "name": registered[entry.get("name", "")],
                    "description": entry.get("description", ""),
                }
            )
    voices.sort(key=lambda x: x["voice_id"])
    return jsonify(
        {
            "global": {
                "description": str(
                    plugin.config.get("design_voice_description", "") or ""
                ),
            },
            "voices": voices,
            "raw": pool,
            "unregistered": [e.get("name", "") for e in pool if e.get("name") not in registered],
        }
    )


async def api_clone_style(plugin):
    """保存/更新克隆音色的 per-voice 风格控制（WebUI 试听一键保存，C2）。

    仅允许对已注册的克隆音色更新 style_prompt / audio_tags 字段；v2.2.8 起
    写入配置 ``clone_style_pool``（与配置面板联动权威数据源），不再写
    注册表条目（register_voice 保留原 name / audio_path 不动）。
    """
    from quart import jsonify, request

    body = await request.json
    voice_id = _re.sub(
        r"[^a-zA-Z0-9_\-\u4e00-\u9fff]", "", body.get("voice_id", "").strip()
    )
    style = body.get("style", "").strip()[:500]
    audio_tags = body.get("audio_tags", "").strip()[:500]
    if not voice_id:
        return jsonify({"error": "缺少 voice_id"}), 400
    info = plugin._voice_manager.get_voice(voice_id)
    if not info or str(info.get("model", "")).lower() != "voiceclone":
        return jsonify({"error": f"未找到克隆音色: {voice_id}"}), 404
    plugin.config.upsert_clone_pool_entry(voice_id, style, audio_tags)
    return jsonify({"status": "ok", "voice_id": voice_id})


async def api_clone_style_pool(plugin):
    """克隆音色风格控制池（v2.2.7）：全局风格/标签 + 各克隆音色 per-voice 记录。

    供 WebUI 音色管理页查看/管理"音色风格控制标签池"——展示每个克隆
    音色保存的风格控制与音频标签（空 = 用全局）。v2.2.8 起数据源为配置
    ``clone_style_pool``（与配置面板联动）。
    """
    from quart import jsonify

    registered = {
        v.get("voice_id", ""): v.get("name", v.get("voice_id", ""))
        for v in plugin._voice_manager.list_voices()
        if str(v.get("model", "")).lower() == "voiceclone"
    }
    voices = []
    pool = plugin.config.clone_style_pool
    for entry in pool:
        if entry.get("name") in registered:
            voices.append(
                {
                    "voice_id": entry.get("name", ""),
                    "name": registered[entry.get("name", "")],
                    "style_prompt": entry.get("style", ""),
                    "audio_tags": entry.get("audio_tags", ""),
                }
            )
    voices.sort(key=lambda x: x["voice_id"])
    return jsonify(
        {
            "global": {
                "style_prompt": str(plugin.config.get("clone_style_prompt", "") or ""),
                "audio_tags": str(plugin.config.get("clone_audio_tags", "") or ""),
            },
            "voices": voices,
            "raw": pool,
            "unregistered": [e.get("name", "") for e in pool if e.get("name") not in registered],
        }
    )


async def api_style_pool_import(plugin):
    """批量导入 / 整池覆盖音色风格控制池（v2.6.2）。

    body: ``kind``（clone/design）、``mode``（merge/replace）、
    ``entries``（JSON 数组）或 ``raw``（JSON 文本，二选一）。
    字段别名映射见 ``core.config.parse_*_pool_payload``，便于迁移旧格式。
    未注册音色的条目照样落库，注册后自动生效。
    """
    from quart import jsonify, request

    from astrbot.api import logger

    body = await request.json or {}
    kind = str(body.get("kind", "")).strip().lower()
    mode = str(body.get("mode", "merge")).strip().lower()
    if kind not in ("clone", "design"):
        return jsonify({"error": "kind 须为 clone / design"}), 400
    if mode not in ("merge", "replace"):
        return jsonify({"error": "mode 须为 merge / replace"}), 400

    payload = body.get("entries")
    if payload is None:
        payload = body.get("raw", "")
    parser = parse_clone_pool_payload if kind == "clone" else parse_design_pool_payload
    incoming, skipped = parser(payload)

    if kind == "clone":
        pool = plugin.config.clone_style_pool
        final = incoming if mode == "replace" else merge_pool_entries(pool, incoming)
        plugin.config.set_clone_style_pool(final)
        registered = {
            v.get("voice_id", "")
            for v in plugin._voice_manager.list_voices()
            if str(v.get("model", "")).lower() == "voiceclone"
        }
    else:
        pool = plugin.config.design_style_pool
        final = incoming if mode == "replace" else merge_pool_entries(pool, incoming)
        plugin.config.set_design_style_pool(final)
        registered = {
            v.get("voice_id", "")
            for v in plugin._voice_manager.list_voices()
            if str(v.get("model", "")).lower() == "voicedesign"
        }

    unregistered = [e.get("name", "") for e in final if e.get("name") not in registered]
    logger.info(
        "MiMO TTS: style pool import kind=%s mode=%s count=%s skipped=%s unregistered=%s",
        kind,
        mode,
        len(incoming),
        skipped,
        len(unregistered),
    )
    return jsonify(
        {
            "status": "ok",
            "kind": kind,
            "mode": mode,
            "count": len(incoming),
            "skipped": skipped,
            "unregistered": unregistered,
            "pool": final,
        }
    )


async def api_delete_voice(plugin):
    from quart import jsonify, request

    body = await request.json
    voice_id = body.get("voice_id", "")
    if not voice_id:
        return jsonify({"error": "缺少 voice_id"}), 400
    info = plugin._voice_manager.get_voice(voice_id) or {}
    ok = plugin._voice_manager.remove_voice(voice_id)
    if ok:
        avatar_path = str(info.get("avatar", "") or "")
        if avatar_path:
            try:
                p = Path(avatar_path)
                if p.parent.name == "avatars":
                    p.unlink(missing_ok=True)
            except OSError:
                pass
        # 联动清理：删除音色时同步移除克隆/设计风格控制池条目；
        # 清理失败不影响删除本身（防御性，v2.2.9）
        for cleaner in ("remove_clone_pool_entry", "remove_design_pool_entry"):
            try:
                fn = getattr(plugin.config, cleaner)
                fn(voice_id)
            except Exception:
                pass
        return jsonify({"status": "ok"})
    return jsonify({"error": f"未找到音色: {voice_id}"}), 404


async def api_list_sessions(plugin):
    from quart import jsonify

    sessions = {}
    for uid, settings in plugin.user_state.user_settings.items():
        sessions[uid] = {
            "settings": settings,
            "format": plugin.user_state.user_format.get(uid, "wav"),
            "umo": plugin.user_state.user_umo.get(uid, ""),
        }
    return jsonify({"sessions": sessions})


async def api_update_session(plugin):
    from quart import jsonify, request

    body = await request.json
    uid = body.get("uid", "")
    settings = body.get("settings", {})
    if not uid:
        return jsonify({"error": "缺少 uid"}), 400
    allowed = {
        "voice",
        "emotion",
        "speed",
        "pitch",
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
    filtered = {k: v for k, v in settings.items() if k in allowed}
    uset = plugin.user_state.get_settings(uid, normalize_tts_mode)
    uset.update(filtered)
    plugin.user_state.persist()
    return jsonify({"status": "ok"})


async def api_delete_session(plugin):
    from quart import jsonify, request

    body = await request.json
    uid = body.get("uid", "")
    if not uid:
        return jsonify({"error": "缺少 uid"}), 400
    plugin.user_state.user_settings.pop(uid, None)
    plugin.user_state.user_format.pop(uid, None)
    plugin.user_state.persist()
    return jsonify({"status": "ok"})


async def api_reset_session(plugin):
    from quart import jsonify, request

    body = await request.json
    uid = body.get("uid", "")
    if not uid:
        return jsonify({"error": "缺少 uid"}), 400
    plugin.user_state.restore(uid)
    return jsonify({"status": "ok"})


async def api_list_emotions(plugin):
    from quart import jsonify

    from .core.constants import SUPPORTED_EMOTIONS

    return jsonify({"emotions": list(SUPPORTED_EMOTIONS)})


async def api_get_constants(plugin):
    from quart import jsonify

    from .core.constants import (
        MIMO_VOICE_LIST,
        SUPPORTED_AUDIO_FORMATS,
        SUPPORTED_EMOTIONS,
    )

    return jsonify(
        {
            "voices": MIMO_VOICE_LIST,
            "emotions": list(SUPPORTED_EMOTIONS),
            "formats": list(SUPPORTED_AUDIO_FORMATS),
        }
    )


async def api_get_logs(plugin):
    from quart import jsonify, request

    args = request.args
    limit = min(int(args.get("limit", 200)), 500)
    level = args.get("level")
    logs = plugin.plog.read_logs(limit=limit, level=level)
    return jsonify({"logs": logs, "enabled": plugin.plog.enabled})


async def api_log_stats(plugin):
    from quart import jsonify

    return jsonify(plugin.plog.get_stats())


def _director_uid(raw) -> str:
    uid = str(raw or "webui").strip()[:100]
    return uid or "webui"


async def api_list_personas(plugin):
    """列出 AstrBot 人格（供 WebUI 选择生成素材）。"""
    from quart import jsonify

    from .core.persona_voice import list_personas

    return jsonify({"personas": await list_personas(plugin)})


async def api_compile_persona(plugin):
    """按钮触发：把人格 prompt 编译成声音风格档案草稿（不落库）。

    一次同时产出朗读风格与音色描述两条通道的字段，前端按需取用。
    """
    from quart import jsonify, request

    from .core.persona_voice import compile_voice_profile

    if not plugin.config.persona_enabled:
        return jsonify({"error": "人格助手未启用，请先在配置中打开"}), 400

    body = await request.json or {}
    uid = str(body.get("uid", "") or "webui")[:100]
    plugin.plog.info(
        "PersonaCompile",
        f"编译请求 uid={uid} persona={body.get('persona_id') or '-'}",
    )
    result = await compile_voice_profile(
        plugin,
        persona_id=str(body.get("persona_id", "") or ""),
        raw_prompt=str(body.get("raw_prompt", "") or ""),
        uid=uid,
        provider_id=str(body.get("provider_id", "") or ""),
    )
    if result.get("error"):
        return jsonify(result), 400
    return jsonify({"status": "ok", **result})


async def api_list_providers(plugin):
    """列出 AstrBot 里可用的对话模型，供 WebUI 自选生成/润色用的 LLM。"""
    from quart import jsonify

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
    return jsonify(
        {
            "providers": providers,
            "default": str(plugin.config.persona_llm_provider or "").strip(),
            "fallback_model": fallback_model,
        }
    )


async def api_polish_persona(plugin):
    """润色档案里已写好的风格文本；只改写传入字段，不落库、不碰音频标签。"""
    from quart import jsonify, request

    from .core.persona_voice import polish_profile_text

    if not plugin.config.persona_enabled:
        return jsonify({"error": "人格助手未启用，请先在配置中打开"}), 400

    body = await request.json or {}
    texts = body.get("texts") or {}
    if not isinstance(texts, dict):
        return jsonify({"error": "texts 必须是对象"}), 400

    uid = str(body.get("uid", "") or "webui")[:100]
    result = await polish_profile_text(
        plugin,
        texts=texts,
        persona_id=str(body.get("persona_id", "") or ""),
        uid=uid,
        provider_id=str(body.get("provider_id", "") or ""),
    )
    if result.get("error"):
        return jsonify(result), 400
    return jsonify({"status": "ok", **result})


async def api_session_persona(plugin):
    """查某会话当前绑定的人格（umo → 对话 → persona）。"""
    from quart import jsonify, request

    from .core.persona_voice import resolve_session_persona

    uid = str(request.args.get("uid", "") or "")[:100]
    return jsonify(await resolve_session_persona(plugin, uid))


async def api_list_profiles(plugin):
    """风格档案列表。

    附带 ``usage``、头像 data URL 与克隆参考音频文件名，供前端卡片墙直接渲染。
    """
    from quart import jsonify

    from .core.voice_profile import count_profile_usage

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
    return jsonify({"profiles": profiles})


async def api_save_profile(plugin):
    """新增或更新风格档案（引用式：改档案即同步所有引用它的会话）。"""
    from quart import jsonify, request

    body = await request.json or {}
    entry = body.get("profile") or {}
    if not isinstance(entry, dict) or not entry:
        return jsonify({"error": "缺少 profile 对象"}), 400
    raw_clone_path = str(entry.get("clone_audio_path", "") or "").strip()
    if raw_clone_path:
        synth = getattr(plugin, "_synth", None)
        if synth is not None:
            try:
                resolved = synth.resolve_clone_audio_path(raw_clone_path)
                entry = {**entry, "clone_audio_path": str(resolved)}
            except PermissionError as exc:
                return jsonify({"error": str(exc)}), 403
    if not plugin.config.upsert_voice_profile(entry):
        return jsonify({"error": "档案无效：缺少 id 或字段非法"}), 400
    return jsonify({"status": "ok", "profiles": plugin.config.voice_profiles})


async def api_delete_profile(plugin):
    """删除风格档案；引用它的会话自动回退全局配置。"""
    from quart import jsonify, request

    body = await request.json or {}
    profile_id = str(body.get("profile_id", "") or "")
    existing = plugin.config.get_voice_profile(profile_id)
    if not plugin.config.remove_voice_profile(profile_id):
        return jsonify({"error": f"未找到档案: {profile_id}"}), 404
    if existing and existing.get("avatar"):
        _cleanup_orphan_avatar(plugin, str(existing.get("avatar", "")))
    return jsonify({"status": "ok"})


async def api_profile_avatar(plugin):
    """上传或移除风格档案的人物头像（png/jpg/webp ≤ 3MB）。"""
    import time as _time

    from quart import jsonify, request

    body = await request.json or {}
    profile_id = str(body.get("profile_id", "") or "").strip()
    existing = plugin.config.get_voice_profile(profile_id) if profile_id else None

    if body.get("remove"):
        old_path = str((existing or {}).get("avatar", "") or body.get("avatar_path", "") or "")
        if existing is not None:
            plugin.config.upsert_voice_profile({**existing, "avatar": ""})
        if old_path:
            _cleanup_orphan_avatar(plugin, old_path)
        return jsonify({"status": "ok", "removed": True})

    file_b64 = str(body.get("file_b64", "") or "").strip()
    if not file_b64:
        return jsonify({"error": "缺少图片数据"}), 400
    if len(file_b64) > 4 * 1024 * 1024:
        return jsonify({"error": "图片过大（最大约 3MB）"}), 400
    filename = str(body.get("filename", "avatar.png") or "avatar.png")
    suffix = Path(filename).suffix.lower()
    if suffix not in (".png", ".jpg", ".jpeg", ".webp"):
        return jsonify({"error": "仅支持 png/jpg/webp 图片"}), 400
    try:
        img_bytes = base64.b64decode(file_b64)
    except Exception:
        return jsonify({"error": "图片数据 Base64 解码失败"}), 400

    safe_stem = _re.sub(
        r"[^a-zA-Z0-9_\-\u4e00-\u9fff]", "", profile_id or ""
    ) or f"profile_{int(_time.time() * 1000)}"
    avatar_dir = plugin._data_dir / "avatars"
    avatar_dir.mkdir(parents=True, exist_ok=True)
    save_path = (avatar_dir / f"{safe_stem}{suffix}").resolve()
    save_path.write_bytes(img_bytes)

    old_path = str((existing or {}).get("avatar", "") or "")
    if existing is not None:
        plugin.config.upsert_voice_profile({**existing, "avatar": str(save_path)})
        if old_path and old_path != str(save_path):
            _cleanup_orphan_avatar(plugin, old_path)

    avatar_b64, avatar_name = _encode_avatar_data_url(str(save_path))
    return jsonify(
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

    from quart import jsonify, request

    body = await request.json or {}
    profile_id = str(body.get("profile_id", "") or "").strip()
    existing = plugin.config.get_voice_profile(profile_id) if profile_id else None
    file_b64 = str(body.get("file_b64", "") or "").strip()
    raw_audio_path = str(body.get("audio_path", "") or "").strip()

    if file_b64:
        filename = str(body.get("filename", "audio.wav") or "audio.wav")
        if len(file_b64) > 20 * 1024 * 1024:
            return jsonify({"error": "文件过大（最大约 15MB）"}), 400
        suffix = Path(filename).suffix.lower()
        if suffix not in (".mp3", ".wav"):
            return jsonify({"error": "仅支持 mp3/wav 格式"}), 400
        try:
            audio_bytes = base64.b64decode(file_b64)
        except Exception:
            return jsonify({"error": "音频数据 Base64 解码失败"}), 400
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
                return jsonify({"error": str(exc)}), 403
        else:
            resolved = Path(raw_audio_path)
        if not resolved.exists() or not resolved.is_file():
            return jsonify({"error": f"参考音频文件不存在: {raw_audio_path}"}), 400
        if resolved.suffix.lower() not in (".mp3", ".wav"):
            return jsonify({"error": "仅支持 mp3/wav 格式"}), 400
        final_path = str(resolved)
    else:
        return jsonify({"error": "请上传音频文件或选择已有音频"}), 400

    if existing is not None:
        plugin.config.upsert_voice_profile({**existing, "clone_audio_path": final_path})
    return jsonify(
        {
            "status": "ok",
            "audio_path": final_path,
            "audio_filename": Path(final_path).name,
        }
    )


async def api_profile_migration_status(plugin):
    """检测是否存在尚未迁移的旧版自定义音色与风格池。"""
    from quart import jsonify

    from .core.profile_migration import inspect_legacy_voices

    return jsonify(inspect_legacy_voices(plugin))


async def api_profile_migrate(plugin):
    """一键将旧版自定义音色与风格池迁移为风格档案。"""
    from quart import jsonify

    from .core.profile_migration import migrate_legacy_to_profiles

    result = migrate_legacy_to_profiles(plugin)
    return jsonify({**result, "profiles": plugin.config.voice_profiles})


async def api_director_scenes(plugin):
    """导演控制台：内置场景 + 角色列表 + 全局开关状态。"""
    from quart import jsonify

    from .core.director_assets import BUILTIN_SCENES

    scenes = [
        {
            "name": item.get("name", ""),
            "character": item.get("character", ""),
            "scene": item.get("scene", ""),
            "guidance": item.get("guidance", ""),
        }
        for item in BUILTIN_SCENES.values()
    ]
    store = getattr(plugin, "director_characters", None)
    characters = store.list_api_items() if store else []
    return jsonify(
        {
            "enabled": plugin.config.director_enabled,
            "parse_llm": plugin.config.director_parse_llm,
            "characters_enabled": plugin.config.director_characters_enabled,
            "scenes": scenes,
            "characters": characters,
        }
    )


async def api_director_characters(plugin):
    """角色库列表（控制台下拉；与配置池同源）。"""
    from quart import jsonify

    store = getattr(plugin, "director_characters", None)
    items = store.list_api_items() if store else []
    return jsonify(
        {
            "enabled": plugin.config.director_enabled
            and plugin.config.director_characters_enabled,
            "source": store.source if store else "empty",
            "characters": items,
        }
    )


async def api_director_state(plugin):
    """读取指定 uid 的导演会话状态（双层：pending / sticky + 快照）。"""
    from quart import jsonify, request

    from .core.director_composer import resolve_effective_director
    from .core.director_package import loads_package

    uid = _director_uid(request.args.get("uid"))
    uset = plugin._get_user_settings(uid)
    sticky = loads_package(uset.get("director_sticky"))
    pending = loads_package(uset.get("director_pending"))
    _pkg, layer = resolve_effective_director(uset)
    snap = uset.get("director_snapshot") or None
    snapshot = None
    if isinstance(snap, dict) and snap:
        snapshot = {
            "voice": str(snap.get("voice") or ""),
            "tts_mode": str(snap.get("tts_mode") or ""),
        }
    return jsonify(
        {
            "uid": uid,
            "enabled": plugin.config.director_enabled,
            "effective": layer,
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
    from quart import jsonify, request

    from .core.director_llm import parse_director_with_llm
    from .core.director_package import dumps_package
    from .core.director_parser import parse_director_input

    body = await request.json or {}
    text = str(body.get("text") or "")[:800].strip()
    uid = _director_uid(body.get("uid"))
    if not text:
        return jsonify({"error": "缺少场景描述"}), 400

    pkg = parse_director_input(text)
    if not pkg and plugin.config.director_parse_llm:
        try:
            pkg = await parse_director_with_llm(plugin, text, uid)
        except Exception as e:
            return jsonify({"error": f"LLM 解析失败: {e}"}), 500
    if not pkg:
        return jsonify(
            {
                "error": "无法识别该场景",
                "hint": "可用内置场景名、三维稿，或开启 LLM 自由解析后重试",
            }
        ), 400
    payload = dumps_package(pkg)
    if not payload:
        return jsonify({"error": "场景过长"}), 400
    return jsonify(
        {
            "payload": payload,
            "scene_name": pkg.scene_name,
            "summary": pkg.summary(),
            "guidance_source": pkg.guidance_source,
        }
    )


async def api_director_apply(plugin):
    """把场景/角色应用到指定 uid 会话（session/once）。控制台主路径。"""
    from quart import jsonify, request

    from astrbot.api import logger

    from .core.director_characters import (
        apply_character_binding,
        character_to_package,
        format_director_applied,
    )
    from .core.director_llm import parse_director_with_llm
    from .core.director_package import dumps_package, loads_package
    from .core.director_parser import parse_director_input

    if not plugin.config.director_enabled:
        return jsonify({"error": "导演模式未启用，请先在插件配置中打开"}), 400

    body = await request.json or {}
    uid = _director_uid(body.get("uid"))
    mode = str(body.get("mode") or "session").strip().lower()
    if mode not in ("once", "session"):
        return jsonify({"error": "mode 须为 session 或 once"}), 400

    payload = str(body.get("payload") or "").strip()
    text = str(body.get("text") or "")[:800].strip()
    character_id = str(body.get("character_id") or "").strip()

    pkg = loads_package(payload) if payload else None
    voice_note = ""
    if not pkg and character_id:
        if not plugin.config.director_characters_enabled:
            return jsonify({"error": "角色库未启用，请在配置中打开"}), 400
        store = getattr(plugin, "director_characters", None)
        entry = store.get(character_id) if store else None
        if not entry:
            return jsonify({"error": f"未找到角色: {character_id}"}), 400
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
    if not pkg:
        if not text:
            return jsonify({"error": "缺少 character_id / payload / text"}), 400
        pkg = parse_director_input(text)
        if not pkg and plugin.config.director_parse_llm:
            try:
                pkg = await parse_director_with_llm(plugin, text, uid)
            except Exception as e:
                return jsonify({"error": f"LLM 解析失败: {e}"}), 500
        if not pkg:
            return jsonify({"error": "无法识别该场景"}), 400

    final_payload = dumps_package(pkg)
    if not final_payload:
        return jsonify({"error": "场景过长"}), 400

    uset = plugin._get_user_settings(uid)
    # 双层：session→sticky，once→pending；互不覆盖
    if mode == "session":
        uset["director_sticky"] = final_payload
    else:
        uset["director_pending"] = final_payload
    plugin._persist_current_state()
    logger.info(
        "MiMO TTS: director set uid=%s layer=%s scene=%s source=%s character_id=%s origin=webui",
        uid,
        "sticky" if mode == "session" else "pending",
        pkg.scene_name or "(custom)",
        pkg.guidance_source,
        pkg.character_id or "-",
    )
    message = format_director_applied(
        plugin,
        pkg,
        mode,
        voice_id=str(uset.get("voice") or ""),
        voice_note=voice_note,
    )
    return jsonify(
        {
            "status": "ok",
            "uid": uid,
            "mode": mode,
            "layer": "sticky" if mode == "session" else "pending",
            "summary": pkg.summary(),
            "character_id": pkg.character_id,
            "guidance_source": pkg.guidance_source,
            "message": message,
        }
    )


async def api_director_clear(plugin):
    """清除指定 uid 的导演会话状态；有快照且双层清空则恢复进入前音色/模式。

    body 可选 ``layer``：``all``（默认）/ ``sticky`` / ``pending``。
    """
    from quart import jsonify, request

    from .core.director_characters import clear_director_layer

    uid_raw = None
    layer = "all"
    if request.method == "GET":
        uid_raw = request.args.get("uid")
        layer = request.args.get("layer") or "all"
    else:
        body = await request.json or {}
        uid_raw = body.get("uid")
        layer = body.get("layer") or "all"
    uid = _director_uid(uid_raw)
    layer = str(layer or "all").strip().lower()
    if layer not in ("all", "sticky", "pending"):
        return jsonify({"error": "layer 须为 all / sticky / pending"}), 400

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
    return jsonify(
        {
            "status": "ok",
            "uid": uid,
            "layer": layer,
            "cleared": result.get("cleared", []),
            "message": message,
            "restored": result.get("restored", False),
        }
    )


def register_web_apis(context, plugin) -> None:
    """注册 Voice Studio 插件页全部 REST 端点。"""
    p = "astrbot_plugin_mimo_tts"
    routes = [
        ("config", api_get_config, ["GET"], "获取插件配置"),
        ("config/update", api_update_config, ["POST"], "更新插件配置"),
        ("tts", api_tts_synthesize, ["POST"], "TTS 语音合成"),
        ("voices", api_list_voices, ["GET"], "获取音色列表"),
        ("voices/clone-init", api_clone_init, ["POST"], "初始化克隆"),
        ("voices/clone-file", api_clone_file, ["POST"], "上传克隆音频"),
        ("voices/clone-audio", api_clone_audio, ["POST"], "设置克隆音色参考音频（不存在则创建）"),
        ("voices/clone-audio-files", api_clone_audio_files, ["GET"], "可选克隆参考音频文件列表"),
        ("voices/avatar", api_voice_avatar, ["POST"], "上传/移除音色人物头像"),
        ("voices/design", api_design_voice, ["POST"], "注册设计音色"),
        ("voices/clone-style", api_clone_style, ["POST"], "保存克隆音色风格"),
        (
            "voices/clone-style-pool",
            api_clone_style_pool,
            ["GET"],
            "克隆音色风格控制池",
        ),
        (
            "voices/design-style-pool",
            api_design_style_pool,
            ["GET"],
            "设计音色风格控制池",
        ),
        ("voices/style-pool", api_style_pool_import, ["POST"], "批量导入音色风格池"),
        ("voices/delete", api_delete_voice, ["POST"], "删除音色"),
        ("personas", api_list_personas, ["GET"], "AstrBot 人格列表"),
        ("personas/compile", api_compile_persona, ["POST"], "人格编译为风格档案草稿"),
        ("personas/polish", api_polish_persona, ["POST"], "AI 优化档案风格文本"),
        ("providers", api_list_providers, ["GET"], "可用对话模型列表"),
        ("sessions/persona", api_session_persona, ["GET"], "会话当前人格"),
        ("profiles", api_list_profiles, ["GET"], "风格档案列表"),
        ("profiles/save", api_save_profile, ["POST"], "保存风格档案"),
        ("profiles/delete", api_delete_profile, ["POST"], "删除风格档案"),
        ("profiles/avatar", api_profile_avatar, ["POST"], "上传/移除风格档案人物头像"),
        ("profiles/clone-audio", api_profile_clone_audio, ["POST"], "上传/校验风格档案克隆参考音频"),
        ("profiles/migration", api_profile_migration_status, ["GET"], "检测待迁移的旧版自定义音色"),
        ("profiles/migrate", api_profile_migrate, ["POST"], "将旧版自定义音色迁移为风格档案"),
        ("sessions", api_list_sessions, ["GET"], "获取会话配置列表"),
        ("sessions/update", api_update_session, ["POST"], "更新会话配置"),
        ("sessions/delete", api_delete_session, ["POST"], "删除会话配置"),
        ("sessions/reset", api_reset_session, ["POST"], "重置会话配置"),
        ("emotions", api_list_emotions, ["GET"], "获取情感列表"),
        ("constants", api_get_constants, ["GET"], "获取常量数据"),
        ("health", api_health, ["GET"], "健康检查"),
        ("logs", api_get_logs, ["GET"], "获取插件日志"),
        ("logs/stats", api_log_stats, ["GET"], "日志统计"),
        ("director/scenes", api_director_scenes, ["GET"], "导演内置场景与角色"),
        ("director/characters", api_director_characters, ["GET"], "导演角色库列表"),
        ("director/state", api_director_state, ["GET"], "导演会话状态"),
        ("director/parse", api_director_parse, ["POST"], "解析导演场景描述"),
        ("director/apply", api_director_apply, ["POST"], "应用导演场景到会话"),
        ("director/clear", api_director_clear, ["POST", "GET"], "清除导演场景"),
    ]
    for path, fn, methods, desc in routes:
        context.register_web_api(f"/{p}/{path}", partial(fn, plugin), methods, desc)
