# -*- coding: utf-8 -*-
"""Voice management handlers: /voice, /voices, /ttsswitch, /voiceclone, /voicedesign."""

from __future__ import annotations

from astrbot.api.event import AstrMessageEvent, MessageEventResult

from ..core.constants import (
    MIMO_VOICE_LIST,
)
from ..core.voice_profile import (
    find_profile_by_name_or_id,
    list_profiles_for_mode,
    profile_mode_allowed,
    voice_mode_allowed,
)


async def handle_voice(plugin, event: AstrMessageEvent):
    """/voice [音色名]"""
    arg = plugin._parse_cmd(event, "/voice")
    uid, _ = plugin._get_event_settings(event)

    if not arg:
        uset = plugin._get_user_settings(uid)
        lines = [f"当前音色: {uset['voice']}", "", "内置音色:"]
        for v in MIMO_VOICE_LIST:
            lines.append(f"  {v['id']:10s} {v['name']}  ({v['gender']}声 {v['style']})")
        lines.append("")
        lines.append("用法: /voice <音色ID>")
        yield MessageEventResult().message("\n".join(lines))
        return

    resolved = plugin._resolve_voice(arg)
    plugin._get_user_settings(uid)["voice"] = resolved
    plugin._persist_current_state()
    yield MessageEventResult().message(f"[✓] 音色已切换为: {resolved}")


async def handle_voices(plugin, event: AstrMessageEvent):
    """List all built-in voices."""
    lines = ["MiMO 内置音色:", ""]
    for v in MIMO_VOICE_LIST:
        lines.append(f"  {v['id']:10s} {v['name']}  ({v['gender']}声 · {v['style']})")
    lines.append(f"\n共 {len(MIMO_VOICE_LIST)} 种  |  用法: /voice <音色ID>")
    yield MessageEventResult().message("\n".join(lines))


async def handle_ttsswitch(plugin, event: AstrMessageEvent):
    """/ttsswitch [default|design|clone] — 切换 TTS 输出来源模式"""
    arg = plugin._parse_cmd(event, "/ttsswitch")
    uid, uset = plugin._get_event_settings(event)

    if not arg:
        mode = plugin._resolve_tts_mode(uid)
        lines = [
            f"当前输出模式: {plugin._tts_mode_label(mode)} ({mode})",
            f"配置默认模式: {plugin._tts_mode_label(plugin._normalize_tts_mode(plugin.config.tts_output_mode))}",
            f"默认音色: {plugin.config.default_voice}",
            f"设计音色ID: {plugin.config.design_voice_id or '(未配置)'}",
            f"克隆音色ID: {plugin.config.clone_voice_id or '(未配置)'}",
            "",
            "用法: /ttsswitch <default|design|clone>",
            "也支持中文: /ttsswitch 默认 /设计 /克隆",
        ]
        yield MessageEventResult().message("\n".join(lines))
        return

    mode = plugin._normalize_tts_mode(arg)
    uset["tts_mode"] = mode
    plugin._persist_current_state()
    yield MessageEventResult().message(
        f"[✓] TTS 输出模式已切换为: {plugin._tts_mode_label(mode)} ({mode})"
    )


async def handle_voiceclone(plugin, event: AstrMessageEvent):
    """/voiceclone [档案名] — 列出或切换克隆风格档案（创建/管理在 WebUI 音色管理）"""
    try:
        arg = plugin._parse_cmd(event, "/voiceclone")
        profiles = plugin.config.voice_profiles
        if not arg:
            clone_profiles = list_profiles_for_mode(profiles, "clone")
            legacy_voices = [
                v
                for v in plugin._voice_manager.list_voices()
                if v.get("model") == "voiceclone"
                and voice_mode_allowed(profiles, v.get("voice_id"), "clone")
            ]
            lines = [
                "用法: /voiceclone <档案名或ID>",
                "创建/编辑/删除风格档案请到 WebUI 插件页 → 音色管理。",
            ]
            if clone_profiles:
                lines.append("\n可用克隆风格档案:")
                for p in clone_profiles:
                    label = p.get("name") or p["id"]
                    suffix = f" ({p['id']})" if label != p["id"] else ""
                    lines.append(f"  {label}{suffix}")
            if legacy_voices:
                lines.append("\n待迁移的旧版克隆音色（建议在 WebUI 音色管理一键迁移）:")
                for v in legacy_voices:
                    lines.append(f"  {v['voice_id']}")
            if not clone_profiles and not legacy_voices:
                lines.append("\n暂无可用的克隆风格档案。")
            yield MessageEventResult().message("\n".join(lines))
            return

        query = arg.strip()
        prof = find_profile_by_name_or_id(profiles, query)
        if prof is not None:
            if not profile_mode_allowed(prof, "clone"):
                yield MessageEventResult().message(
                    f"[X] 风格档案「{prof.get('name') or prof['id']}」未声明用于克隆模式，可在 WebUI 音色管理调整可用模式。"
                )
                return
            if not str(prof.get("clone_audio_path", "") or "").strip():
                yield MessageEventResult().message(
                    f"[X] 风格档案「{prof.get('name') or prof['id']}」尚未配置克隆参考音频，请到 WebUI 音色管理上传。"
                )
                return
            uid, _ = plugin._get_event_settings(event)
            uset = plugin._get_user_settings(uid)
            uset["profile_id"] = prof["id"]
            uset["tts_mode"] = "clone"
            plugin._persist_current_state()
            label = prof.get("name") or prof["id"]
            yield MessageEventResult().message(
                f"[✓] 已切换克隆风格档案为: {label}\n  输出模式已自动切换为「克隆」，可直接使用 TTS"
            )
            return

        # 未迁移的旧版克隆音色兼容兜底
        info = plugin._voice_manager.get_voice(query)
        if info and info.get("model") == "voiceclone":
            uid, _ = plugin._get_event_settings(event)
            uset = plugin._get_user_settings(uid)
            uset["profile_id"] = ""
            uset["voice"] = query
            uset["tts_mode"] = "clone"
            plugin._persist_current_state()
            yield MessageEventResult().message(
                f"[✓] 已切换旧版克隆音色为: {query}\n"
                "  输出模式已自动切换为「克隆」（建议到 WebUI 音色管理一键迁移为风格档案）"
            )
            return

        yield MessageEventResult().message(
            f"[X] 未找到克隆风格档案: {query}\n"
            "新增或管理风格档案请到 WebUI 插件页 → 音色管理。"
        )
    except Exception as e:
        yield MessageEventResult().message(f"! {e}")


async def handle_voicedesign(plugin, event: AstrMessageEvent):
    """/voicedesign [档案名] — 列出或切换设计风格档案（创建/管理在 WebUI 音色管理）"""
    arg = plugin._parse_cmd(event, "/voicedesign")
    profiles = plugin.config.voice_profiles
    if not arg:
        design_profiles = list_profiles_for_mode(profiles, "design")
        legacy_voices = [
            v
            for v in plugin._voice_manager.list_voices()
            if v.get("model") == "voicedesign"
            and voice_mode_allowed(profiles, v.get("voice_id"), "design")
        ]
        lines = [
            "用法: /voicedesign <档案名或ID>",
            "创建/编辑/删除风格档案请到 WebUI 插件页 → 音色管理。",
        ]
        if design_profiles:
            lines.append("\n可用设计风格档案:")
            for p in design_profiles:
                label = p.get("name") or p["id"]
                suffix = f" ({p['id']})" if label != p["id"] else ""
                lines.append(f"  {label}{suffix}")
        if legacy_voices:
            lines.append("\n待迁移的旧版设计音色（建议在 WebUI 音色管理一键迁移）:")
            for v in legacy_voices:
                lines.append(f"  {v['voice_id']}")
        if not design_profiles and not legacy_voices:
            lines.append("\n暂无可用的设计风格档案。")
        yield MessageEventResult().message("\n".join(lines))
        return

    query = arg.strip()
    prof = find_profile_by_name_or_id(profiles, query)
    if prof is not None:
        if not profile_mode_allowed(prof, "design"):
            yield MessageEventResult().message(
                f"[X] 风格档案「{prof.get('name') or prof['id']}」未声明用于设计模式，可在 WebUI 音色管理调整可用模式。"
            )
            return
        if not str(prof.get("design_description", "") or "").strip():
            yield MessageEventResult().message(
                f"[X] 风格档案「{prof.get('name') or prof['id']}」尚未填写音色描述，请到 WebUI 音色管理补充。"
            )
            return
        uid, _ = plugin._get_event_settings(event)
        uset = plugin._get_user_settings(uid)
        uset["profile_id"] = prof["id"]
        uset["tts_mode"] = "design"
        plugin._persist_current_state()
        label = prof.get("name") or prof["id"]
        yield MessageEventResult().message(
            f"[✓] 已切换设计风格档案为: {label}\n  输出模式已自动切换为「设计」，可直接使用 TTS"
        )
        return

    # 未迁移的旧版设计音色兼容兜底
    info = plugin._voice_manager.get_voice(query)
    if info and info.get("model") == "voicedesign":
        uid, _ = plugin._get_event_settings(event)
        uset = plugin._get_user_settings(uid)
        uset["profile_id"] = ""
        uset["voice"] = query
        uset["tts_mode"] = "design"
        plugin._persist_current_state()
        yield MessageEventResult().message(
            f"[✓] 已切换旧版设计音色为: {query}\n"
            "  输出模式已自动切换为「设计」（建议到 WebUI 音色管理一键迁移为风格档案）"
        )
        return

    yield MessageEventResult().message(
        f"[X] 未找到设计风格档案: {query}\n"
        "新增或管理风格档案请到 WebUI 插件页 → 音色管理。"
    )
