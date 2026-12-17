# -*- coding: utf-8 -*-
"""AstrBot 4.30+ 原生插件日志读取与结构化解析器。

采用两级只读策略，零自建落盘文件：
1. 内存 LogBroker（LogManager._log_broker.log_cache），按 plugin_name 精确过滤；
2. AstrBot 原生落盘日志文件（<data>/logs/astrbot.log 及轮转归档），按
   [astrbot_plugin_mimo_tts] 精确过滤，弥补全局 500 条内存缓存被高频插件挤出的窗口。
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

PLUGIN_NAME = "astrbot_plugin_mimo_tts"
SYNTH_TEXT_MAX_CHARS = 400
ERROR_TEXT_MAX_CHARS = 240

SYNTH_PREFIX = "MiMO TTS [SYNTH]"
POLISH_PREFIX = "MiMO TTS [POLISH]"
PERSONA_PREFIX = "MiMO TTS [PERSONA]"
DIRECTOR_PREFIX = "MiMO TTS [DIRECTOR]"
SYSTEM_PREFIX = "MiMO TTS [SYSTEM]"

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
_LEVEL_MAP = {
    "DBUG": "DEBUG",
    "DEBUG": "DEBUG",
    "INFO": "INFO",
    "WARN": "WARNING",
    "WARNING": "WARNING",
    "ERRO": "ERROR",
    "ERROR": "ERROR",
    "CRIT": "CRITICAL",
    "CRITICAL": "CRITICAL",
}

_FILE_LINE_RE = re.compile(
    r"^\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})(?:\.(\d+))?\]\s+"
    r"\[astrbot_plugin_mimo_tts\]\s+"
    r"\[([A-Z]+)\]\s+"
    r"\[([^\]]+)\](?:\s+\[[^\]]+\])?:\s*(.*)$"
)

_BROKER_FALLBACK_RE = re.compile(
    r"^\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})(?:\.(\d+))?\]\s+"
    r"\[[^\]]+\]\s+"
    r"\[([A-Z]+)\]\s+"
    r"\[([^\]]+)\](?:\s+\[[^\]]+\])?:\s*(.*)$"
)


def _clean_field(value: Any, max_len: int = 80) -> str:
    s = re.sub(r"[\r\n|]+", " ", str(value or "")).strip()
    s = re.sub(r"\s{2,}", " ", s)
    if not s:
        return "-"
    return s[:max_len]


def truncate_log_text(text: str, max_chars: int = SYNTH_TEXT_MAX_CHARS) -> str:
    """压平换行并按长度上限截断，兼顾排障可读性与日志体量。"""
    s = re.sub(r"[\r\n]+", " ", str(text or ""))
    s = re.sub(r"\s{2,}", " ", s).strip()
    if len(s) <= max_chars:
        return s
    return s[: max_chars - 1].rstrip() + "…"


def format_synth_log(
    *,
    ok: bool,
    uid: str,
    source: str,
    mode: str,
    profile: str = "",
    voice: str = "",
    audio_format: str = "",
    duration_ms: int = 0,
    size_kb: float = 0.0,
    stream: bool = False,
    director: str = "",
    text: str = "",
    error: str = "",
) -> str:
    """将单次 TTS 合成汇总为 1 条人类可读且可无损解析的核心日志。"""
    parts = [
        f"{SYNTH_PREFIX} {'ok' if ok else 'err'}",
        f"uid={_clean_field(uid, 120)}",
        f"src={_clean_field(source or 'unknown', 32)}",
        f"mode={_clean_field(mode or 'default', 24)}",
        f"profile={_clean_field(profile, 64)}",
        f"voice={_clean_field(voice, 64)}",
        f"fmt={_clean_field(audio_format, 16)}",
        f"ms={max(0, int(duration_ms))}",
        f"kb={round(max(0.0, float(size_kb)), 1)}",
        f"stream={'on' if stream else 'off'}",
    ]
    if director:
        parts.append(f"director={_clean_field(director, 32)}")
    if error:
        err_clean = truncate_log_text(error, ERROR_TEXT_MAX_CHARS)
        parts.append(f"err={json.dumps(err_clean, ensure_ascii=False)}")
    text_clean = truncate_log_text(text, SYNTH_TEXT_MAX_CHARS)
    parts.append(f"text={json.dumps(text_clean, ensure_ascii=False)}")
    return " | ".join(parts)


def format_polish_warn(
    *,
    uid: str,
    reason: str,
    timeout_s: int = 0,
) -> str:
    """润色超时或异常时的独立告警日志。"""
    parts = [
        f"{POLISH_PREFIX} warn",
        f"uid={_clean_field(uid, 120)}",
    ]
    if timeout_s > 0:
        parts.append(f"timeout={int(timeout_s)}s")
    parts.append("fallback=original")
    err_clean = truncate_log_text(reason, ERROR_TEXT_MAX_CHARS)
    parts.append(f"err={json.dumps(err_clean, ensure_ascii=False)}")
    return " | ".join(parts)


def _normalize_level(raw: Any) -> str:
    key = str(raw or "INFO").strip().upper()
    return _LEVEL_MAP.get(key, key or "INFO")


def _parse_ts_epoch(ts_str: str, ms_str: Optional[str] = None) -> float:
    try:
        dt = datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S")
        base = dt.timestamp()
        if ms_str:
            frac = float(f"0.{ms_str[:6]}")
            return base + frac
        return base
    except Exception:
        return 0.0


def _decode_json_str(raw: str) -> str:
    s = raw.strip()
    if s.startswith('"') and s.endswith('"'):
        try:
            val = json.loads(s)
            if isinstance(val, str):
                return val
        except Exception:
            return s[1:-1]
    return s


def _split_kv_segments(tail: str) -> dict[str, str]:
    """解析 `k=v | k2="quoted | text"`，正确处理 JSON 引号内部的竖线与转义。"""
    fields: dict[str, str] = {}
    i = 0
    n = len(tail)
    while i < n:
        while i < n and tail[i] in " |":
            i += 1
        if i >= n:
            break
        eq = tail.find("=", i)
        if eq == -1:
            break
        key = tail[i:eq].strip()
        j = eq + 1
        while j < n and tail[j] == " ":
            j += 1
        if j < n and tail[j] == '"':
            k = j + 1
            escaped = False
            while k < n:
                ch = tail[k]
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == '"':
                    k += 1
                    break
                k += 1
            fields[key] = _decode_json_str(tail[j:k])
            i = k
        else:
            sep = tail.find(" | ", j)
            if sep == -1:
                fields[key] = tail[j:].strip()
                break
            fields[key] = tail[j:sep].strip()
            i = sep + 3
    return fields


def _dash_to_empty(val: str) -> str:
    return "" if val in ("", "-") else val


def parse_log_record(
    *,
    ts: str,
    epoch: float,
    level: str,
    body: str,
    module: str = "",
) -> dict[str, Any]:
    """把单条 AstrBot 原生日志解析为面向 WebUI 的结构化记录。"""
    lvl = _normalize_level(level)
    body_text = _ANSI_RE.sub("", str(body or "")).strip()
    rec_id = hashlib.md5(
        f"{int(epoch * 1000)}|{lvl}|{body_text[:180]}".encode("utf-8", errors="ignore")
    ).hexdigest()[:12]

    record: dict[str, Any] = {
        "id": rec_id,
        "ts": ts,
        "epoch": round(float(epoch), 3),
        "level": lvl,
        "kind": "system",
        "module": module,
        "msg": body_text,
        "ok": None,
        "uid": "",
        "source": "",
        "mode": "",
        "profile": "",
        "voice": "",
        "format": "",
        "duration_ms": 0,
        "size_kb": 0.0,
        "stream": False,
        "director": "",
        "text": "",
        "error": "",
    }

    if body_text.startswith(SYNTH_PREFIX):
        rest = body_text[len(SYNTH_PREFIX) :].strip()
        status_token, _, kv_tail = rest.partition("|")
        status_word = status_token.strip().lower()
        kv = _split_kv_segments(kv_tail)
        ok = status_word == "ok" and lvl not in ("ERROR", "CRITICAL")
        try:
            duration_ms = int(kv.get("ms", "0") or 0)
        except ValueError:
            duration_ms = 0
        try:
            size_kb = float(kv.get("kb", "0") or 0.0)
        except ValueError:
            size_kb = 0.0

        record.update(
            {
                "kind": "synth",
                "ok": ok,
                "uid": _dash_to_empty(kv.get("uid", "")),
                "source": _dash_to_empty(kv.get("src", "")),
                "mode": _dash_to_empty(kv.get("mode", "")) or "default",
                "profile": _dash_to_empty(kv.get("profile", "")),
                "voice": _dash_to_empty(kv.get("voice", "")),
                "format": _dash_to_empty(kv.get("fmt", "")),
                "duration_ms": duration_ms,
                "size_kb": round(size_kb, 1),
                "stream": kv.get("stream", "").lower() == "on",
                "director": _dash_to_empty(kv.get("director", "")),
                "text": kv.get("text", ""),
                "error": kv.get("err", ""),
            }
        )
        return record

    if body_text.startswith(POLISH_PREFIX):
        rest = body_text[len(POLISH_PREFIX) :].strip()
        _, _, kv_tail = rest.partition("|")
        kv = _split_kv_segments(kv_tail)
        timeout_tag = kv.get("timeout", "")
        err_msg = kv.get("err", "")
        summary = (
            f"润色超时 ({timeout_tag})，已回退原文"
            if timeout_tag
            else (f"润色异常，已回退原文：{err_msg}" if err_msg else body_text)
        )
        record.update(
            {
                "kind": "polish",
                "uid": _dash_to_empty(kv.get("uid", "")),
                "error": err_msg or (f"timeout {timeout_tag}" if timeout_tag else ""),
                "msg": summary,
            }
        )
        return record

    if body_text.startswith(PERSONA_PREFIX):
        record["kind"] = "persona"
        record["msg"] = body_text[len(PERSONA_PREFIX) :].strip(" |:")
        return record

    if body_text.startswith(DIRECTOR_PREFIX):
        record["kind"] = "director"
        record["msg"] = body_text[len(DIRECTOR_PREFIX) :].strip(" |:")
        return record

    if body_text.startswith(SYSTEM_PREFIX):
        record["kind"] = "system"
        record["msg"] = body_text[len(SYSTEM_PREFIX) :].strip(" |:")
        return record

    # 兼容历史原生日志中的润色/导演关键词归类
    lower = body_text.lower()
    if "voice polish" in lower and lvl in ("WARNING", "ERROR"):
        record["kind"] = "polish"
        record["error"] = body_text
    elif "director" in lower:
        record["kind"] = "director"
    elif "persona" in lower:
        record["kind"] = "persona"
    elif lvl in ("ERROR", "CRITICAL"):
        record["error"] = body_text
    return record


def _tail_read_matching_lines(
    path: Path,
    marker: str,
    *,
    max_lines: int = 800,
    max_scan_bytes: int = 6 * 1024 * 1024,
) -> list[str]:
    """从普通文本日志文件尾部按块倒序读取包含 marker 的行，返回新→旧顺序。"""
    matched: list[str] = []
    chunk_size = 65536
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            pos = f.tell()
            scanned = 0
            carry = b""
            while pos > 0 and scanned < max_scan_bytes and len(matched) < max_lines:
                read_size = min(chunk_size, pos)
                pos -= read_size
                f.seek(pos)
                data = f.read(read_size)
                scanned += read_size
                buf = data + carry
                lines = buf.splitlines()
                if pos > 0 and lines:
                    carry = lines[0]
                    lines = lines[1:]
                else:
                    carry = b""
                for raw_line in reversed(lines):
                    if marker.encode("utf-8") not in raw_line:
                        continue
                    text = raw_line.decode("utf-8", errors="ignore").strip()
                    if text:
                        matched.append(text)
                        if len(matched) >= max_lines:
                            break
            if carry and len(matched) < max_lines and marker.encode("utf-8") in carry:
                text = carry.decode("utf-8", errors="ignore").strip()
                if text:
                    matched.append(text)
    except OSError:
        return []
    return matched


def _read_gz_matching_lines(path: Path, marker: str, max_lines: int = 400) -> list[str]:
    matched: list[str] = []
    try:
        with gzip.open(path, "rt", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if marker in line:
                    matched.append(line.strip())
    except OSError:
        return []
    matched.reverse()
    return matched[:max_lines]
