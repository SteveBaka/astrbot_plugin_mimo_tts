# -*- coding: utf-8 -*-
"""WebUI API：音色列表、克隆/设计音色、头像与风格控制池。"""

from __future__ import annotations

import base64
import re as _re
from pathlib import Path

from ..core.config import (
    merge_pool_entries,
    parse_clone_pool_payload,
    parse_design_pool_payload,
)
from ._common import _encode_avatar_data_url


async def api_list_voices(plugin):
    from astrbot.api.web import json_response

    from ..core.constants import MIMO_VOICE_LIST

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
    return json_response(
        {
            "builtin": builtin,
            "registered": custom,
            "all": builtin + custom,
        }
    )


async def api_clone_init(plugin):
    from astrbot.api.web import json_response, request

    body = await request.json()
    voice_id = body.get("voice_id", "").strip()
    voice_id = _re.sub(r"[^a-zA-Z0-9_\-\u4e00-\u9fff]", "", voice_id)
    if not voice_id:
        return json_response({"error": "缺少 voice_id"}, status_code=400)
    plugin._pending_clone_voice_id = voice_id
    return json_response({"status": "ok"})


async def api_clone_file(plugin):
    from astrbot.api.web import json_response, request

    voice_id = getattr(plugin, "_pending_clone_voice_id", "")
    if not voice_id:
        return json_response({"error": "请先调用 clone-init"}, status_code=400)
    voice_id = _re.sub(r"[^a-zA-Z0-9_\-\u4e00-\u9fff]", "", voice_id)
    if not voice_id:
        return json_response({"error": "无效的 voice_id"}, status_code=400)
    body = await request.json()
    file_b64 = body.get("file_b64", "")
    filename = body.get("filename", "audio.wav")
    if not file_b64:
        return json_response({"error": "缺少音频数据"}, status_code=400)
    if len(file_b64) > 20 * 1024 * 1024:
        return json_response({"error": "文件过大（最大约 15MB）"}, status_code=400)
    suffix = Path(filename).suffix.lower()
    if suffix not in (".mp3", ".wav"):
        return json_response({"error": "仅支持 mp3/wav 格式"}, status_code=400)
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
    return json_response({"status": "ok", "voice_id": voice_id, "path": str(save_path)})


async def api_clone_audio(plugin):
    """设置克隆音色参考音频：音色不存在时一并创建（上传或指定允许目录内的本地路径）。"""
    from astrbot.api.web import json_response, request

    body = await request.json() or {}
    voice_id = _re.sub(
        r"[^a-zA-Z0-9_\-\u4e00-\u9fff]", "", str(body.get("voice_id", "")).strip()
    )
    if not voice_id:
        return json_response({"error": "缺少 voice_id"}, status_code=400)
    info = plugin._voice_manager.get_voice(voice_id)
    if info and str(info.get("model", "")).lower() != "voiceclone":
        return json_response({"error": f"{voice_id} 已存在且不是克隆音色，请换一个 ID"}, status_code=400)

    existing_name = str((info or {}).get("name", voice_id) or voice_id)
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
                return json_response({"error": str(exc)}, status_code=403)
        else:
            resolved = Path(raw_audio_path)
        if not resolved.exists() or not resolved.is_file():
            return json_response({"error": f"参考音频文件不存在: {raw_audio_path}"}, status_code=400)
        if resolved.suffix.lower() not in (".mp3", ".wav"):
            return json_response({"error": "仅支持 mp3/wav 格式"}, status_code=400)
        final_path = str(resolved)
    else:
        return json_response({"error": "请上传音频文件或提供本地音频路径"}, status_code=400)

    try:
        plugin._voice_manager.register_voice(
            voice_id,
            name=existing_name,
            model="voiceclone",
            audio_path=final_path,
        )
    except PermissionError as exc:
        return json_response({"error": str(exc)}, status_code=403)

    return json_response(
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
    from astrbot.api.web import json_response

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
    return json_response({"files": files})


async def api_voice_avatar(plugin):
    """上传/移除音色人物头像（png/jpg/webp，落盘数据目录 avatars/）。"""
    from astrbot.api.web import json_response, request

    body = await request.json() or {}
    voice_id = _re.sub(
        r"[^a-zA-Z0-9_\-\u4e00-\u9fff]", "", str(body.get("voice_id", "")).strip()
    )
    if not voice_id:
        return json_response({"error": "缺少 voice_id"}, status_code=400)
    info = plugin._voice_manager.get_voice(voice_id)
    if not info:
        return json_response({"error": f"未找到音色: {voice_id}"}, status_code=404)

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

    avatar_dir = plugin._data_dir / "avatars"
    avatar_dir.mkdir(parents=True, exist_ok=True)
    save_path = (avatar_dir / f"{voice_id}{suffix}").resolve()
    save_path.write_bytes(img_bytes)
    if old_path and old_path != str(save_path):
        _drop_old_file(old_path)
    plugin._voice_manager.set_avatar(voice_id, str(save_path))
    return json_response(
        {"status": "ok", "voice_id": voice_id, "avatar_filename": save_path.name}
    )


async def api_design_voice(plugin):
    """注册设计音色 / 保存 per-voice 设计描述（WebUI 一键保存 + 设计池行内编辑）。

    description 允许为空（设计池行内清空 = 回退全局 design_voice_description）；
    v2.2.9 起写入配置「设计音色风格控制池」（与配置面板联动权威数据源）。
    """
    from astrbot.api.web import json_response, request

    body = await request.json()
    voice_id = _re.sub(
        r"[^a-zA-Z0-9_\-\u4e00-\u9fff]", "", body.get("voice_id", "").strip()
    )
    description = body.get("description", "").strip()[:500]
    name = _re.sub(
        r"[^a-zA-Z0-9_\-\u4e00-\u9fff]", "", body.get("name", voice_id).strip()
    )[:50]
    if not voice_id:
        return json_response({"error": "缺少 voice_id"}, status_code=400)
    plugin._voice_manager.register_voice(
        voice_id,
        name=name,
        model="voicedesign",
        description=description,
    )
    # v2.2.9：写入配置「设计音色风格控制池」（与配置面板联动权威数据源）
    plugin.config.upsert_design_pool_entry(voice_id, description)
    return json_response({"status": "ok", "voice_id": voice_id})


async def api_design_style_pool(plugin):
    """设计音色风格控制池（v2.2.9）：全局描述 + 各设计音色 per-voice 描述。

    数据源为配置 ``design_style_pool``（与配置面板联动）；描述可填
    style_examples 分类名（方案 A），供 WebUI 音色管理页查看/行内编辑。
    """
    from astrbot.api.web import json_response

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
    return json_response(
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
    from astrbot.api.web import json_response, request

    body = await request.json()
    voice_id = _re.sub(
        r"[^a-zA-Z0-9_\-\u4e00-\u9fff]", "", body.get("voice_id", "").strip()
    )
    style = body.get("style", "").strip()[:500]
    audio_tags = body.get("audio_tags", "").strip()[:500]
    if not voice_id:
        return json_response({"error": "缺少 voice_id"}, status_code=400)
    info = plugin._voice_manager.get_voice(voice_id)
    if not info or str(info.get("model", "")).lower() != "voiceclone":
        return json_response({"error": f"未找到克隆音色: {voice_id}"}, status_code=404)
    plugin.config.upsert_clone_pool_entry(voice_id, style, audio_tags)
    return json_response({"status": "ok", "voice_id": voice_id})


async def api_clone_style_pool(plugin):
    """克隆音色风格控制池（v2.2.7）：全局风格/标签 + 各克隆音色 per-voice 记录。

    供 WebUI 音色管理页查看/管理"音色风格控制标签池"——展示每个克隆
    音色保存的风格控制与音频标签（空 = 用全局）。v2.2.8 起数据源为配置
    ``clone_style_pool``（与配置面板联动）。
    """
    from astrbot.api.web import json_response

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
    return json_response(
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
    from astrbot.api.web import json_response, request

    from astrbot.api import logger

    body = await request.json() or {}
    kind = str(body.get("kind", "")).strip().lower()
    mode = str(body.get("mode", "merge")).strip().lower()
    if kind not in ("clone", "design"):
        return json_response({"error": "kind 须为 clone / design"}, status_code=400)
    if mode not in ("merge", "replace"):
        return json_response({"error": "mode 须为 merge / replace"}, status_code=400)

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
    return json_response(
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
    from astrbot.api.web import json_response, request

    body = await request.json()
    voice_id = body.get("voice_id", "")
    if not voice_id:
        return json_response({"error": "缺少 voice_id"}, status_code=400)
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
        return json_response({"status": "ok"})
    return json_response({"error": f"未找到音色: {voice_id}"}, status_code=404)
