# -*- coding: utf-8 -*-
"""AstrBot 4.30+ 原生插件日志读取器（LogBroker + 日志文件双源）。

日志格式化与结构化行解析在 core/log_format.py；本模块只负责数据源
定位、聚合、筛选查询与遥测统计。为保持既有调用兼容，继续导出
log_format 的公共符号。
"""

from __future__ import annotations

import glob
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Optional

from .log_format import *  # noqa: F403
from .log_format import (  # noqa: F401
    ERROR_TEXT_MAX_CHARS,
    PLUGIN_NAME,
    SYNTH_TEXT_MAX_CHARS,
    _ANSI_RE,
    _BROKER_FALLBACK_RE,
    _FILE_LINE_RE,
    _LEVEL_MAP,
    _clean_field,
    _dash_to_empty,
    _decode_json_str,
    _normalize_level,
    _parse_ts_epoch,
    _read_gz_matching_lines,
    _split_kv_segments,
    _tail_read_matching_lines,
    format_polish_warn,
    format_synth_log,
    parse_log_record,
    truncate_log_text,
)


class AstrBotLogReader:
    """只读封装：聚合 AstrBot 4.30 LogBroker 与原生 astrbot.log 中的本插件日志。"""

    def __init__(
        self,
        plugin_name: str = PLUGIN_NAME,
        *,
        broker_override: Any = None,
        log_path_override: Optional[Path] = None,
    ):
        self._plugin_name = plugin_name
        self._broker_override = broker_override
        self._log_path_override = log_path_override
        self._cached_broker: Any = None

    def _resolve_broker(self) -> Any:
        if self._broker_override is not None:
            return self._broker_override
        if self._cached_broker is not None:
            return self._cached_broker
        try:
            from astrbot.core import LogManager

            broker = getattr(LogManager, "_log_broker", None)
            if broker is not None:
                self._cached_broker = broker
                return broker
        except Exception:
            pass
        return None

    def _resolve_log_files(self) -> list[Path]:
        if self._log_path_override is not None:
            base = Path(self._log_path_override)
        else:
            try:
                from astrbot.api.util import get_astrbot_data_path

                base = Path(get_astrbot_data_path()) / "logs" / "astrbot.log"
            except Exception:
                return []

        seen: set[str] = set()
        candidates: list[Path] = []
        raw_paths = [str(base), *glob.glob(str(base) + "*")]
        for raw in raw_paths:
            rp = os.path.realpath(raw)
            if rp in seen or not os.path.isfile(rp):
                continue
            seen.add(rp)
            candidates.append(Path(rp))
        if len(candidates) > 1:
            candidates[1:] = sorted(
                candidates[1:], key=lambda p: p.stat().st_mtime, reverse=True
            )
        return candidates[:4]

    def _extract_broker_entries(self, broker: Any) -> list[dict[str, Any]]:
        if broker is None:
            return []
        try:
            raw_entries = list(getattr(broker, "log_cache", []) or [])
        except Exception:
            return []

        results: list[dict[str, Any]] = []
        for entry in reversed(raw_entries):
            if not isinstance(entry, dict):
                continue
            attrs = entry.get("attributes") or {}
            p_name = entry.get("plugin_name") or attrs.get("astrbot.plugin_name")
            if p_name != self._plugin_name:
                continue
            epoch = float(entry.get("time") or 0.0)
            ts = (
                datetime.fromtimestamp(epoch).strftime("%Y-%m-%d %H:%M:%S")
                if epoch > 0
                else ""
            )
            level = _normalize_level(entry.get("level") or entry.get("severity_text"))
            body = entry.get("body")
            module = ""
            file_path = str(attrs.get("code.file.path") or "")
            line_no = attrs.get("code.line.number")
            if file_path:
                stem = Path(file_path).stem
                module = f"{stem}:{line_no}" if line_no else stem

            if not body:
                raw_data = _ANSI_RE.sub("", str(entry.get("data") or "")).strip()
                m = _BROKER_FALLBACK_RE.match(raw_data)
                if m:
                    if not ts:
                        ts = m.group(1)
                    if epoch <= 0:
                        epoch = _parse_ts_epoch(m.group(1), m.group(2))
                    if not module:
                        module = m.group(4)
                    body = m.group(5)
                else:
                    body = raw_data

            results.append(
                parse_log_record(
                    ts=ts,
                    epoch=epoch,
                    level=level,
                    body=str(body or ""),
                    module=module,
                )
            )
        return results

    def _extract_file_entries(
        self,
        log_files: Iterable[Path],
        *,
        since_epoch: float,
        max_entries: int = 600,
    ) -> list[dict[str, Any]]:
        marker = f"[{self._plugin_name}]"
        results: list[dict[str, Any]] = []
        for path in log_files:
            if len(results) >= max_entries:
                break
            remaining = max_entries - len(results)
            if path.suffix == ".gz":
                lines = _read_gz_matching_lines(path, marker, max_lines=remaining)
            else:
                lines = _tail_read_matching_lines(path, marker, max_lines=remaining)
            oldest_seen = None
            for line in lines:
                m = _FILE_LINE_RE.match(line)
                if not m:
                    continue
                ts_str, ms_str, lvl, mod, body = m.groups()
                epoch = _parse_ts_epoch(ts_str, ms_str)
                oldest_seen = epoch
                if since_epoch > 0 and epoch > 0 and epoch < since_epoch:
                    break
                results.append(
                    parse_log_record(
                        ts=ts_str,
                        epoch=epoch,
                        level=lvl,
                        body=body,
                        module=mod,
                    )
                )
                if len(results) >= max_entries:
                    break
            if oldest_seen is not None and since_epoch > 0 and oldest_seen < since_epoch:
                break
        return results

    def collect_entries(
        self,
        *,
        window_hours: float = 24.0,
        max_entries: int = 600,
    ) -> tuple[list[dict[str, Any]], dict[str, bool]]:
        """合并 LogBroker 实时条目与原生日志文件条目，按时间倒序去重返回。"""
        now = time.time()
        since_epoch = now - window_hours * 3600 if window_hours > 0 else 0.0

        broker = self._resolve_broker()
        broker_ok = broker is not None
        broker_entries = self._extract_broker_entries(broker) if broker_ok else []

        log_files = self._resolve_log_files()
        file_ok = len(log_files) > 0
        file_entries = (
            self._extract_file_entries(
                log_files, since_epoch=since_epoch, max_entries=max_entries
            )
            if file_ok
            else []
        )

        merged: list[dict[str, Any]] = []
        seen: set[tuple[str, str, str]] = set()
        for item in (*broker_entries, *file_entries):
            if since_epoch > 0 and item["epoch"] > 0 and item["epoch"] < since_epoch:
                continue
            dedup_key = (item["ts"], item["level"], item["msg"][:160])
            if dedup_key in seen:
                continue
            seen.add(dedup_key)
            merged.append(item)

        merged.sort(key=lambda r: r["epoch"], reverse=True)
        return merged[:max_entries], {"broker_ok": broker_ok, "file_ok": file_ok}

    @staticmethod
    def _is_issue(rec: dict[str, Any]) -> bool:
        return rec["level"] in ("WARNING", "ERROR", "CRITICAL") or (
            rec["kind"] == "synth" and rec["ok"] is False
        )

    @staticmethod
    def _matches_tab(rec: dict[str, Any], tab: str, include_debug: bool) -> bool:
        if tab == "synth":
            return rec["kind"] == "synth"
        if tab == "issues":
            return AstrBotLogReader._is_issue(rec)
        if tab == "system":
            if rec["kind"] == "synth":
                return False
            return include_debug or rec["level"] != "DEBUG"
        return include_debug or rec["level"] != "DEBUG"

    def query(
        self,
        *,
        tab: str = "synth",
        mode: str = "",
        source: str = "",
        uid: str = "",
        q: str = "",
        level: str = "",
        include_debug: bool = False,
        limit: int = 100,
        window_hours: float = 24.0,
    ) -> dict[str, Any]:
        entries, sources = self.collect_entries(window_hours=window_hours)

        counts = {
            "synth": 0,
            "issues": 0,
            "all": 0,
            "system": 0,
        }
        session_order: list[str] = []
        session_seen: set[str] = set()

        for rec in entries:
            if rec["kind"] == "synth":
                counts["synth"] += 1
            if self._is_issue(rec):
                counts["issues"] += 1
            if include_debug or rec["level"] != "DEBUG":
                counts["all"] += 1
                if rec["kind"] != "synth":
                    counts["system"] += 1
            rec_uid = rec.get("uid") or ""
            if rec_uid and rec_uid not in session_seen:
                session_seen.add(rec_uid)
                session_order.append(rec_uid)

        tab_norm = tab if tab in counts else "synth"
        mode_norm = (mode or "").strip().lower()
        source_norm = (source or "").strip().lower()
        uid_norm = (uid or "").strip()
        level_norm = _normalize_level(level) if (level or "").strip() else ""
        q_norm = (q or "").strip().lower()

        filtered: list[dict[str, Any]] = []
        for rec in entries:
            if not self._matches_tab(rec, tab_norm, include_debug):
                continue
            if level_norm and rec["level"] != level_norm:
                continue
            if mode_norm and (rec.get("mode") or "").lower() != mode_norm:
                continue
            if source_norm and (rec.get("source") or "").lower() != source_norm:
                continue
            if uid_norm and rec.get("uid") != uid_norm:
                continue
            if q_norm:
                haystack = " ".join(
                    (
                        rec.get("msg") or "",
                        rec.get("text") or "",
                        rec.get("error") or "",
                        rec.get("profile") or "",
                        rec.get("voice") or "",
                        rec.get("uid") or "",
                        rec.get("source") or "",
                    )
                ).lower()
                if q_norm not in haystack:
                    continue
            filtered.append(rec)

        clamped_limit = max(1, min(int(limit or 100), 300))
        return {
            "logs": filtered[:clamped_limit],
            "total_matched": len(filtered),
            "counts": counts,
            "sessions": session_order[:40],
            "sources": sources,
            "window_hours": window_hours,
        }

    def get_stats(self, *, window_hours: float = 24.0) -> dict[str, Any]:
        entries, sources = self.collect_entries(window_hours=window_hours)

        synths = [r for r in entries if r["kind"] == "synth"]
        ok_synths = [r for r in synths if r["ok"] is True]
        err_synths = [r for r in synths if r["ok"] is False]
        durations = [r["duration_ms"] for r in ok_synths if r["duration_ms"] > 0]
        avg_ms = round(sum(durations) / len(durations)) if durations else 0
        success_rate = (
            round(len(ok_synths) / len(synths) * 100) if synths else None
        )

        warn_count = sum(1 for r in entries if r["level"] == "WARNING")
        error_count = sum(
            1
            for r in entries
            if r["level"] in ("ERROR", "CRITICAL")
            or (r["kind"] == "synth" and r["ok"] is False)
        )
        polish_warn_count = sum(
            1 for r in entries if r["kind"] == "polish" and self._is_issue(r)
        )

        recent_synths = synths[:5]
        recent_synth_errs = sum(1 for r in recent_synths if r["ok"] is False)
        if (synths and synths[0]["ok"] is False) or recent_synth_errs >= 2:
            health = "error"
        elif error_count > 0 or warn_count > 0:
            health = "degraded"
        else:
            health = "healthy"

        def _brief(rec: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
            if not rec:
                return None
            return {
                "ts": rec["ts"],
                "level": rec["level"],
                "kind": rec["kind"],
                "ok": rec["ok"],
                "uid": rec["uid"],
                "source": rec["source"],
                "mode": rec["mode"],
                "profile": rec["profile"],
                "voice": rec["voice"],
                "duration_ms": rec["duration_ms"],
                "text": rec["text"][:80] if rec["text"] else "",
                "error": rec["error"][:140] if rec["error"] else "",
                "msg": rec["msg"][:140],
            }

        last_error_rec = next((r for r in entries if r["level"] in ("ERROR", "CRITICAL") or (r["kind"] == "synth" and r["ok"] is False)), None)
        last_warn_rec = next((r for r in entries if r["level"] == "WARNING"), None)

        return {
            "health": health,
            "window_hours": window_hours,
            "total_records": sum(1 for r in entries if r["level"] != "DEBUG"),
            "total_synth": len(synths),
            "ok_synth": len(ok_synths),
            "err_synth": len(err_synths),
            "success_rate": success_rate,
            "avg_ms": avg_ms,
            "warn_count": warn_count,
            "error_count": error_count,
            "polish_warn_count": polish_warn_count,
            "last_synth": _brief(synths[0] if synths else None),
            "last_error": _brief(last_error_rec),
            "last_warn": _brief(last_warn_rec),
            "sources": sources,
        }
