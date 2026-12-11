# -*- coding: utf-8 -*-
"""Voice management handlers: /voice, /voices, /ttsswitch, /voiceclone, /voicegen."""

from __future__ import annotations

from astrbot.api.event import AstrMessageEvent, MessageEventResult

from ..core.constants import (
    MIMO_VOICE_LIST,
)
from ..core.voice_profile import voice_mode_allowed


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
    """/voiceclone [音色名|cancel <音色名>] — 克隆音色切换/列表/取消注册（创建在 WebUI）"""
    try:
        arg = plugin._parse_cmd(event, "/voiceclone")
        if not arg:
            voices = [
                v
                for v in plugin._voice_manager.list_voices()
                if v.get("model") == "voiceclone"
                and voice_mode_allowed(
                    plugin.config.voice_profiles, v.get("voice_id"), "clone"
                )
            ]
            lines = [
                "用法:",
                "  /voiceclone <音色名>        — 切换到已注册的克隆音色",
                "  /voiceclone cancel <音色名> — 取消注册某个克隆音色",
                "",
                "创建/修改克隆音色：WebUI 插件页 → 音色管理（风格档案 / 已配置音色卡片）",
            ]
            if voices:
                lines.append("\n已注册的克隆音色:")
                for v in voices:
                    lines.append(f"  {v['voice_id']}")
            yield MessageEventResult().message("\n".join(lines))
            return

        if arg.lower().startswith("cancel "):
            vid = arg[7:].strip()
            if not vid:
                yield MessageEventResult().message("用法: /voiceclone cancel <音色名>")
                return
            info = plugin._voice_manager.get_voice(vid)
            if not info or info.get("model") != "voiceclone":
                yield MessageEventResult().message(f"[X] 未找到已注册的克隆音色: {vid}")
                return
            plugin._voice_manager.remove_voice(vid)
            if str(plugin.config.clone_voice_id or "").strip() == vid:
                plugin.config.set("clone_voice_id", "")
            uid, _ = plugin._get_event_settings(event)
            us = plugin._get_user_settings(uid)
            if us.get("voice") == vid:
                us["voice"] = plugin.config.default_voice or "mimo_default"
                us["tts_mode"] = "default"
                plugin._persist_current_state()
                yield MessageEventResult().message(
                    f"[✓] 已取消注册克隆音色: {vid}\n"
                    f"  当前音色已自动回退为: {us['voice']}，输出模式已切回「默认」"
                )
            else:
                yield MessageEventResult().message(f"[✓] 已取消注册克隆音色: {vid}")
            return

        vid = arg.strip()
        info = plugin._voice_manager.get_voice(vid)
        if not info or info.get("model") != "voiceclone":
            yield MessageEventResult().message(
                f"[X] 未找到已注册的克隆音色: {vid}\n"
                "创建克隆音色请到 WebUI 音色管理（风格档案 / 已配置音色卡片）"
            )
            return
        uid, _ = plugin._get_event_settings(event)
        uset = plugin._get_user_settings(uid)
        uset["voice"] = vid
        uset["tts_mode"] = "clone"
        plugin._persist_current_state()
        yield MessageEventResult().message(
            f"[✓] 已切换当前音色为: {vid}\n  输出模式已自动切换为「克隆」，可直接使用 TTS"
        )
    except Exception as e:
        yield MessageEventResult().message(f"! {e}")


async def handle_voicegen(plugin, event: AstrMessageEvent):
    """/voicegen [音色名|cancel <音色名>] — 设计音色切换/列表/取消注册（创建在 WebUI）"""
    arg = plugin._parse_cmd(event, "/voicegen")
    if not arg:
        voices = [
            v
            for v in plugin._voice_manager.list_voices()
            if v.get("model") == "voicedesign"
            and voice_mode_allowed(
                plugin.config.voice_profiles, v.get("voice_id"), "design"
            )
        ]
        lines = [
            "用法:",
            "  /voicegen <音色名>        — 切换到已注册的设计音色",
            "  /voicegen cancel <音色名> — 取消注册某个设计音色",
            "",
            "创建/修改设计音色：WebUI 插件页 → 音色管理（风格档案 / 已配置音色卡片）",
        ]
        if voices:
            lines.append("\n已注册的设计音色:")
            for v in voices:
                lines.append(f"  {v['voice_id']}")
        yield MessageEventResult().message("\n".join(lines))
        return

    # /voicegen cancel <音色名> — 取消注册设计音色（当前音色自动回退）
    if arg.lower().startswith("cancel "):
        vid = arg[7:].strip()
        if not vid:
            yield MessageEventResult().message("用法: /voicegen cancel <音色名>")
            return
        info = plugin._voice_manager.get_voice(vid)
        if not info or info.get("model") != "voicedesign":
            yield MessageEventResult().message(f"[X] 未找到已注册的设计音色: {vid}")
            return
        plugin._voice_manager.remove_voice(vid)
        if str(plugin.config.design_voice_id or "").strip() == vid:
            plugin.config.design_voice_id = ""
        uid, _ = plugin._get_event_settings(event)
        us = plugin._get_user_settings(uid)
        if us.get("voice") == vid:
            us["voice"] = plugin.config.default_voice or "mimo_default"
            us["tts_mode"] = "default"
            plugin._persist_current_state()
            yield MessageEventResult().message(
                f"[✓] 已取消注册设计音色: {vid}\n"
                f"  当前音色已自动回退为: {us['voice']}，输出模式已切回「默认」"
            )
        else:
            yield MessageEventResult().message(f"[✓] 已取消注册设计音色: {vid}")
        return

    # /voicegen <音色名> — 切换到已注册的设计音色
    vid = arg.strip()
    info = plugin._voice_manager.get_voice(vid)
    if not info or info.get("model") != "voicedesign":
        yield MessageEventResult().message(
            f"[X] 未找到已注册的设计音色: {vid}\n"
            "创建设计音色请到 WebUI 音色管理（风格档案 / 已配置音色卡片）"
        )
        return
    uid, _ = plugin._get_event_settings(event)
    uset = plugin._get_user_settings(uid)
    uset["voice"] = vid
    uset["tts_mode"] = "design"
    plugin._persist_current_state()
    yield MessageEventResult().message(
        f"[✓] 已切换当前音色为: {vid}\n  输出模式已自动切换为「设计」，可直接使用 TTS"
    )
