# -*- coding: utf-8 -*-
"""MiMO TTS 音频容器处理与 SSE 流式拉取 mixin。

从 tts/mimo_provider.py 拆出：把字节格式归一化、完整容器判断、
流式分片拼接与首片回调逻辑集中在一起，Provider 只负责请求编排。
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

    @staticmethod
    def _is_complete_container(data: bytes) -> bool:
        """判断单片是否自带完整容器头（RIFF / OggS / MP3 帧）。"""
        return (
            data.startswith(b"RIFF")
            or data.startswith(b"OggS")
            or MiMOStreamingMixin._looks_like_mp3(data)
        )

    @staticmethod
    def _split_complete_chunks(decoded: list[bytes]) -> list[bytes]:
        """流式首音快路径筛选。

        网关分两种下发型：真·分片（首个 chunk 无容器头，必须全拼）与
        「每个 chunk 都是独立完整音频」（可先发首段先出声）。只在前者
        以外的情形切分，避免把半截 PCM 当成品播放。
        """
        if len(decoded) < 2:
            return []
        if not all(MiMOStreamingMixin._is_complete_container(c) for c in decoded):
            return []
        return decoded

    def _normalize_audio_bytes(
        self, audio_bytes: bytes, requested_format: str
    ) -> tuple[bytes, str]:
        """尽量将接口返回的音频整理为 AstrBot 可稳定发送的格式。

        当请求 wav 但 API 返回 mp3 时，自动将实际格式记录为 mp3 并发出警告，
        由调用方决定后续处理方式（当前 _do_tts 会用 actual_fmt 命名文件）。
        """
        if audio_bytes.startswith(b"RIFF"):
            return audio_bytes, "wav"
        if audio_bytes.startswith(b"OggS"):
            return audio_bytes, "ogg"
        if self._looks_like_mp3(audio_bytes):
            if requested_format.lower().strip() in {"wav", "pcm"}:
                logger.warning(
                    "MiMO TTS: requested wav but API returned mp3; "
                    "keeping actual format to avoid playback failure"
                )
            return audio_bytes, "mp3"

        normalized = requested_format.lower().strip()
        if normalized in {"wav", "pcm"}:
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
        """拼接流式分片。

        实测部分兼容网关会把「完整 WAV/容器」逐分片下发；直接 b"".join 会得到
        多 RIFF 头的坏文件（ffmpeg 时长可只有几十毫秒）。策略：
        - 全是 RIFF → 各取 PCM data 再统一包一层 WAV
        - 单个完整容器（mp3/ogg/wav）→ 直接用
        - 多个完整容器 → 优先最后一片（通常是最新的完整帧），失败再试拼 PCM
        - 否则当 raw PCM 拼接后 normalize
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

        if len(decoded) > 1:
            complete = [
                c
                for c in decoded
                if c.startswith(b"RIFF")
                or c.startswith(b"OggS")
                or self._looks_like_mp3(c)
            ]
            if len(complete) == len(decoded):
                # 多份完整容器：取最大者（通常信息量最全）
                best = max(complete, key=len)
                logger.warning(
                    "MiMO TTS: stream returned %d complete containers; using largest (%d bytes)",
                    len(complete),
                    len(best),
                )
                return self._normalize_audio_bytes(best, requested_format)

        joined = b"".join(decoded)
        return self._normalize_audio_bytes(joined, requested_format)

    async def _post_stream_once(
        self,
        url: str,
        headers: dict,
        payload: dict,
        requested_format: str,
        stream_timeout: int,
        on_first_ready=None,
    ) -> Optional[tuple[bytes, str]]:
        """SSE 流式拉取音频片段并拼接；失败抛异常由上层降级非流式。

        ``on_first_ready(bytes, fmt)``：网关按完整容器逐片下发时，收到第一片
        即可回调落盘并先发首段语音，把首音延迟从「整段合成时长」压到
        「第一片到达时间」。真·分片（无容器头）不回调，仍走全拼。
        """
        timeout = aiohttp.ClientTimeout(total=max(5, int(stream_timeout or 60)))
        session = aiohttp.ClientSession(timeout=timeout)
        chunks_b64: list[str] = []
        first_ready_sent = False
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
                            if on_first_ready is None or first_ready_sent:
                                continue
                            head = base64.b64decode(b64)
                            # 首片自带完整容器才敢先发，否则后续拼接会出坏音
                            if self._is_complete_container(head):
                                first_ready_sent = True
                                try:
                                    on_first_ready(
                                        *self._normalize_audio_bytes(
                                            head, requested_format
                                        )
                                    )
                                except Exception as e:
                                    logger.warning(
                                        "MiMO TTS: stream first-chunk dispatch failed: %s",
                                        e,
                                    )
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
