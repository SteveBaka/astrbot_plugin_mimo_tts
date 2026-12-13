# -*- coding: utf-8 -*-
"""出音决策层单测（docs/voice-pipeline-refactor.md §4.3 / §5.2）。

脱离 AstrBot 运行时：用轻量桩替代 plugin / config / event。
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.adaptive_tts import (
    CONTENT_CREATIVE,
    CONTENT_EXPLICIT_READ,
    CONTENT_EXPLICIT_SING,
    CONTENT_LLM_REPLY,
    is_voice_input,
    nl_voice_enabled,
    parse_adaptive_triggers,
    parse_trigger_sources,
    should_auto_tts,
    should_warn_double_polish,
    valves_for,
)
from core.stream_compat import resolve_tts_active


class FakeConfig:
    def __init__(self, sources=None, probability=0.8, auto_tts=True, smart=None):
        self.adaptive_triggers = sources if sources is not None else ["voice_input"]
        self.probability = probability
        if smart is not None:
            self.smart_auto_tts_mode = smart
        self._flat = {"auto_tts": auto_tts}

    def get(self, key, default=None):
        return self._flat.get(key, default)


class FakePlugin:
    def __init__(self, sources=None, probability=0.8, auto_tts=True, enabled=True):
        self.config = FakeConfig(sources, probability, auto_tts)
        self._settings = {"tts_enabled": enabled}
        self.dice_calls = 0

    def _get_user_settings(self, uid):
        return self._settings

    def _random(self):
        self.dice_calls += 1
        return 0.5

    def _should_auto_tts(self, event, uid):
        # 复刻 main._should_auto_tts 的委托关系，但把随机源换成可计数桩
        import core.adaptive_tts as mod

        original = mod.random.random
        mod.random.random = self._random
        try:
            return mod.should_auto_tts(self, event, uid)
        finally:
            mod.random.random = original


class FakeEvent:
    def __init__(self, voice=False, extra=None):
        self._extra = dict(extra or {})
        msg = SimpleNamespace(message=[SimpleNamespace(type="record")] if voice else [])
        self.message_obj = msg

    def get_extra(self, key, default=None):
        return self._extra.get(key, default)

    def set_extra(self, key, value):
        self._extra[key] = value


def _plugin(sources, probability=0.8):
    return FakePlugin(sources, probability)


# ── parse ──

def test_parse_sources_legacy_and_new():
    assert parse_trigger_sources(None) == frozenset()
    assert parse_trigger_sources("voice_input, nl_voice、dice") == frozenset(
        {"voice_input", "nl_voice", "dice"}
    )
    assert parse_trigger_sources(["voice_input", "bogus", "", None]) == frozenset(
        {"voice_input"}
    )
    assert parse_adaptive_triggers("dice") == parse_trigger_sources("dice")


# ── 出音决策真值表 ──

@pytest.mark.parametrize(
    "sources,voice,probability,expected",
    [
        ([], False, 0.8, False),
        (["nl_voice"], False, 0.8, False),
        (["voice_input"], False, 0.8, False),
        (["voice_input"], True, 0.8, True),
        (["dice"], False, 0.0, False),
        (["dice"], False, 1.0, True),
        (["dice"], False, 0.8, True),
        (["voice_input", "dice"], True, 0.0, True),
        (["voice_input", "dice"], False, 0.0, False),
        (["voice_input", "dice"], False, 1.0, True),
    ],
)
def test_should_auto_tts_truth_table(sources, voice, probability, expected, monkeypatch):
    monkeypatch.setattr("core.adaptive_tts.random.random", lambda: 0.5)
    plugin = _plugin(sources, probability)
    event = FakeEvent(voice=voice)
    assert should_auto_tts(plugin, event, "uid") is expected


def test_auto_tts_and_session_gates():
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr("core.adaptive_tts.random.random", lambda: 0.5)
    event = FakeEvent(voice=True)
    assert should_auto_tts(_plugin(["voice_input"]), event, "u") is True
    assert should_auto_tts(FakePlugin(["voice_input"], auto_tts=False), event, "u") is False
    assert should_auto_tts(FakePlugin(["voice_input"], enabled=False), event, "u") is False
    monkeypatch.undo()


def test_smart_auto_tts_mode_absent_is_ignored():
    """移除 smart_auto_tts_mode 后，旧配置残留值不应影响决策。"""
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr("core.adaptive_tts.random.random", lambda: 0.5)
    plugin = _plugin(["dice"], 1.0)
    plugin.config.smart_auto_tts_mode = False
    assert should_auto_tts(plugin, FakeEvent(), "u") is True
    plugin = _plugin([], 1.0)
    plugin.config.smart_auto_tts_mode = True
    assert should_auto_tts(plugin, FakeEvent(voice=True), "u") is False
    monkeypatch.undo()


def test_nl_voice_enabled_and_voice_input_detection():
    assert nl_voice_enabled(_plugin(["nl_voice"])) is True
    assert nl_voice_enabled(_plugin(["voice_input"])) is False
    assert is_voice_input(FakeEvent(voice=True)) is True
    assert is_voice_input(FakeEvent()) is False


# ── 事件级缓存：每条回复只掷一次 ──

def test_resolve_tts_active_caches_dice_once(monkeypatch):
    monkeypatch.setattr("core.adaptive_tts.random.random", lambda: 0.5)
    plugin = FakePlugin(["dice"], 0.8)
    event = FakeEvent()
    assert resolve_tts_active(plugin, event, "u") is True
    assert resolve_tts_active(plugin, event, "u") is True
    assert plugin.dice_calls == 1


# ── 内容类型 × 阀门矩阵 ──

def test_valve_matrix():
    # explicit_read 保留导演注入（/direct 后接 /mimo_say 的既有用法）
    assert valves_for(CONTENT_EXPLICIT_READ) == (False, True, False, True, True)
    assert valves_for(CONTENT_EXPLICIT_SING) == (False, True, True, False, False)
    assert valves_for(CONTENT_CREATIVE) == (True, True, False, True, True)
    assert valves_for(CONTENT_LLM_REPLY) == (True, True, False, True, True)
    assert valves_for("unknown") == valves_for(CONTENT_LLM_REPLY)


def test_double_polish_warning_only_inside_design():
    assert should_warn_double_polish("design", True, True) is True
    assert should_warn_double_polish("default", True, True) is False
    assert should_warn_double_polish("clone", True, True) is False
    assert should_warn_double_polish("design", False, True) is False
    assert should_warn_double_polish("design", True, False) is False
