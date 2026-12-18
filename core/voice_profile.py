# -*- coding: utf-8 -*-
"""风格档案（Voice Profile）：可复用的声音表现配置，供多个会话引用。

档案只管「声音怎么表现」，不管功能开关（tts_enabled / 分段 / 润色 / 文字
回传等）——那些留在会话层，避免档案变成半个会话设置。

优先级（高 → 低）：
    单次请求 override > 档案 > 会话字段 > 全局配置

档案是**引用**而非拷贝：会话只存 ``profile_id``，改档案即同步到所有引用
它的会话。这正是档案与「一次性套用设置」的区别，也是维护成本的分水岭。
"""

from __future__ import annotations

import json
import re
from typing import Any, Optional

from .director_package import ScenePackage, sanitize_package
from .scene_profile import (
    find_scene_profile,
    normalize_style_words,
    scene_profile_to_package,
)

# 档案覆盖的声音表现字段；未列出的会话字段不受档案影响。
# 字段名与合成链路实际读取的键一致（含 clone/design 的 override 键），
# 这样 apply_voice_profile 直接产生生效值，无需中间映射。
VOICE_PROFILE_FIELDS: tuple[str, ...] = (
    "style_hint",
    "voice",
    "emotion",
    "speed",
    "pitch",
    "sing_style",
    "tts_mode",
    "design_description",
    "clone_style_prompt",
    "clone_audio_tags",
    "clone_audio_path",
)

# 空值语义：这些值视为「不覆盖」，留给会话/全局决定。
_SPEED_UNSET = 0
_PITCH_UNSET = None

# 导演场景字段不进 VOICE_PROFILE_FIELDS：它们不直接覆盖会话同名字段，
# 而是作为导演注入的兜底层（优先级：/direct pending > sticky > 档案导演）。
VOICE_PROFILE_DIRECTOR_FIELDS: tuple[str, ...] = (
    "director_scene_id",
    "director_scene_name",
    "director_character",
    "director_scene",
    "director_guidance",
    "director_style_words",
)

# 能力声明：这个档案在哪些输出模式下有内容可读，仅作提示与校验，
# 不进 VOICE_PROFILE_FIELDS——输出模式仍由会话/单次请求决定。
_PROFILE_MODES: tuple[str, ...] = ("default", "clone", "design", "sing")
_MODE_ALIASES = {
    "默认": "default",
    "克隆": "clone",
    "设计": "design",
    "唱歌": "sing",
}


def _normalize_modes(raw: Any) -> list[str]:
    """归一化 ``modes`` 声明：支持列表或逗号分隔字符串，未知值丢弃。"""
    if isinstance(raw, str):
        items: list[Any] = re.split(r"[,\s/|，、]+", raw)
    elif isinstance(raw, (list, tuple)):
        items = list(raw)
    else:
        items = []
    out: list[str] = []
    for item in items:
        mode = str(item or "").strip().lower()
        mode = _MODE_ALIASES.get(mode, mode)
        if mode in _PROFILE_MODES and mode not in out:
            out.append(mode)
    return out


def _loads_lenient(text: str) -> Any:
    """JSON 解析，容错首尾非 JSON 噪声（配置编辑器常带说明文字）。"""
    try:
        return json.loads(text)
    except (json.JSONDecodeError, ValueError):
        pass
    start = text.find("[")
    end = text.rfind("]")
    if 0 <= start < end:
        try:
            return json.loads(text[start : end + 1])
        except (json.JSONDecodeError, ValueError):
            return None
    return None


def _num(value: Any, lo: float, hi: float, default: float) -> float:
    try:
        return max(lo, min(hi, float(value)))
    except (TypeError, ValueError):
        return default


def normalize_voice_profile(entry: Any) -> Optional[dict]:
    """把单条配置条目归一化为 VoiceProfile 字典；非法返回 None。"""
    if not isinstance(entry, dict):
        return None
    pid = str(entry.get("id", "") or "").strip()
    if not pid:
        return None

    speed_raw = entry.get("speed", _SPEED_UNSET)
    try:
        speed_val = float(speed_raw)
    except (TypeError, ValueError):
        speed_val = float(_SPEED_UNSET)
    speed = _SPEED_UNSET if speed_val == _SPEED_UNSET else _num(speed_val, 0.5, 2.0, 1.0)

    pitch_raw = entry.get("pitch", _PITCH_UNSET)
    if pitch_raw is None:
        pitch = _PITCH_UNSET
    else:
        try:
            pitch = int(round(_num(pitch_raw, -12, 12, 0)))
        except (TypeError, ValueError):
            pitch = _PITCH_UNSET

    return {
        "id": pid,
        "name": str(entry.get("name", "") or pid).strip()[:50],
        "style_hint": str(entry.get("style_hint", "") or "").strip()[:800],
        "design_description": str(entry.get("design_description", "") or "").strip()[
            :800
        ],
        "preview_text": str(entry.get("preview_text", "") or "").strip()[:300],
        "voice": str(entry.get("voice", "") or "").strip()[:64],
        "emotion": str(entry.get("emotion", "") or "").strip()[:20],
        "speed": speed,
        "pitch": pitch,
        "clone_style_prompt": str(entry.get("clone_style_prompt", "") or "").strip()[
            :800
        ],
        "clone_audio_tags": str(entry.get("clone_audio_tags", "") or "").strip()[:200],
        "clone_audio_path": str(entry.get("clone_audio_path", "") or "").strip()[:500],
        "avatar": str(entry.get("avatar", "") or "").strip()[:500],
        # 唱歌演绎：风格库组名，或未命中组名时按内联描述走 user 通道
        "sing_style": str(entry.get("sing_style", "") or "").strip()[:800],
        "tts_mode": str(entry.get("tts_mode", "") or "").strip()[:16],
        "source_persona_id": str(entry.get("source_persona_id", "") or "").strip()[:64],
        "source_character_id": str(entry.get("source_character_id", "") or "").strip()[:40],
        "notes": str(entry.get("notes", "") or "").strip()[:500],
        "modes": _normalize_modes(entry.get("modes")),
        "director_scene_id": str(entry.get("director_scene_id", "") or "").strip()[:40],
        "director_scene_name": str(entry.get("director_scene_name", "") or "").strip()[:40],
        "director_character": str(entry.get("director_character", "") or "").strip()[:200],
        "director_scene": str(entry.get("director_scene", "") or "").strip()[:200],
        "director_guidance": str(entry.get("director_guidance", "") or "").strip()[:400],
        "director_style_words": normalize_style_words(
            entry.get("director_style_words"), 8
        ),
    }


def normalize_voice_profiles(raw: Any) -> list[dict]:
    """归一化配置 ``voice_profiles``（JSON 字符串或列表）→ list[VoiceProfile]。

    容错：解析失败/非法项跳过，不整体报错。
    """
    if isinstance(raw, list):
        entries = raw
    elif isinstance(raw, dict):
        entries = [raw]
    elif isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        parsed = _loads_lenient(text)
        if isinstance(parsed, dict):
            parsed = [parsed]
        if not isinstance(parsed, list):
            return []
        entries = parsed
    else:
        return []
    profiles = []
    for entry in entries:
        p = normalize_voice_profile(entry)
        if p:
            profiles.append(p)
    return profiles


def find_voice_profile(profiles: list[dict], profile_id: str) -> Optional[dict]:
    profile_id = str(profile_id or "").strip()
    if not profile_id:
        return None
    for p in profiles:
        if p.get("id") == profile_id:
            return p
    return None


def find_profile_by_name_or_id(profiles: list[dict], query: str) -> Optional[dict]:
    """按 id 优先、其次按 name 精确匹配档案，供聊天指令切换使用。"""
    q = str(query or "").strip()
    if not q:
        return None
    for p in profiles:
        if str(p.get("id", "") or "").strip() == q:
            return p
    for p in profiles:
        if str(p.get("name", "") or "").strip() == q:
            return p
    return None


def sing_overrides_from_profile(profile: dict) -> dict:
    """从档案抽取唱歌一次性覆盖字段（演绎 + 音色/语速/音高），不落会话。"""
    out: dict[str, Any] = {}
    style = str(profile.get("sing_style", "") or "").strip()
    out["sing_style_override"] = style or str(profile.get("name", "") or "").strip()
    if profile.get("voice"):
        out["voice"] = str(profile["voice"]).strip()
    if profile.get("speed"):
        out["speed"] = float(profile["speed"])
    if profile.get("pitch") is not None:
        out["pitch"] = int(profile["pitch"])
    return out


def list_profiles_for_mode(profiles: list[dict], mode: str) -> list[dict]:
    """筛选可在指定输出模式下直接使用的风格档案。"""
    target = str(mode or "").strip().lower()
    out: list[dict] = []
    for p in profiles or []:
        if not isinstance(p, dict) or not profile_mode_allowed(p, target):
            continue
        if target == "clone":
            if str(p.get("clone_audio_path", "") or "").strip():
                out.append(p)
        elif target == "design":
            if str(p.get("design_description", "") or "").strip():
                out.append(p)
        elif target == "sing":
            if str(p.get("sing_style", "") or "").strip():
                out.append(p)
        else:
            out.append(p)
    return out


def profile_overrides(profile: Optional[dict]) -> dict:
    """抽出档案中「真正要覆盖」的字段，空值一律不参与覆盖。"""
    if not profile:
        return {}
    out: dict[str, Any] = {}
    for key in VOICE_PROFILE_FIELDS:
        value = profile.get(key)
        if key == "speed":
            if value and value != _SPEED_UNSET:
                out[key] = value
            continue
        if key == "pitch":
            if value is not None and value != _PITCH_UNSET:
                out[key] = value
            continue
        if str(value or "").strip():
            out[key] = value
    return out


def apply_voice_profile(uset: dict, profile: Optional[dict]) -> dict:
    """把档案字段套到会话设置上，返回新的 dict（不改入参）。

    档案优先于会话字段——这保证「改档案即同步到所有引用它的会话」。
    单次请求 override 在调用方合并，天然高于本层。
    """
    overrides = profile_overrides(profile)
    if not overrides:
        return uset
    return {**uset, **overrides}


def profile_director_package(
    profile: Optional[dict],
    scene_profiles: Optional[list[dict]] = None,
) -> Optional[ScenePackage]:
    """从风格档案解析默认导演场景包（档案导演层）。

    ``director_scene_id`` 优先：命中场景档案库时展开其最新内容；未命中或未设置
    时回退档案内联的导演字段。无任何导演内容返回 None。
    """
    if not profile:
        return None
    scene_id = str(profile.get("director_scene_id", "") or "").strip()
    if scene_id and scene_profiles:
        entry = find_scene_profile(scene_profiles, scene_id)
        if entry:
            pkg = scene_profile_to_package(entry)
            if pkg:
                return pkg

    character = str(profile.get("director_character", "") or "").strip()
    scene = str(profile.get("director_scene", "") or "").strip()
    guidance = str(profile.get("director_guidance", "") or "").strip()
    words = profile.get("director_style_words") or []
    if isinstance(words, str):
        words = normalize_style_words(words, 8)
    if not (character or scene or guidance or words):
        return None
    return sanitize_package(
        {
            "scene_name": str(profile.get("director_scene_name", "") or "").strip()
            or str(profile.get("name", "") or "").strip(),
            "character": character,
            "scene": scene,
            "guidance": guidance,
            "style_words": words,
            "guidance_source": "profile",
        }
    )


def profile_mode_allowed(profile: Optional[dict], mode: str) -> bool:
    """档案在该模式下是否可用；未声明 ``modes`` 视为不限制。"""
    modes = list((profile or {}).get("modes") or [])
    target = str(mode or "").strip().lower()
    if not modes or not target:
        return True
    return target in modes


def voice_mode_allowed(profiles: list[dict], voice_id: str, mode: str) -> bool:
    """音色在该模式下能否被列出/切换。

    约束来自绑定到该音色的档案声明：没有绑定档案、或任一绑定档案声明
    允许该模式，即通过——一个音色被多个档案复用时不会因为其中一个
    声明保守就整体不可用。
    """
    vid = str(voice_id or "").strip()
    if not vid:
        return True
    bound = [
        p
        for p in (profiles or [])
        if isinstance(p, dict) and str(p.get("voice", "") or "").strip() == vid
    ]
    if not bound:
        return True
    return any(profile_mode_allowed(p, mode) for p in bound)


def count_profile_usage(user_settings: dict) -> dict[str, int]:
    """统计每个档案被多少会话引用（会话设置里的 ``profile_id``）。

    供 WebUI 档案卡片显示「引用 N 个会话」；只读不改状态。
    """
    counts: dict[str, int] = {}
    for settings in (user_settings or {}).values():
        if not isinstance(settings, dict):
            continue
        profile_id = str(settings.get("profile_id", "") or "").strip()
        if profile_id:
            counts[profile_id] = counts.get(profile_id, 0) + 1
    return counts
