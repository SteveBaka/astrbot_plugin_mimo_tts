import { apiPost } from './bridge.js';

const { reactive } = window.Vue;

export const toastState = reactive({
  message: '',
  type: 'info',
  visible: false
});

let toastTimer = null;

export function showToast(msg, type = 'info') {
  if (toastTimer) clearTimeout(toastTimer);
  toastState.message = String(msg || '');
  toastState.type = type;
  toastState.visible = true;
  toastTimer = setTimeout(() => {
    toastState.visible = false;
  }, 3000);
}

export function showError(msg) {
  showToast(msg, 'error');
}

export function showSuccess(msg) {
  showToast(msg, 'success');
}

export async function copyText(text) {
  // 局域网 HTTP 非安全上下文下 navigator.clipboard 不可用，降级到 execCommand
  if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
    try {
      await navigator.clipboard.writeText(text);
      return;
    } catch (_) {
      // 权限拒绝时继续走降级路径
    }
  }
  const ta = document.createElement('textarea');
  ta.value = text;
  ta.setAttribute('readonly', '');
  ta.style.position = 'fixed';
  ta.style.left = '-9999px';
  ta.style.top = '0';
  document.body.appendChild(ta);
  ta.focus();
  ta.select();
  let ok = false;
  try {
    ok = document.execCommand('copy');
  } finally {
    document.body.removeChild(ta);
  }
  if (!ok) {
    throw new Error('当前浏览器不支持自动复制，请手动全选文本框内容复制');
  }
}

export async function fileToBase64(file) {
  const arrayBuf = await file.arrayBuffer();
  const bytes = new Uint8Array(arrayBuf);
  const chunkSize = 0x8000;
  let binary = '';
  for (let i = 0; i < bytes.length; i += chunkSize) {
    binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunkSize));
  }
  return btoa(binary);
}

// 全局共享试听播放器：总览与音色页共用播放态、进度条与手动停止
export const audioPlayer = reactive({
  loadingKey: '',
  playingKey: '',
  playingMode: '',
  progress: 0
});

let currentAudio = null;

export function stopPreviewAudio() {
  if (currentAudio) {
    try {
      currentAudio.pause();
      currentAudio.currentTime = 0;
    } catch (_) {
      // 忽略已销毁音频的异常
    }
    currentAudio = null;
  }
  audioPlayer.playingKey = '';
  audioPlayer.playingMode = '';
  audioPlayer.progress = 0;
}

const SPEAK_MODES = ['default', 'clone', 'design'];

export function resolveProfilePreviewMode(profile, preferredMode = '', globalOutputMode = 'default') {
  const pref = String(preferredMode || '').trim();
  if (SPEAK_MODES.includes(pref)) return pref;

  const p = profile || {};
  const locked = String(p.tts_mode || '').trim();
  if (SPEAK_MODES.includes(locked)) return locked;

  const rawModes = Array.isArray(p.modes) ? p.modes.filter(m => SPEAK_MODES.includes(m)) : [];
  const allowed = rawModes.length ? rawModes : SPEAK_MODES;
  const isReady = m => {
    if (m === 'clone') return !!(p.clone_audio_path || '').trim();
    if (m === 'design') return !!(p.design_description || '').trim();
    return true;
  };

  const globalMode = SPEAK_MODES.includes(globalOutputMode) ? globalOutputMode : 'default';
  if (allowed.includes(globalMode) && isReady(globalMode)) return globalMode;
  if (allowed.includes('default')) return 'default';
  const ready = allowed.find(isReady);
  return ready || allowed[0] || 'default';
}

export async function playProfilePreview(profile, kind = 'speak', options = {}) {
  const baseKey = (profile && profile.id) || '__draft__';
  const key = kind === 'sing' ? `${baseKey}:sing` : baseKey;

  if (audioPlayer.playingKey === key) {
    stopPreviewAudio();
    return;
  }
  if (audioPlayer.loadingKey === key) return;

  const opts = typeof options === 'object' && options ? options : {};
  const targetMode = kind === 'sing'
    ? 'sing'
    : resolveProfilePreviewMode(profile, opts.mode || '', opts.globalMode || 'default');

  if (kind !== 'sing' && targetMode === 'clone' && !(profile && (profile.clone_audio_path || '').trim())) {
    showError('克隆模式需先在本档案绑定参考音频');
    return;
  }

  stopPreviewAudio();
  audioPlayer.loadingKey = key;

  let body;
  if (kind === 'sing') {
    body = { text: '一闪一闪亮晶晶，满天都是小星星', sing: true };
    if (profile.sing_style) body.sing_style = profile.sing_style;
    if (profile.voice) body.voice = profile.voice;
    if (profile.speed && Number(profile.speed) > 0) body.speed = Number(profile.speed);
    if (profile.pitch !== null && profile.pitch !== undefined && profile.pitch !== '') {
      body.pitch = Number(profile.pitch);
    }
  } else {
    const label = (profile.name || profile.voice || '你的语音助手').trim();
    const text = (profile.preview_text || '').trim() || `你好，我是${label}，很高兴认识你。`;
    body = { text, tts_mode: targetMode };
    if (profile.voice) body.voice = profile.voice;
    if (profile.style_hint) body.style_hint = profile.style_hint;
    if (profile.clone_style_prompt) body.clone_style_prompt = profile.clone_style_prompt;
    if (profile.clone_audio_tags) body.clone_audio_tags = profile.clone_audio_tags;
    if (profile.clone_audio_path) body.clone_audio_path = profile.clone_audio_path;
    if (profile.design_description) body.design_description = profile.design_description;
    if (profile.emotion) body.emotion = profile.emotion;
    if (profile.speed && Number(profile.speed) > 0) body.speed = Number(profile.speed);
    if (profile.pitch !== null && profile.pitch !== undefined && profile.pitch !== '') {
      body.pitch = Number(profile.pitch);
    }
  }

  try {
    const reqPayload = Object.assign({ uid: 'webui', format: 'mp3', preview: true }, body);
    if (profile && profile.id) reqPayload.profile_id = profile.id;
    const result = await apiPost('tts', reqPayload);
    if (!result) {
      showError('试听失败：无响应');
      return;
    }
    if (result.error) {
      showError(result.error);
      return;
    }
    if (!result.audio_b64) {
      showError('试听失败：未返回音频数据');
      return;
    }
    const audio = new Audio(`data:${result.mime || 'audio/mpeg'};base64,${result.audio_b64}`);
    currentAudio = audio;
    audioPlayer.playingKey = key;
    audioPlayer.playingMode = (result.meta && result.meta.mode) || targetMode;
    audioPlayer.progress = 4;

    audio.addEventListener('timeupdate', () => {
      if (currentAudio !== audio) return;
      if (audio.duration && isFinite(audio.duration) && audio.duration > 0) {
        audioPlayer.progress = Math.min(100, Math.round((audio.currentTime / audio.duration) * 100));
      }
    });
    audio.addEventListener('ended', () => {
      if (currentAudio !== audio) return;
      stopPreviewAudio();
    });
    audio.addEventListener('error', () => {
      if (currentAudio !== audio) return;
      stopPreviewAudio();
    });

    await audio.play();
  } catch (e) {
    stopPreviewAudio();
    showError('试听失败: ' + (e.message || e));
  } finally {
    if (audioPlayer.loadingKey === key) {
      audioPlayer.loadingKey = '';
    }
  }
}
