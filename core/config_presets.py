# -*- coding: utf-8 -*-
"""纯数据预设与配置值归一化工具（从 core/config.py 拆出）。

集中维护唱歌风格库、风格示例池、克隆/设计控制池、内置导演角色示例
及对应的清洗/合并函数；不依赖 ConfigManager 实例。
"""

from __future__ import annotations

import json
import re
from typing import Any, Optional

from astrbot.api import logger


# ── 唱歌风格库约束（sing-mode-feature.md §8.2 输入卫生） ──
SING_STYLES_MAX = 20
_SING_NAME_MAX = 20
_SING_STYLE_TEXT_MAX = 200
_SING_TAGS_MAX = 5

# ── 风格示例池约束（§14 导演模式先导，v2.2.0） ──
STYLE_EXAMPLES_MAX = 50
_EXAMPLE_WORDS_MAX = 8
_EXAMPLE_TEXT_MAX = 80


def normalize_sing_style_tags(raw: Any) -> list[str]:
    """演绎词（纯文本，多个用顿号/逗号/空格分隔，如 "轻笑、气声"）。

    v2.2.4 起仅支持字符串写法（摒弃 ["[轻笑]"] 旧数组写法）。
    """
    if not isinstance(raw, str):
        return []
    parts = [p.strip() for p in re.split(r"[\s,，、]+", raw) if p.strip()]
    return parts[:_SING_TAGS_MAX]


# 内置风格示例池（§14 导演模式先导，v2.2.0）：官方风格词 → 画面感中文例句。
# words 须为官方风格词（match 时只认词表）；例句禁用收窄词、每条 ≤40 字。
STYLE_EXAMPLES_PRESET = (
    "[\n"
    '  {\n    "name": "温柔甜美",\n    "words": "温柔 甜美",\n    "examples": ['
    '"像融化的棉花糖一样温柔，声音软糯清甜，尾音轻轻上扬，语速放缓",'
    '"像午后阳光里的一杯热牛奶，温柔绵密，每一句都带着甜甜的笑意"\n    ]\n  },\n'
    '  {\n    "name": "磁性低沉",\n    "words": "磁性 深沉",\n    "examples": ['
    '"像午夜电台的主播，磁性沙哑，句句都带停顿与余韵，语速沉缓"\n    ]\n  },\n'
    '  {\n    "name": "活泼俏皮",\n    "words": "活泼 俏皮",\n    "examples": ['
    '"像清晨的第一声鸟鸣，轻快雀跃，尾音总爱往上跳一跳，气息明快"\n    ]\n  },\n'
    '  {\n    "name": "清亮空灵",\n    "words": "清亮 空灵",\n    "examples": ['
    '"像山涧泉水一样清亮通透，尾音带一丝空灵的余韵，气声自然"\n    ]\n  },\n'
    '  {\n    "name": "御姐高冷",\n    "words": "御姐音 高冷",\n    "examples": ['
    '"像职场精英的从容开场，御姐音高冷利落，语气笃定，句尾干脆"\n    ]\n  },\n'
    '  {\n    "name": "慵懒安逸",\n    "words": "慵懒",\n    "examples": ['
    '"像午后窝在沙发里的惬意，慵懒随性，语速不紧不慢，尾音拖得舒展"\n    ]\n  }\n]'
)


def normalize_style_examples(raw: Any) -> list[dict]:
    """归一化风格示例池 → list[{name, words, examples}]。

    §14.3：words/examples 支持空格/顿号分隔字符串或数组；结构归一、
    长度截断；words 的官方词校验在 match_style_examples 时进行（单一来源）。
    容错：JSON 解析失败/非法项跳过；条目数上限 STYLE_EXAMPLES_MAX。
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
        if parsed is None:
            return []
        if isinstance(parsed, dict):
            parsed = [parsed]
        if not isinstance(parsed, list):
            return []
        entries = parsed
    else:
        return []
    items: list[dict] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name", "") or "").strip()
        if not name:
            continue

        def _words(value: Any) -> list[str]:
            if isinstance(value, list):
                return [str(w).strip() for w in value if str(w or "").strip()]
            if isinstance(value, str):
                return [w.strip() for w in re.split(r"[\s,，、]+", value) if w.strip()]
            return []

        def _examples(value: Any) -> list[str]:
            if isinstance(value, list):
                return [str(e).strip() for e in value if str(e or "").strip()]
            if isinstance(value, str):
                return [e.strip() for e in re.split(r"[\n;；]+", value) if e.strip()]
            return []

        items.append(
            {
                "name": name[:_SING_NAME_MAX],
                "words": _words(entry.get("words"))[:_EXAMPLE_WORDS_MAX],
                "examples": _examples(entry.get("examples"))[:_EXAMPLE_TEXT_MAX],
            }
        )
    return items[:STYLE_EXAMPLES_MAX]


def migrate_sing_styles(cfg, astrbot_config=None) -> None:
    """sing_styles 预设迁移：空值/旧版预设升级为当前预设。

    AstrBot 只对缺失键填默认值，已保存值需自行迁移；写入后尝试持久化。
    """
    raw = str(cfg.get("sing_styles") or "").strip()
    if raw in ("", "[]") or raw in (
        _SING_STYLES_PRESET_V1.strip(),
        _SING_STYLES_PRESET_V2.strip(),
    ):
        cfg.set("sing_styles", SING_STYLES_PRESET)
        save = getattr(astrbot_config, "save_config", None)
        if callable(save):
            try:
                save()
                logger.info("MiMO TTS: sing_styles preset migrated/upgraded")
            except Exception:
                logger.warning("MiMO TTS: sing_styles preset migration not persisted")


# 内置风格库预设（换行格式化；v2.2.14 起双组 + style_tags 显式标签字段：
# 小雪演示本地词表提取路径；小花演示 style_tags 自定义词"可爱"放行路径）
SING_STYLES_PRESET = (
    '[\n  {\n    "name": "小雪",\n    "style": "声音清澈，温柔甜美",'
    '\n    "tags": "轻笑",\n    "voice": "茉莉",\n    "speed": 1.5,\n    "pitch": 1\n  },'
    '\n  {\n    "name": "小花",\n    "style": "温柔甜美的可爱风格",'
    '\n    "tags": "可爱",\n    "style_tags": "可爱",'
    '\n    "voice": "冰糖",\n    "speed": 1.1,\n    "pitch": 1\n  }\n]'
)
# v2.2.5 的预设（无 speed/pitch），用于一次性升级迁移识别
_SING_STYLES_PRESET_V1 = (
    '[\n  {\n    "name": "小雪",\n    "style": "声音清澈，温柔甜美",'
    '\n    "tags": "轻笑",\n    "voice": "茉莉"\n  }\n]'
)
# v2.2.6~v2.2.11 的预设（仅小雪，speed 1.1 / pitch 2），升级迁移识别
_SING_STYLES_PRESET_V2 = (
    '[\n  {\n    "name": "小雪",\n    "style": "声音清澈，温柔甜美",'
    '\n    "tags": "轻笑",\n    "voice": "茉莉",\n    "speed": 1.1,\n    "pitch": 2\n  }\n]'
)


def _normalize_style_entry(
    name: str,
    style: Any,
    tags: Any,
    voice: Any,
    speed: Any = None,
    pitch: Any = None,
    style_tags: Any = None,
) -> dict:
    try:
        speed_val = (
            max(0.5, min(2.0, float(speed))) if speed not in (None, "") else None
        )
    except (TypeError, ValueError):
        speed_val = None
    try:
        pitch_val = max(-12, min(12, int(pitch))) if pitch not in (None, "") else None
    except (TypeError, ValueError):
        pitch_val = None
    return {
        "name": str(name).strip()[:_SING_NAME_MAX],
        "style": str(style or "").strip()[:_SING_STYLE_TEXT_MAX],
        "tags": normalize_sing_style_tags(tags),
        # 显式风格标签词（v2.2.14）：注入 assistant 开头 (唱歌 词…) 括号，
        # 支持自定义词；与 tags（演绎词，走 user 通道）职责分离
        "style_tags": normalize_sing_style_tags(style_tags),
        "voice": str(voice or "").strip()[:_SING_NAME_MAX],
        "speed": speed_val,
        "pitch": pitch_val,
    }


def _loads_lenient(text: str):
    """容错 JSON 解析：直接解析 → 全角引号转换重试 → 裸对象序列自动补数组括号。

    覆盖两类高频手误：多个对象逗号并列但缺数组括号；粘贴带入全角引号。
    仍失败返回 None（调用方回退空库）。
    """
    try:
        return json.loads(text)
    except ValueError:
        pass
    repaired = (
        text.replace(chr(8220), chr(34))
        .replace(chr(8221), chr(34))
        .replace(chr(8216), chr(39))
        .replace(chr(8217), chr(39))
    )
    for candidate in (repaired, "[" + repaired + "]", "[" + text + "]"):
        try:
            return json.loads(candidate)
        except ValueError:
            continue
    return None


def normalize_sing_styles(raw: Any) -> list[dict]:
    """归一化唱歌风格库 → list[{name,style,tags,voice}]。

    输入为 JSON 字符串（text+editor_mode 配置，配置面板已内置换行预设示例）；
    v2.2.4 起仅支持 JSON 格式（摒弃行式与旧 tags 数组写法）。
    容错：JSON 解析失败/非法项跳过不整体报错；组数上限 SING_STYLES_MAX。
    """
    if isinstance(raw, list):
        entries = raw
    elif isinstance(raw, dict):
        # 单个裸对象（已解析）也视作单组库
        entries = [raw]
    elif isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        parsed = _loads_lenient(text)
        if parsed is None:
            return []
        if isinstance(parsed, dict):
            parsed = [parsed]
        if not isinstance(parsed, list):
            return []
        entries = parsed
    else:
        return []
    items: list[dict] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        if not str(entry.get("name", "")).strip():
            continue
        items.append(
            _normalize_style_entry(
                entry.get("name", ""),
                entry.get("style", ""),
                entry.get("tags", ""),
                entry.get("voice", ""),
                entry.get("speed"),
                entry.get("pitch"),
                entry.get("style_tags"),
            )
        )
    return items[:SING_STYLES_MAX]


def find_sing_style(styles: list[dict], name: str) -> Optional[dict]:
    """在风格库中查找：精确匹配 → 包含匹配。未命中返回 None。"""
    name = str(name or "").strip()
    if not name:
        return None
    for s in styles:
        if s["name"] == name:
            return s
    for s in styles:
        if name in s["name"] or s["name"] in name:
            return s
    return None


def _coerce_pool_entries(raw: Any) -> list:
    """池配置 → 原始条目列表（list / 单 dict / JSON 文本三种输入）。"""
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        return [raw]
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        parsed = _loads_lenient(text)
        if parsed is None:
            return []
        if isinstance(parsed, dict):
            return [parsed]
        if isinstance(parsed, list):
            return parsed
    return []


def _pool_field(entry: dict, keys: tuple[str, ...], limit: int = 500) -> str:
    """按别名顺序取首个非空字段值（导入旧格式时键名不统一）。"""
    for key in keys:
        value = entry.get(key)
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text[:limit]
    return ""


CLONE_POOL_FIELDS: dict[str, tuple[str, ...]] = {
    "name": ("name", "voice_id", "id"),
    "style": ("style", "style_prompt", "prompt"),
    "audio_tags": ("audio_tags", "audio_tag", "tags"),
}

DESIGN_POOL_FIELDS: dict[str, tuple[str, ...]] = {
    "name": ("name", "voice_id", "id"),
    "description": ("description", "desc", "design_description"),
}


def parse_clone_pool_payload(raw: Any) -> tuple[list[dict], int]:
    """导入解析：别名归一 + 跳过空 name / 重复项 → (条目, 跳过数)。

    与 normalize_clone_style_pool 的区别是接受 voice_id / style_prompt /
    tags 等旧插件常用键名，供 WebUI 批量导入与迁移使用。
    """
    items: list[dict] = []
    seen: set[str] = set()
    skipped = 0
    for entry in _coerce_pool_entries(raw):
        if not isinstance(entry, dict):
            skipped += 1
            continue
        name = _pool_field(entry, CLONE_POOL_FIELDS["name"])
        if not name or name in seen:
            skipped += 1
            continue
        seen.add(name)
        items.append(
            {
                "name": name,
                "style": _pool_field(entry, CLONE_POOL_FIELDS["style"]),
                "audio_tags": _pool_field(entry, CLONE_POOL_FIELDS["audio_tags"]),
            }
        )
    return items, skipped


def parse_design_pool_payload(raw: Any) -> tuple[list[dict], int]:
    """导入解析：别名归一 + 跳过空 name / 重复项 → (条目, 跳过数)。"""
    items: list[dict] = []
    seen: set[str] = set()
    skipped = 0
    for entry in _coerce_pool_entries(raw):
        if not isinstance(entry, dict):
            skipped += 1
            continue
        name = _pool_field(entry, DESIGN_POOL_FIELDS["name"])
        if not name or name in seen:
            skipped += 1
            continue
        seen.add(name)
        items.append(
            {
                "name": name,
                "description": _pool_field(entry, DESIGN_POOL_FIELDS["description"]),
            }
        )
    return items, skipped


def merge_pool_entries(current: list[dict], incoming: list[dict]) -> list[dict]:
    """按 name 合并：命中整条替换，未命中保留原条目，新条目追加到末尾。"""
    incoming_by_name = {
        str(e.get("name", "")).strip(): dict(e)
        for e in incoming
        if str(e.get("name", "")).strip()
    }
    merged: list[dict] = []
    used: set[str] = set()
    for entry in current:
        name = str(entry.get("name", "")).strip()
        if name in incoming_by_name:
            merged.append(dict(incoming_by_name[name]))
            used.add(name)
        else:
            merged.append(dict(entry))
    for entry in incoming:
        name = str(entry.get("name", "")).strip()
        if name and name not in used:
            merged.append(dict(entry))
            used.add(name)
    return merged


def normalize_clone_style_pool(raw: Any) -> list[dict]:
    """归一化克隆音色风格控制池 → list[{name, style, audio_tags}]。

    输入为 JSON 字符串（text+editor_mode 配置，与 sing_styles 同格式）；
    v2.2.8 起作为 per-voice 风格/标签的**配置权威数据源**（配置面板联动）。
    name = 克隆音色 voice_id；style / audio_tags 留空 = 用全局。
    容错：JSON 解析失败/非法项跳过不整体报错。
    """
    entries = _coerce_pool_entries(raw)
    items: list[dict] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name", "")).strip()
        if not name:
            continue
        items.append(
            {
                "name": name,
                "style": str(entry.get("style", "") or "").strip(),
                "audio_tags": str(entry.get("audio_tags", "") or "").strip(),
            }
        )
    return items


def find_clone_pool_entry(pool: list[dict], voice_id: str) -> Optional[dict]:
    """在克隆音色风格控制池中按 voice_id（name 字段）精确查找。"""
    voice_id = str(voice_id or "").strip()
    if not voice_id:
        return None
    for e in pool:
        if e.get("name") == voice_id:
            return e
    return None


def normalize_design_style_pool(raw: Any) -> list[dict]:
    """归一化设计音色风格控制池 → list[{name, description}]。

    输入为 JSON 字符串（text+editor_mode 配置，与 sing_styles 同格式）；
    v2.2.9 起作为 design 音色描述的**配置权威数据源**（配置面板联动，
    与「风格示例池」同组，描述可填分类名触发方案 A，供导演模式素材复用）。
    name = 设计音色 voice_id；description 留空 = 用全局 design_voice_description。
    容错：JSON 解析失败/非法项跳过不整体报错。
    """
    entries = _coerce_pool_entries(raw)
    items: list[dict] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name", "")).strip()
        if not name:
            continue
        items.append(
            {
                "name": name,
                "description": str(entry.get("description", "") or "").strip(),
            }
        )
    return items


def find_design_pool_entry(pool: list[dict], voice_id: str) -> Optional[dict]:
    """在设计音色风格控制池中按 voice_id（name 字段）精确查找。"""
    voice_id = str(voice_id or "").strip()
    if not voice_id:
        return None
    for e in pool:
        if e.get("name") == voice_id:
            return e
    return None


def resolve_sing_style(
    styles: list[dict],
    named: str,
    prompt_override: str,
    bracket_styles: list[str],
) -> tuple[str, list[str], str, Optional[dict]]:
    """解析唱歌风格优先级链，返回 (风格文本, 静态标签, 来源, 命中的组或 None)。

    优先级（v2.2.1 起，无全局兜底——(唱歌) 标签由 /sing 自动注入）：
      1. -p 一次性提示词 / 括号风格词（同级叠加，覆盖组内 style 文本）
      2. -s 一次性组名 / 会话 sing_style（命名组）
      3. 都无 → 仅 (唱歌) 标签
    组的静态 tags 与 voice 和 style 文本正交：style 被 -p 覆盖时 tags/voice 仍生效。
    """
    named = str(named or "").strip()
    group = find_sing_style(styles, named) if named else None
    group_tags = list(group["tags"]) if group else []
    group_style = str(group["style"]).strip() if group else ""

    free_parts: list[str] = []
    po = str(prompt_override or "").strip()
    if po:
        free_parts.append(po[:_SING_STYLE_TEXT_MAX])
    free_parts.extend(w for w in bracket_styles if w)

    if free_parts:
        return "，".join(free_parts), group_tags, "free", group
    if group_style:
        return group_style, group_tags, f"group:{group['name']}", group
    if named and not group:
        # 未命中风格库组名 → 风格档案/会话写入的内联演绎描述，
        # 按自由文本走 user 通道（与 -p 同通道，仅优先级更低）
        return named[:_SING_STYLE_TEXT_MAX], [], "inline", None
    return "", [], "none", group


# 内置导演角色示例（首装即写入配置；新用户可直接 /direct 应用）
DIRECTOR_CHARACTERS_PRESET = (
    '[\n  {\n    "id": "xiaoyin",\n    "name": "小茵",\n'
    '    "character": "二十岁出头的邻家学姐，说话轻、尾音软，偶尔带一点鼻音。",\n'
    '    "baseline_guidance": "整体偏温柔、语速稍慢；句尾自然收，不夸张。",\n'
    '    "scene": "",\n    "voice": "茉莉",\n'
    '    "style_words": ["温柔"],\n    "enabled": true,\n'
    '    "note": "示例角色，可删"\n  },\n  {\n'
    '    "id": "editor",\n    "name": "电台主播",\n'
    '    "character": "深夜电台男主播，声线偏低沉，咬字清楚，略带一点气声。",\n'
    '    "baseline_guidance": "语速偏慢，句间留白；音色偏低沉磁性，气声略多但不夸张。",\n'
    '    "scene": "深夜卧室，只开一盏小夜灯。",\n    "voice": "白桦",\n'
    '    "style_words": ["磁性"],\n    "enabled": true,\n'
    '    "note": "示例角色，可删"\n  }\n]'
)
