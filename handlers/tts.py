# -*- coding: utf-8 -*-
"""TTS synthesis handlers: /mimo_say, /sing, /ttsraw."""

from __future__ import annotations

from astrbot.api.event import AstrMessageEvent, MessageEventResult
from astrbot.api.message_components import Record

from ..core.adaptive_tts import CONTENT_EXPLICIT_READ, CONTENT_EXPLICIT_SING
from ..core.synthesis_request import TTSRequest
from ._helpers import parse_mimo_say_options, parse_value_flags

SING_USAGE = (
    "用法: /sing <歌词>\n"
    "     /sing -s 档案名|风格组 <歌词> — 用风格档案或风格组唱，如 /sing -s 小雪 晚风轻拂\n"
    '     /sing -p "提示词" <歌词> — 本次按提示词唱（含空格请加引号）\n'
    "     /sing (风格) <歌词> — 括号风格简写，如 /sing (温柔) 晚风轻拂\n"
    "参数可组合: /sing -s 小雪 -p 欢快地 <歌词>（提示词覆盖组内风格描述）"
)


async def handle_mimo_say(plugin, event: AstrMessageEvent):
    """/mimo_say <文本> [-emotion 情感] [-speed 速度] [-pitch 音高] [-voice 音色]
    [-breath on/off] [-stress on/off] [-dialect 方言] [-volume 音量]
    """
    import re

    raw = str(event.message_str or "").strip()
    first, _sep, remainder = raw.partition(" ")
    normalized_first = first.lstrip("/").split("@", 1)[0].strip().lower()
    if normalized_first == "mimo_say":
        text = remainder.strip()
    else:
        text = re.sub(
            r"^/?mimo_say(?:@[^\s]+)?\s*",
            "",
            raw,
            count=1,
            flags=re.IGNORECASE,
        ).strip()
    if not text:
        yield MessageEventResult().message(
            "用法: /mimo_say <文本> [-emotion 情感] [-speed 速度] [-pitch 音高] [-voice 音色] "
            "[-breath on/off] [-stress on/off] [-dialect 方言] [-volume 音量]"
        )
        return

    uid, uset = plugin._get_event_settings(event)
    text, overrides, emo_override = parse_mimo_say_options(plugin, text, uid, uset)

    if not text:
        yield MessageEventResult().message("文本内容不能为空。")
        return

    try:
        audio_path = await plugin._synthesize(
            TTSRequest(
                text=text,
                uid=uid,
                content_type=CONTENT_EXPLICIT_READ,
                emotion_override=emo_override,
                settings_override=overrides or None,
                source="tts_cmd",
            )
        )
        if audio_path:
            r = MessageEventResult()
            r.chain.append(Record.fromFileSystem(str(audio_path)))
            yield r
        else:
            yield MessageEventResult().message("TTS 合成失败。")
    except Exception as e:
        yield MessageEventResult().message(f"! {e}")


async def handle_sing(plugin, event: AstrMessageEvent):
    """/sing [-s 档案名|风格组] [-p 提示词] <歌词>，也支持 (风格) 括号简写"""
    text = plugin._parse_cmd(event, "/sing")
    if not text:
        yield MessageEventResult().message(SING_USAGE)
        return

    uid, _ = plugin._get_event_settings(event)

    # 统一解析：-p/-s 取值 flag（顺序无关、引号跨空格）
    lyrics, opts, _bare = parse_value_flags(text, {"p", "s"}, bare_until_content=True)

    overrides: dict = {"sing": True}
    if opts.get("s"):
        raw_s = opts["s"].strip()[:800]
        from ..core.voice_profile import (
            find_profile_by_name_or_id,
            sing_overrides_from_profile,
        )

        prof = find_profile_by_name_or_id(plugin.config.voice_profiles, raw_s)
        if prof:
            # 档案名优先于风格库组名：一次性套用本档案的唱歌演绎与参数
            overrides.update(sing_overrides_from_profile(prof))
        else:
            overrides["sing_style_override"] = raw_s
    if opts.get("p"):
        overrides["sing_prompt_override"] = opts["p"].strip()[:200]

    if not lyrics:
        yield MessageEventResult().message(SING_USAGE)
        return

    try:
        audio_path = await plugin._synthesize(
            TTSRequest(
                text=lyrics,
                uid=uid,
                content_type=CONTENT_EXPLICIT_SING,
                settings_override=overrides,
                source="sing_cmd",
            )
        )
        if audio_path:
            r = MessageEventResult()
            r.chain.append(Record.fromFileSystem(str(audio_path)))
            yield r
        else:
            yield MessageEventResult().message("唱歌合成失败。")
    except Exception as e:
        yield MessageEventResult().message(f"! {e}")


async def handle_ttsraw(plugin, event: AstrMessageEvent):
    """/ttsraw <文本> — 不带情感的纯文本合成"""
    text = plugin._parse_cmd(event, "/ttsraw")
    if not text:
        yield MessageEventResult().message("用法: /ttsraw <文本>")
        return
    uid, _ = plugin._get_event_settings(event)
    try:
        audio_path = await plugin._synthesize(
            TTSRequest(
                text=text,
                uid=uid,
                content_type=CONTENT_EXPLICIT_READ,
                source="tts_cmd",
            )
        )
        if audio_path:
            r = MessageEventResult()
            r.chain.append(Record.fromFileSystem(str(audio_path)))
            yield r
        else:
            yield MessageEventResult().message("TTS 合成失败。")
    except Exception as e:
        yield MessageEventResult().message(f"! {e}")
