# -*- coding: utf-8 -*-
"""MiMO TTS 音频容器处理与 SSE 流式拉取 mixin。

从 tts/mimo_provider.py 拆出：把字节格式归一化、流式分片拼接
集中在一起，Provider 只负责请求编排。
"""

from __future__ import annotations

import base64
import io
import json
import wave
from typing import Optional

import aiohttp
from astrbot.api import logger

DEFAULT_PCM_SAMPLE_RATE = 24000
DEFAULT_PCM_CHANNELS = 1
DEFAULT_PCM_SAMPLE_WIDTH = 2
# 官方流式合成约定返回连续原始 PCM（24kHz / 单声道 / 16-bit），
# 不能用 mp3 分片流，否则每片独立编码会在接缝处断续。
STREAM_PCM_FORMAT = "pcm16"


class MiMOStreamingMixin:
    @staticmethod
    def _looks_like_mp3(data: bytes) -> bool:
        return data.startswith(b"ID3") or (
            len(data) >= 2 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0
        )

    @staticmethod
    def _wrap_pcm_as_wav(audio_bytes: bytes) -> bytes:
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav_file:
            wav_file.setnchannels(DEFAULT_PCM_CHANNELS)
            wav_file.setsampwidth(DEFAULT_PCM_SAMPLE_WIDTH)
            wav_file.setframerate(DEFAULT_PCM_SAMPLE_RATE)
            wav_file.writeframes(audio_bytes)
        return buf.getvalue()

    def _normalize_audio_bytes(
        self, audio_bytes: bytes, requested_format: str
    ) -> tuple[bytes, str]:
        """尽量将接口返回的音频整理为 AstrBot 可稳定发送的格式。

        当请求 wav 但 API 返回 mp3 时，自动将实际格式记录为 mp3 并发出警告，
        由调用方决定后续处理方式（当前 _do_tts 会用 actual_fmt 命名文件）。
        """
        normalized = requested_format.lower().strip()
        if audio_bytes.startswith(b"RIFF"):
            return audio_bytes, "wav"
        if audio_bytes.startswith(b"OggS"):
            return audio_bytes, "ogg"
        if self._looks_like_mp3(audio_bytes):
            if normalized in {"wav", "pcm", STREAM_PCM_FORMAT}:
                logger.warning(
                    "MiMO TTS: requested %s but API returned mp3; "
                    "keeping actual format to avoid playback failure",
                    normalized,
                )
            return audio_bytes, "mp3"

        if normalized in {"wav", "pcm", STREAM_PCM_FORMAT}:
            logger.info("MiMO TTS: received raw PCM bytes, wrapping into WAV container")
            return self._wrap_pcm_as_wav(audio_bytes), "wav"

        logger.warning(
            "MiMO TTS: requested format '%s' but response header is unknown; wrapping as WAV for compatibility",
            normalized,
        )
        return self._wrap_pcm_as_wav(audio_bytes), "wav"

    @staticmethod
    def _extract_stream_audio_b64(obj: dict) -> Optional[str]:
        """从流式 chunk 中提取 base64 音频（兼容多种 delta 形态）。"""
        if not isinstance(obj, dict):
            return None
        try:
            choice0 = (obj.get("choices") or [{}])[0]
            delta = choice0.get("delta") or choice0.get("message") or {}
            audio = delta.get("audio") if isinstance(delta, dict) else None
            if isinstance(audio, dict):
                data = audio.get("data") or audio.get("b64")
                if data:
                    return str(data)
            if isinstance(audio, str) and audio:
                return audio
        except (IndexError, TypeError, AttributeError):
            pass
        audio_root = obj.get("audio")
        if isinstance(audio_root, dict):
            data = audio_root.get("data") or audio_root.get("b64")
            if data:
                return str(data)
        if isinstance(audio_root, str) and audio_root:
            return audio_root
        return None

    @staticmethod
    def _wav_pcm_payload(wav_bytes: bytes) -> Optional[bytes]:
        """从完整 WAV 中剥离 RIFF 头，只取 PCM data；失败返回 None。"""
        if not wav_bytes.startswith(b"RIFF") or len(wav_bytes) < 44:
            return None
        try:
            # RIFF: 0-3 RIFF, 4-7 size, 8-11 WAVE, then chunks
            offset = 12
            while offset + 8 <= len(wav_bytes):
                cid = wav_bytes[offset : offset + 4]
                size = int.from_bytes(wav_bytes[offset + 4 : offset + 8], "little")
                data_off = offset + 8
                if cid == b"data":
                    end = min(len(wav_bytes), data_off + max(size, 0))
                    payload = wav_bytes[data_off:end]
                    if payload:
                        return payload
                    return None
                # odd-sized chunk padding
                offset = data_off + size + (size & 1)
            return None
        except Exception:
            return None

    def _join_stream_chunks(
        self, decoded: list[bytes], requested_format: str
    ) -> tuple[bytes, str]:
        """按顺序拼接流式分片。

        - 全是完整 WAV 容器（兼容网关把整段 WAV 逐片下发）→ 各取 PCM data
          再统一包一层 WAV，避免多 RIFF 头导致只播第一片。
        - 其余（MP3 帧流 / Ogg 页 / raw PCM / ID3 分段）→ 顺序拼成一条连续
          比特流后归一化。MP3 分片每个都可能以帧同步头开头，不能因为单看
          开头像 MP3 就把该片当成独立完整音频、只保留最大一片。
        - pcm16 流式分片直接按字节顺序拼接，再包一层标准 WAV（24kHz /
          单声道 / 16-bit），无任何编码接缝。
        """
        decoded = [c for c in decoded if c]
        if not decoded:
            raise RuntimeError("stream 音频拼接后为空")

        if all(c.startswith(b"RIFF") for c in decoded):
            pcm = b""
            for c in decoded:
                part = self._wav_pcm_payload(c)
                pcm += part if part is not None else b""
            if pcm:
                return self._wrap_pcm_as_wav(pcm), "wav"
            # 退化：只用最后一片完整 WAV
            last = decoded[-1]
            return self._normalize_audio_bytes(last, requested_format)

        joined = b"".join(decoded)
        return self._normalize_audio_bytes(joined, requested_format)

    async def _post_stream_once(
        self,
        url: str,
        headers: dict,
        payload: dict,
        requested_format: str,
        stream_timeout: int,
    ) -> Optional[tuple[bytes, str]]:
        """SSE 流式拉取音频片段并拼接；失败抛异常由上层降级非流式。"""
        timeout = aiohttp.ClientTimeout(total=max(5, int(stream_timeout or 60)))
        session = aiohttp.ClientSession(timeout=timeout)
        chunks_b64: list[str] = []
        try:
            async with session.post(url, headers=headers, json=payload) as resp:
                if not (200 <= resp.status < 300):
                    body = await resp.text()
                    raise RuntimeError(f"stream HTTP {resp.status}: {body[:200]}")
                content_type = (resp.headers.get("Content-Type") or "").lower()
                if "text/event-stream" not in content_type and "json" in content_type:
                    data = await resp.json()
                    b64 = self._extract_stream_audio_b64(data)
                    if not b64:
                        raise RuntimeError("stream JSON 无音频字段")
                    chunks_b64.append(b64)
                else:
                    async for raw_line in resp.content:
                        line = raw_line.strip()
                        if not line:
                            continue
                        if line.startswith(b"data:"):
                            line = line[5:].strip()
                        if not line or line == b"[DONE]":
                            if line == b"[DONE]":
                                break
                            continue
                        try:
                            obj = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        b64 = self._extract_stream_audio_b64(obj)
                        if b64:
                            chunks_b64.append(b64)
        finally:
            await session.close()

        if not chunks_b64:
            raise RuntimeError("stream 未收到任何音频分片")
        decoded = [base64.b64decode(c) for c in chunks_b64]
        logger.info(
            "MiMO TTS: stream received %d audio chunks total_decoded=%d first_head=%s",
            len(decoded),
            sum(len(c) for c in decoded),
            decoded[0][:4] if decoded else b"",
        )
        return self._join_stream_chunks(decoded, requested_format)
