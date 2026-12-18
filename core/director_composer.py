# -*- coding: utf-8 -*-
"""导演模式组合层：覆盖合并 + 固定中文骨架渲染。

只填空档：显式速度等会过滤 guidance 中对应提示，不改用户设置本身。
"""

from __future__ import annotations

import re
from typing import Optional

from .director_assets import (
    SKELETON_CHARACTER,
    SKELETON_GUIDANCE,
    SKELETON_SCENE,
)
from .director_package import ScenePackage, loads_package
from .scene_profile import find_scene_profile
from .voice_profile import profile_director_package

_SPEED_CUES = re.compile(
    r"(极慢|缓慢|稍慢|稍快|急促|语速偏慢|语速稍快|语速很慢|很慢)",
)


def filter_conflicts(pkg: ScenePackage, uset: Optional[dict] = None) -> ScenePackage:
    """按会话显式设置过滤 guidance 冲突提示（只读 uset，不修改 uset）。"""
    uset = uset or {}
    guidance = pkg.guidance
    if not guidance:
        return pkg

    try:
        speed = float(uset.get("speed", 1.0) or 1.0)
    except (TypeError, ValueError):
        speed = 1.0
    if abs(speed - 1.0) > 1e-6:
        guidance = _SPEED_CUES.sub("", guidance)
        guidance = re.sub(r"\n{3,}", "\n\n", guidance).strip()

    return ScenePackage(
        scene_name=pkg.scene_name,
        character_id=pkg.character_id,
        scene_profile_id=pkg.scene_profile_id,
        character=pkg.character,
        scene=pkg.scene,
        guidance=guidance,
        style_words=list(pkg.style_words),
        guidance_source=pkg.guidance_source,
    )


def render_user_text(pkg: ScenePackage) -> str:
    """渲染固定中文三维骨架；空段整段省略。"""
    if pkg is None or pkg.is_empty():
        return ""
    parts: list[str] = []
    if pkg.character:
        parts.append(SKELETON_CHARACTER.format(character=pkg.character.strip()))
    if pkg.scene:
        parts.append(SKELETON_SCENE.format(scene=pkg.scene.strip()))
    guidance = (pkg.guidance or "").strip()
    if not guidance and pkg.style_words:
        guidance = "整体偏" + "、".join(pkg.style_words) + "，语气自然。"
    if guidance:
        parts.append(SKELETON_GUIDANCE.format(guidance=guidance))
    return "\n".join(parts)


def merge_director_into_prompt(base_prompt: str, director_text: str) -> str:
    """base 控制短句与导演骨架拼接；骨架含换行时独立成块。"""
    head = str(base_prompt or "").strip()
    body = str(director_text or "").strip()
    if not head:
        return body
    if not body:
        return head
    if "\n" in body:
        return f"{head}\n{body}"
    return f"{head}，{body}"


def resolve_effective_director(
    uset: Optional[dict] = None,
    characters=None,
    scene_profiles=None,
    profile: Optional[dict] = None,
) -> tuple[Optional[ScenePackage], str]:
    """导演层优先级：pending > sticky > 档案默认导演场景。

    返回 ``(pkg, layer)``；``layer`` ∈ ``{"", "pending", "sticky", "profile"}``。
    ``characters`` 为可选 CharacterStore；命中 ``character_id`` 时用库内容展开。
    ``scene_profiles`` 为场景档案库列表；命中 ``scene_profile_id`` 时用最新内容展开。
    """
    uset = uset or {}
    pending = loads_package(uset.get("director_pending"))
    if pending:
        pkg = _expand_scene_profile(
            _expand_character(pending, characters), scene_profiles
        )
        return pkg, "pending"
    sticky = loads_package(uset.get("director_sticky"))
    if sticky:
        pkg = _expand_scene_profile(
            _expand_character(sticky, characters), scene_profiles
        )
        return pkg, "sticky"
    if profile:
        pkg = profile_director_package(profile, scene_profiles)
        if pkg:
            return _expand_scene_profile(pkg, scene_profiles), "profile"
    return None, ""


def _expand_character(pkg: ScenePackage, characters=None) -> ScenePackage:
    """按 character_id 从角色库刷新 character/guidance；无库或未命中则原样。"""
    if not pkg or not pkg.character_id or characters is None:
        return pkg
    entry = characters.get(pkg.character_id)
    if not entry:
        return pkg
    character = str(entry.get("character") or pkg.character or "")
    guidance = str(entry.get("baseline_guidance") or pkg.guidance or "")
    scene = pkg.scene or str(entry.get("scene") or "")
    return ScenePackage(
        scene_name=pkg.scene_name or str(entry.get("name") or ""),
        character_id=pkg.character_id,
        scene_profile_id=pkg.scene_profile_id,
        character=character,
        scene=scene,
        guidance=guidance,
        style_words=list(pkg.style_words or entry.get("style_words") or []),
        guidance_source=pkg.guidance_source,
    )


def _expand_scene_profile(
    pkg: ScenePackage, scene_profiles: Optional[list[dict]]
) -> ScenePackage:
    """按 scene_profile_id 从场景档案库刷新内容；未命中则保留内联快照。"""
    if not pkg or not pkg.scene_profile_id or not scene_profiles:
        return pkg
    entry = find_scene_profile(scene_profiles, pkg.scene_profile_id)
    if not entry:
        return pkg
    return ScenePackage(
        scene_name=str(entry.get("name") or pkg.scene_name or ""),
        character_id=pkg.character_id,
        scene_profile_id=pkg.scene_profile_id,
        character=str(entry.get("character") or pkg.character or ""),
        scene=str(entry.get("scene") or pkg.scene or ""),
        guidance=str(entry.get("guidance") or pkg.guidance or ""),
        style_words=list(entry.get("style_words") or pkg.style_words or []),
        guidance_source=pkg.guidance_source or "profile",
    )


def director_state_label(
    uset: Optional[dict] = None, has_profile_director: bool = False
) -> str:
    """合成日志标注：pending / sticky / pending+sticky / profile / 空。"""
    uset = uset or {}
    has_pending = bool(str(uset.get("director_pending") or "").strip())
    has_sticky = bool(str(uset.get("director_sticky") or "").strip())
    if has_pending and has_sticky:
        return "pending+sticky"
    if has_pending:
        return "pending"
    if has_sticky:
        return "sticky"
    if has_profile_director:
        return "profile"
    return ""


def director_status_label(
    enabled: bool,
    uset: Optional[dict] = None,
    *,
    characters=None,
    scene_profiles: Optional[list[dict]] = None,
    profile: Optional[dict] = None,
) -> str:
    """/ttsconfig 导演模式状态：未启用 / 已启用 / 已启用 · 场景档案「名」。"""
    if not enabled:
        return "未启用"
    pkg, _layer = resolve_effective_director(
        uset,
        characters=characters,
        scene_profiles=scene_profiles,
        profile=profile,
    )
    if pkg and pkg.scene_profile_id:
        name = ""
        for entry in scene_profiles or []:
            if str(entry.get("id") or "") == pkg.scene_profile_id:
                name = str(entry.get("name") or "").strip()
                break
        name = name or str(pkg.scene_name or pkg.scene_profile_id).strip()
        if name:
            return f"已启用 · 场景档案「{name}」"
    return "已启用"


def format_director_status(
    uset: Optional[dict] = None,
    profile: Optional[dict] = None,
    scene_profiles: Optional[list[dict]] = None,
) -> str:
    """/direct 查看态文案：显示已设置的层；无会话层时显示档案默认场景。"""
    uset = uset or {}
    sticky = loads_package(uset.get("director_sticky"))
    pending = loads_package(uset.get("director_pending"))
    fallback = (
        profile_director_package(profile, scene_profiles) if profile else None
    )
    if not sticky and not pending:
        if not fallback:
            return ""
        return (
            f"档案默认场景（兜底）: {fallback.summary()}\n"
            "设置会话场景: /direct <场景|角色|三维稿>　"
            "临时一次: /direct once <场景|角色|三维稿>"
        )
    lines: list[str] = []
    if sticky:
        lines.append(f"会话常驻配置: {sticky.summary()}")
    if pending:
        lines.append(f"一次性配置（优先）: {pending.summary()}")
    if fallback:
        lines.append(f"档案默认场景（兜底）: {fallback.summary()}")
    lines.append("清除: /direct off　临时一次: /direct once <场景|角色名>")
    return "\n".join(lines)


def apply_director_to_prompt(
    base_prompt: str,
    uset: Optional[dict] = None,
    characters=None,
    scene_profiles=None,
    profile: Optional[dict] = None,
) -> str:
    """从 uset 双层 + 档案默认场景合成最终 user 控制稿；无包时原样返回。

    ``base_prompt`` 已含 emotion/style_hint 等（build_control_prompt），
    此处只把导演骨架拼接在后，避免重复注入 style_hint。
    优先级：pending > sticky > 档案默认导演场景；不合并两层。
    ``characters``：可选 CharacterStore，按 character_id 展开库内容。
    """
    uset = uset or {}
    pkg, _layer = resolve_effective_director(
        uset,
        characters=characters,
        scene_profiles=scene_profiles,
        profile=profile,
    )
    if not pkg:
        return base_prompt
    pkg = filter_conflicts(pkg, uset)
    director_text = render_user_text(pkg)
    if not director_text:
        return base_prompt
    return merge_director_into_prompt(base_prompt, director_text)
