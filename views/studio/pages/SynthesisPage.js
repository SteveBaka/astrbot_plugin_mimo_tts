import { apiGet, apiPost } from '../core/bridge.js';
import { icon } from '../core/icons.js';
import {
  EMOTION_OPTIONS,
  BUILTIN_VOICES,
  FORMATS,
  PRESETS,
  detectEmotionClient,
  modeLabel
} from '../core/constants.js';
import { studioStore } from '../core/store.js';
import { fileToBase64, showError, showSuccess } from '../core/utils.js';

const { ref, computed, watch, onMounted, nextTick } = window.Vue;

function parseSingStylesList(raw) {
  if (Array.isArray(raw)) return raw;
  if (typeof raw !== 'string') return [];
  const text = raw.trim();
  if (!text) return [];
  try {
    const parsed = JSON.parse(text);
    return Array.isArray(parsed) ? parsed : [];
  } catch (_) {
    return [];
  }
}

export const SynthesisPage = {
  setup() {
    const text = ref('');
    const workKind = ref('speak'); // speak | sing
    const voiceMode = ref('default'); // default | design | clone
    const selectedVoice = ref('mimo_default');
    const singVoice = ref('mimo_default');

    const profiles = ref([]);
    const selectedProfileId = ref('');

    const styleHint = ref('');
    const designDescription = ref('');
    const cloneStylePrompt = ref('');
    const cloneAudioTags = ref('');
    const cloneAudioPath = ref('');
    const cloneAudioFiles = ref([]);
    const uploadingClone = ref(false);

    const singStyleGroup = ref('');
    const singStyle = ref('');
    const singStylesList = ref([]);
    const singPolishEnabled = ref(false);

    const emotion = ref('auto');
    const speed = ref(1.0);
    const pitch = ref(0);
    const audioFormat = ref('wav');
    const breathEnabled = ref(false);
    const stressEnabled = ref(false);
    const laughterEnabled = ref(false);
    const pauseEnabled = ref(false);
    const voicePolishEnabled = ref(false);
    const dialect = ref('');
    const volume = ref('');
    const showAdvanced = ref(false);
    const activePreset = ref('');

    const synthesizing = ref(false);
    const synthDuration = ref('');
    const synthActualFormat = ref('');
    const synthSummaryLabel = ref('');
    const audioSrc = ref('');
    const audioRef = ref(null);
    const registeredVoices = ref([]);

    const savePopoverOpen = ref(false);
    const saveNewName = ref('');
    const savingProfile = ref(false);

    const showDirector = ref(false);
    const directorUid = ref('webui');
    const directorEnabled = ref(false);
    const directorParseLlm = ref(false);
    const directorScenes = ref([]);
    const directorCharacters = ref([]);
    const directorCharactersEnabled = ref(false);
    const directorCharPick = ref('');
    const directorScenePick = ref('');
    const directorSceneProfiles = ref([]);
    const directorSceneProfilePick = ref('');
    const directorCustom = ref('');
    const directorApplyMode = ref('session');
    const directorState = ref({ pending: null, sticky: null, effective: '', snapshot: null, profileScene: null });
    const directorBusy = ref(false);

    const cfgStreamLlm = ref(false);
    const cfgSegmentation = ref(false);
    const apiStreamSynthesis = ref(false);
    const globalCfg = ref({});

    const modes = [
      { value: 'default', label: '默认 (预置)' },
      { value: 'design', label: '声音设计' },
      { value: 'clone', label: '声音克隆' }
    ];

    const selectedProfile = computed(() =>
      profiles.value.find(p => p.id === selectedProfileId.value) || null
    );

    const knownSessionUids = computed(() =>
      Object.keys(studioStore.sessions || {}).sort()
    );

    const legacyCloneVoices = computed(() =>
      registeredVoices.value.filter(v => v.type === 'clone')
    );

    const legacyDesignVoices = computed(() =>
      registeredVoices.value.filter(v => v.type === 'design')
    );

    const defaultSpeakVoices = computed(() => {
      if (voiceMode.value === 'default') return BUILTIN_VOICES;
      if (voiceMode.value === 'design') {
        const list = legacyDesignVoices.value.map(v => ({ id: v.id, label: v.name || v.id }));
        return list.length ? list : [{ id: '', label: '— 直接用下方描述即可 —' }];
      }
      const list = legacyCloneVoices.value.map(v => ({ id: v.id, label: v.name || v.id }));
      return list.length ? list : [{ id: '', label: '— 选择/上传下方参考音频 —' }];
    });

    const streamSegConflict = computed(() => !!(cfgStreamLlm.value && cfgSegmentation.value));

    const effectiveModelLabel = computed(() => {
      if (workKind.value === 'sing') {
        return `${globalCfg.value.model || 'mimo-v2.5-tts'} · 唱歌演绎`;
      }
      if (voiceMode.value === 'design') {
        return `${globalCfg.value.design_model || 'mimo-v2.5-tts-voicedesign'} · 声音设计`;
      }
      if (voiceMode.value === 'clone') {
        return `${globalCfg.value.clone_model || 'mimo-v2.5-tts-voiceclone'} · 声音克隆`;
      }
      return `${globalCfg.value.model || 'mimo-v2.5-tts'} · 默认朗读`;
    });

    const effectiveVoiceSummary = computed(() => {
      if (workKind.value === 'sing') {
        const v = BUILTIN_VOICES.find(x => x.id === singVoice.value);
        return v ? v.name : (singVoice.value || 'mimo_default');
      }
      if (voiceMode.value === 'clone') {
        if (cloneAudioPath.value) {
          const hit = cloneAudioFiles.value.find(f => f.path === cloneAudioPath.value);
          return hit ? hit.filename : cloneAudioPath.value.split('/').pop();
        }
        return selectedVoice.value || '未选参考音频';
      }
      if (voiceMode.value === 'design') {
        const desc = designDescription.value.trim();
        return desc ? `描述：${desc.slice(0, 22)}${desc.length > 22 ? '…' : ''}` : '未填设计描述';
      }
      const v = BUILTIN_VOICES.find(x => x.id === selectedVoice.value);
      return v ? v.name : (selectedVoice.value || 'mimo_default');
    });

    const directorChannelStatus = computed(() => {
      if (!directorEnabled.value) return '未启用';
      if (workKind.value === 'sing') return '唱歌模式跳过导演';
      if (voiceMode.value === 'design') return 'design 模式不注入';
      const pending = directorState.value.pending;
      const sticky = directorState.value.sticky;
      if (pending) return `一次性：${pending.scene_name || pending.summary}`;
      if (sticky) return `常驻：${sticky.scene_name || sticky.summary}`;
      return '待命（未激活）';
    });

    const selectedCloneFilename = computed(() => {
      if (!cloneAudioPath.value) return '';
      const hit = cloneAudioFiles.value.find(f => f.path === cloneAudioPath.value);
      return hit ? hit.filename : cloneAudioPath.value.split('/').pop();
    });

    watch(voiceMode, nextMode => {
      const list = defaultSpeakVoices.value;
      if (nextMode === 'default') {
        if (!BUILTIN_VOICES.find(v => v.id === selectedVoice.value)) {
          selectedVoice.value = globalCfg.value.default_voice || 'mimo_default';
        }
      } else if (list.length > 0 && !list.find(v => v.id === selectedVoice.value)) {
        selectedVoice.value = list[0].id;
      }
    });

    let dirWatchTimer = null;
    watch(directorUid, () => {
      if (dirWatchTimer) clearTimeout(dirWatchTimer);
      dirWatchTimer = setTimeout(() => {
        if (directorEnabled.value) refreshDirectorState();
      }, 320);
    });

    function onSingGroupChange() {
      const name = singStyleGroup.value;
      if (!name) return;
      const group = singStylesList.value.find(g => g.name === name);
      if (group) {
        singStyle.value = group.name;
        if (group.voice && BUILTIN_VOICES.find(v => v.id === group.voice)) {
          singVoice.value = group.voice;
        }
        if (group.speed !== null && group.speed !== undefined) {
          speed.value = Number(group.speed);
        }
        if (group.pitch !== null && group.pitch !== undefined) {
          pitch.value = Number(group.pitch);
        }
      }
    }

    function applyGlobalFallbacks() {
      const c = globalCfg.value || {};
      selectedVoice.value = c.default_voice || 'mimo_default';
      singVoice.value = c.default_voice || 'mimo_default';
      styleHint.value = c.style_hint || '';
      designDescription.value = c.design_voice_description || '';
      cloneStylePrompt.value = c.clone_style_prompt || '';
      cloneAudioTags.value = c.clone_audio_tags || '';
      cloneAudioPath.value = '';
      singStyle.value = '';
      singStyleGroup.value = '';
      emotion.value = c.emotion_override || 'auto';
      speed.value = Number(c.default_speed || 1.0);
      pitch.value = Number(c.default_pitch || 0);
      audioFormat.value = c.audio_format || 'wav';
      breathEnabled.value = !!c.breath_enabled;
      stressEnabled.value = !!c.stress_enabled;
      laughterEnabled.value = !!c.laughter_enabled;
      pauseEnabled.value = !!c.pause_enabled;
    }

    function selectProfile(profile) {
      activePreset.value = '';
      savePopoverOpen.value = false;
      if (!profile) {
        selectedProfileId.value = '';
        applyGlobalFallbacks();
        return;
      }
      selectedProfileId.value = profile.id;
      const c = globalCfg.value || {};
      const modesList = Array.isArray(profile.modes) ? profile.modes : [];

      styleHint.value = profile.style_hint || c.style_hint || '';
      designDescription.value = profile.design_description || c.design_voice_description || '';
      cloneStylePrompt.value = profile.clone_style_prompt || c.clone_style_prompt || '';
      cloneAudioTags.value = profile.clone_audio_tags || c.clone_audio_tags || '';
      cloneAudioPath.value = profile.clone_audio_path || '';
      singStyle.value = profile.sing_style || '';
      singStyleGroup.value = singStylesList.value.some(g => g.name === profile.sing_style)
        ? profile.sing_style
        : '';

      if (profile.emotion) {
        emotion.value = profile.emotion;
      } else {
        emotion.value = c.emotion_override || 'auto';
      }
      speed.value = Number(profile.speed && Number(profile.speed) > 0 ? profile.speed : (c.default_speed || 1.0));
      pitch.value = profile.pitch !== null && profile.pitch !== undefined && profile.pitch !== ''
        ? Number(profile.pitch)
        : Number(c.default_pitch || 0);

      if (profile.voice && BUILTIN_VOICES.find(v => v.id === profile.voice)) {
        selectedVoice.value = profile.voice;
        singVoice.value = profile.voice;
      } else {
        selectedVoice.value = c.default_voice || 'mimo_default';
        singVoice.value = c.default_voice || 'mimo_default';
      }

      if (workKind.value === 'sing' && (!modesList.length || modesList.includes('sing'))) {
        return;
      }
      if (modesList.length === 1 && modesList[0] === 'sing') {
        workKind.value = 'sing';
        return;
      }

      workKind.value = 'speak';
      const locked = (profile.tts_mode || '').trim();
      const speakModes = ['default', 'clone', 'design'];
      const allowedSpeak = modesList.length
        ? modesList.filter(m => speakModes.includes(m))
        : speakModes;
      const isModeReady = m => {
        if (m === 'clone') return !!(profile.clone_audio_path || '').trim();
        if (m === 'design') return !!(profile.design_description || '').trim();
        return true;
      };
      const globalMode = speakModes.includes(c.tts_output_mode) ? c.tts_output_mode : 'default';
      if (locked && speakModes.includes(locked)) {
        voiceMode.value = locked;
      } else if (allowedSpeak.includes(globalMode) && isModeReady(globalMode)) {
        voiceMode.value = globalMode;
      } else if (allowedSpeak.includes('default')) {
        voiceMode.value = 'default';
      } else {
        voiceMode.value = allowedSpeak.find(isModeReady) || allowedSpeak[0] || 'default';
      }
    }

    function applyPreset(preset) {
      activePreset.value = preset.name;
      selectedProfileId.value = '';
      workKind.value = 'speak';
      voiceMode.value = 'default';
      selectedVoice.value = preset.voice;
      emotion.value = preset.emotion;
      speed.value = preset.speed;
      pitch.value = preset.pitch;
      breathEnabled.value = preset.breath;
      stressEnabled.value = preset.stress;
      styleHint.value = preset.style_hint || '';
      showSuccess(`已套用预置灵感「${preset.label}」`);
    }

    async function loadProfiles() {
      const res = await apiGet('profiles');
      if (res && Array.isArray(res.profiles)) {
        profiles.value = res.profiles;
        studioStore.profiles = res.profiles.slice();
      }
    }

    async function loadVoices() {
      const res = await apiGet('voices');
      if (res) registeredVoices.value = res.registered || [];
    }

    async function loadCloneAudioFiles() {
      const res = await apiGet('voices/clone-audio-files');
      if (res && Array.isArray(res.files)) {
        cloneAudioFiles.value = res.files;
      }
    }

    async function loadSynthConfig() {
      const res = await apiGet('config');
      if (res && res.config) {
        const c = res.config;
        globalCfg.value = c;
        singStylesList.value = parseSingStylesList(c.sing_styles);
        singPolishEnabled.value = !!c.sing_lyrics_polish;
        voicePolishEnabled.value = !!c.enable_voice_polish;
        directorEnabled.value = !!c.director_enabled;
        directorParseLlm.value = !!c.director_parse_llm;
        cfgStreamLlm.value = !!c.stream_llm_tts_compat;
        cfgSegmentation.value = !!c.enable_segmentation;
        apiStreamSynthesis.value = !!c.tts_stream_synthesis;
        if (!selectedProfileId.value) {
          applyGlobalFallbacks();
        }
      }
    }

    async function loadDirectorConsole() {
      const scenes = await apiGet('director/scenes');
      if (scenes) {
        directorEnabled.value = !!scenes.enabled;
        directorParseLlm.value = !!scenes.parse_llm;
        directorScenes.value = scenes.scenes || [];
        directorCharacters.value = (scenes.characters || []).slice().sort((a, b) =>
          String(a.name || a.id || '').localeCompare(String(b.name || b.id || ''), 'zh-Hans-CN')
        );
        directorCharactersEnabled.value = !!scenes.characters_enabled;
        directorSceneProfiles.value = scenes.scene_profiles || [];
        if (!directorScenePick.value && directorScenes.value.length) {
          directorScenePick.value = directorScenes.value[0].name;
        }
      }
      await refreshDirectorState();
    }

    async function refreshDirectorState() {
      const st = await apiGet('director/state', { uid: directorUid.value });
      if (st) {
        directorState.value = {
          pending: st.pending || null,
          sticky: st.sticky || null,
          effective: st.effective || st.mode || '',
          snapshot: st.snapshot || null,
          profileScene: st.profile_scene || null
        };
      }
    }

    function runDetectEmotion() {
      if (!text.value.trim()) {
        showError('请先输入文本');
        return;
      }
      const detected = detectEmotionClient(text.value);
      emotion.value = detected;
      showSuccess(`检测到情感：${detected}`);
    }

    async function onUploadCloneAudio(event) {
      const file = event.target.files && event.target.files[0];
      event.target.value = '';
      if (!file) return;
      uploadingClone.value = true;
      try {
        const file_b64 = await fileToBase64(file);
        const res = await apiPost('profiles/clone-audio', {
          profile_id: selectedProfileId.value || '',
          filename: file.name,
          file_b64
        });
        if (!res || res.error) {
          showError((res && res.error) || '参考音频上传失败');
          return;
        }
        cloneAudioPath.value = res.audio_path || '';
        await loadCloneAudioFiles();
        showSuccess(`已上传参考音频：${res.audio_filename || file.name}`);
      } finally {
        uploadingClone.value = false;
      }
    }

    function buildProfilePayloadFromBench(targetId, targetName, existingProfile) {
      const base = existingProfile ? Object.assign({}, existingProfile) : {};
      const modesSet = new Set(Array.isArray(base.modes) ? base.modes : []);
      if (workKind.value === 'sing') {
        modesSet.add('sing');
      } else {
        modesSet.add(voiceMode.value);
      }
      return Object.assign(base, {
        id: targetId || '',
        name: targetName,
        style_hint: styleHint.value.trim(),
        design_description: designDescription.value.trim(),
        clone_style_prompt: cloneStylePrompt.value.trim(),
        clone_audio_tags: cloneAudioTags.value.trim(),
        clone_audio_path: cloneAudioPath.value.trim(),
        sing_style: singStyle.value.trim(),
        voice: workKind.value === 'sing' ? singVoice.value : selectedVoice.value,
        emotion: (emotion.value === 'auto' || emotion.value === 'off') ? '' : emotion.value,
        speed: Number(speed.value),
        pitch: Number(pitch.value),
        modes: Array.from(modesSet)
      });
    }

    async function updateCurrentProfile() {
      const prof = selectedProfile.value;
      if (!prof) return;
      savingProfile.value = true;
      try {
        const entry = buildProfilePayloadFromBench(prof.id, prof.name || prof.id, prof);
        const res = await apiPost('profiles/save', { profile: entry });
        if (!res || res.error) {
          showError((res && res.error) || '更新档案失败');
          return;
        }
        await loadProfiles();
        showSuccess(`已将当前工作台参数同步至档案「${entry.name}」`);
      } finally {
        savingProfile.value = false;
      }
    }

    function openSaveNewPopover() {
      saveNewName.value = selectedProfile.value
        ? `${selectedProfile.value.name || selectedProfile.value.id} 副本`
        : '';
      savePopoverOpen.value = !savePopoverOpen.value;
    }

    async function saveAsNewProfile() {
      const name = saveNewName.value.trim();
      if (!name) {
        showError('请先填写新档案名称');
        return;
      }
      savingProfile.value = true;
      try {
        const entry = buildProfilePayloadFromBench('', name, null);
        const res = await apiPost('profiles/save', { profile: entry });
        if (!res || res.error) {
          showError((res && res.error) || '保存档案失败');
          return;
        }
        await loadProfiles();
        const saved = (res.profiles || []).find(p => p.name === name);
        if (saved) selectedProfileId.value = saved.id;
        savePopoverOpen.value = false;
        showSuccess(`已新建风格档案「${name}」`);
      } finally {
        savingProfile.value = false;
      }
    }

    async function synthesize() {
      if (!text.value.trim()) {
        showError(workKind.value === 'sing' ? '请输入歌词文本' : '请输入要合成的文本');
        return;
      }
      if (workKind.value === 'speak' && voiceMode.value === 'design' && !designDescription.value.trim()) {
        showError('声音设计模式下请填写声音描述');
        return;
      }
      if (workKind.value === 'speak' && voiceMode.value === 'clone' && !cloneAudioPath.value.trim() && !selectedVoice.value) {
        showError('声音克隆模式下请先选择或上传参考音频');
        return;
      }

      synthesizing.value = true;
      audioSrc.value = '';
      const startedAt = performance.now();

      const body = {
        text: text.value.trim(),
        uid: directorUid.value.trim() || 'webui',
        sing: workKind.value === 'sing',
        tts_mode: workKind.value === 'sing' ? 'default' : voiceMode.value,
        voice: workKind.value === 'sing' ? singVoice.value : selectedVoice.value,
        speed: speed.value,
        pitch: pitch.value,
        breath: breathEnabled.value,
        stress: stressEnabled.value,
        laughter: laughterEnabled.value,
        pause: pauseEnabled.value,
        format: audioFormat.value,
        voice_polish: voicePolishEnabled.value,
        tts_stream_synthesis: workKind.value === 'speak' && voiceMode.value === 'default' && apiStreamSynthesis.value
      };

      if (selectedProfileId.value) body.profile_id = selectedProfileId.value;
      if (workKind.value === 'sing') {
        if (singStyle.value.trim()) body.sing_style = singStyle.value.trim();
      } else {
        body.style_hint = styleHint.value.trim();
        if (voiceMode.value === 'design') {
          body.design_description = designDescription.value.trim();
        }
        if (voiceMode.value === 'clone') {
          body.clone_style_prompt = cloneStylePrompt.value.trim();
          body.clone_audio_tags = cloneAudioTags.value.trim();
          if (cloneAudioPath.value.trim()) body.clone_audio_path = cloneAudioPath.value.trim();
        }
      }
      if (emotion.value && emotion.value !== 'auto') body.emotion = emotion.value;
      if (dialect.value.trim()) body.dialect = dialect.value.trim();
      if (volume.value) body.volume = volume.value;

      try {
        const result = await apiPost('tts', body);
        if (!result) {
          showError('合成失败：无响应');
        } else if (result.error) {
          showError(result.error);
        } else if (result.audio_b64) {
          const elapsed = ((performance.now() - startedAt) / 1000).toFixed(2);
          synthDuration.value = `${elapsed}s`;
          synthActualFormat.value = (result.format || audioFormat.value).toUpperCase();
          synthSummaryLabel.value = selectedProfile.value
            ? `档案：${selectedProfile.value.name}`
            : effectiveModelLabel.value;
          audioSrc.value = `data:${result.mime || 'audio/wav'};base64,${result.audio_b64}`;
          await nextTick();
          if (audioRef.value) {
            audioRef.value.load();
            audioRef.value.play().catch(() => {});
          }
        }
      } catch (e) {
        showError('合成失败：' + (e.message || e));
      } finally {
        synthesizing.value = false;
      }
    }

    async function applyDirector() {
      if (!directorEnabled.value) {
        showError('导演模式未启用：请先在「引擎配置 → 导演模式」打开总开关');
        return;
      }
      directorBusy.value = true;
      try {
        const custom = directorCustom.value.trim();
        const body = { uid: directorUid.value.trim() || 'webui', mode: directorApplyMode.value };
        if (custom) {
          body.text = custom;
        } else if (directorCharactersEnabled.value && directorCharPick.value) {
          body.character_id = directorCharPick.value;
        } else if (directorSceneProfilePick.value) {
          body.scene_profile_id = directorSceneProfilePick.value;
        } else if (directorScenePick.value) {
          body.text = directorScenePick.value;
        } else {
          showError('请选择场景档案/角色/内置场景或填写自定义描述');
          return;
        }
        const res = await apiPost('director/apply', body);
        if (!res || res.error) {
          showError((res && res.error) || '应用失败：接口无响应');
        } else {
          showSuccess('已设置本会话' + (body.mode === 'once' ? '一次性' : '常驻') + '导演配置');
          await refreshDirectorState();
        }
      } finally {
        directorBusy.value = false;
      }
    }

    async function clearDirector(layer = 'all') {
      directorBusy.value = true;
      try {
        const res = await apiPost('director/clear', { uid: directorUid.value.trim() || 'webui', layer });
        if (!res) {
          showError('清除失败：接口无响应');
        } else if (res.error) {
          showError(res.error);
        } else {
          if (layer === 'sticky') showSuccess('已清除常驻配置');
          else if (layer === 'pending') showSuccess('已清除一次性配置');
          else if (res.restored) showSuccess('已清除导演配置，并恢复进入前音色/模式');
          else showSuccess('已清除导演配置（常驻 + 一次性）');
          await refreshDirectorState();
        }
      } finally {
        directorBusy.value = false;
      }
    }

    onMounted(async () => {
      await Promise.all([
        loadSynthConfig(),
        loadProfiles(),
        loadVoices(),
        loadCloneAudioFiles(),
        loadDirectorConsole()
      ]);
    });

    return {
      text, workKind, voiceMode, selectedVoice, singVoice,
      profiles, selectedProfileId, selectedProfile,
      styleHint, designDescription, cloneStylePrompt, cloneAudioTags,
      cloneAudioPath, cloneAudioFiles, uploadingClone, selectedCloneFilename,
      singStyleGroup, singStyle, singStylesList, singPolishEnabled,
      emotion, speed, pitch, audioFormat,
      breathEnabled, stressEnabled, laughterEnabled, pauseEnabled,
      voicePolishEnabled, dialect, volume, showAdvanced, activePreset,
      synthesizing, synthDuration, synthActualFormat, synthSummaryLabel,
      audioSrc, audioRef,
      savePopoverOpen, saveNewName, savingProfile,
      showDirector, directorUid, directorEnabled, directorParseLlm,
      directorScenes, directorCharacters, directorCharactersEnabled,
      directorCharPick, directorScenePick, directorSceneProfiles, directorSceneProfilePick,
      directorCustom, directorApplyMode,
      directorState, directorBusy, knownSessionUids,
      apiStreamSynthesis, streamSegConflict,
      modes, defaultSpeakVoices, legacyCloneVoices, legacyDesignVoices,
      effectiveModelLabel, effectiveVoiceSummary, directorChannelStatus,
      EMOTION_OPTIONS, BUILTIN_VOICES, FORMATS, PRESETS, modeLabel,
      selectProfile, onSingGroupChange, applyPreset, runDetectEmotion,
      onUploadCloneAudio, updateCurrentProfile, openSaveNewPopover, saveAsNewProfile,
      synthesize, applyDirector, clearDirector, refreshDirectorState, icon
    };
  },
  template: `
<div class="page-container synthesis-page">
  <div class="top-rail holo-reveal" style="--d:30ms">
    <div>
      <div class="sys-tag">
        <span>SYS.01 // ACOUSTIC SYNTHESIS BENCH</span>
        <span class="sys-status">{{ workKind === 'sing' ? 'SING MODE' : voiceMode.toUpperCase() }}</span>
      </div>
      <div class="main-title"><span v-html="icon('microphone')"></span> 合成工作台</div>
    </div>
    <div class="rail-actions">
      <button type="button" class="cmd-btn sm ghost" @click="text = ''" :disabled="!text">清空文本</button>
      <button class="cmd-btn primary" @click="synthesize" :disabled="synthesizing">
        <span v-if="synthesizing" class="spinner"></span>
        <span v-else v-html="icon('microphone')"></span>
        {{ synthesizing ? '合成中…' : (workKind === 'sing' ? '开始唱歌合成' : '立即合成语音') }}
      </button>
    </div>
  </div>

  <div v-if="streamSegConflict" class="hud-alert" role="status">
    <span v-html="icon('alert-circle')"></span>
    <span>
      <strong>自动回复「流式 + 分段」为二选一：</strong>全局已同时开启流式兼容与文本分段。聊天自动回复会降级为全文一条音；<strong>本页手动合成不受影响</strong>。可在「引擎配置」调整。
    </span>
  </div>

  <div class="synth-workspace">
    <!-- 左栏：文本输入 + 风格档案快选 + 通道配置 + 试听坞 -->
    <div class="synth-col">
      <div class="hud-panel synth-card-accent holo-reveal" style="--d:60ms">
        <div class="hp-head">
          <div class="hp-title"><span v-html="icon('microphone')"></span> {{ workKind === 'sing' ? '输入歌词文本' : '输入合成文本' }}</div>
          <div class="inline-row">
            <span class="hint-text mono">{{ text.length }} / 5000</span>
            <button type="button" class="cmd-btn sm" @click="runDetectEmotion" title="根据文本关键词自动推断情感">
              <span v-html="icon('sparkles')"></span> 检测情感
            </button>
          </div>
        </div>
        <textarea
          v-model="text"
          :placeholder="workKind === 'sing' ? '输入歌词片段（支持每句换行，可选首行括号如 (温柔)）...' : '输入要合成的语音文本，支持 MiMO 标签如 [轻笑]、[叹气]...'"
          rows="4"
          class="text-input synth-textarea"
        ></textarea>

        <!-- 输入文本下方直接配置本次合成风格档案 -->
        <div class="profile-picker-strip">
          <div class="hp-head" style="padding-bottom:4px;border-bottom:none;">
            <label class="control-label">
              本次合成风格档案
              <em class="field-note">点选直接载入档案音色与风格，单次微调不改原档案</em>
            </label>
          </div>
          <div class="profile-chip-rail">
            <button
              type="button"
              class="profile-mini-chip"
              :class="{ active: !selectedProfileId }"
              @click="selectProfile(null)"
            >
              <span class="mini-dot"></span>
              <span class="mini-name">自由手调（不用档案）</span>
            </button>
            <button
              v-for="p in profiles"
              :key="p.id"
              type="button"
              class="profile-mini-chip"
              :class="{ active: selectedProfileId === p.id }"
              @click="selectProfile(p)"
              :title="p.style_hint || p.design_description || p.clone_style_prompt || p.sing_style || p.name"
            >
              <img v-if="p.avatar_b64" :src="p.avatar_b64" class="mini-avatar" alt="">
              <span v-else class="mini-dot"></span>
              <span class="mini-name">{{ p.name || p.id }}</span>
              <span v-if="p.modes && p.modes.length" class="mini-modes">{{ p.modes.map(modeLabel).join('·') }}</span>
            </button>
          </div>

          <div v-if="selectedProfile" class="profile-active-banner">
            <div class="inline-row">
              <span class="badge default">{{ selectedProfile.name || selectedProfile.id }}</span>
              <span class="hint-text">
                {{ selectedProfile.source_persona_id ? '源自人格：' + selectedProfile.source_persona_id : '已套用档案参数' }}
              </span>
            </div>
            <div class="inline-row">
              <button type="button" class="cmd-btn sm" @click="updateCurrentProfile" :disabled="savingProfile">
                <span v-html="icon('save')"></span> 更新回此档案
              </button>
              <button type="button" class="cmd-btn sm ghost" @click="openSaveNewPopover">
                <span v-html="icon('plus')"></span> 另存为新档案
              </button>
            </div>
          </div>
          <div v-else class="inline-row" style="justify-content:space-between;">
            <span class="hint-text">当前处于自由手调状态（以全局配置或预置灵感为基底）。</span>
            <button type="button" class="btn-link" @click="openSaveNewPopover">
              + 将当前参数存为风格档案
            </button>
          </div>

          <div v-if="savePopoverOpen" class="sub-block" style="margin-top:4px;">
            <div class="inline-row">
              <input
                v-model="saveNewName"
                type="text"
                class="text-input"
                style="flex:1;min-width:160px;"
                placeholder="输入新档案名称（如：深夜电台）"
                @keyup.enter="saveAsNewProfile"
              >
              <button type="button" class="cmd-btn sm primary" @click="saveAsNewProfile" :disabled="savingProfile">
                <span v-if="savingProfile" class="spinner"></span>
                <span v-else v-html="icon('save')"></span>
                确认保存
              </button>
              <button type="button" class="cmd-btn sm ghost" @click="savePopoverOpen = false">取消</button>
            </div>
          </div>
        </div>
      </div>

      <!-- 工种切换与通道配置 -->
      <div class="hud-panel holo-reveal" style="--d:90ms">
        <div class="hp-head">
          <div class="hp-title"><span v-html="icon('planet')"></span> 合成通道与风格参数</div>
          <div class="synth-work-tabs">
            <button
              type="button"
              class="work-tab"
              :class="{ active: workKind === 'speak' }"
              @click="workKind = 'speak'"
            >语音朗读</button>
            <button
              type="button"
              class="work-tab is-sing"
              :class="{ active: workKind === 'sing' }"
              @click="workKind = 'sing'"
            >唱歌演绎 (/sing)</button>
          </div>
        </div>

        <!-- 朗读通道 -->
        <template v-if="workKind === 'speak'">
          <div class="form-grid">
            <div class="control-group full-width">
              <label class="control-label">输出模式</label>
              <div class="mode-selector">
                <button
                  v-for="m in modes"
                  :key="m.value"
                  type="button"
                  class="mode-btn"
                  :class="{ active: voiceMode === m.value }"
                  @click="voiceMode = m.value"
                >{{ m.label }}</button>
              </div>
            </div>

            <div class="control-group" v-if="voiceMode === 'default' || legacyCloneVoices.length || legacyDesignVoices.length">
              <label class="control-label">{{ voiceMode === 'default' ? '预置音色' : '兼容注册音色（可选）' }}</label>
              <select v-model="selectedVoice" class="select-input">
                <option v-for="v in defaultSpeakVoices" :key="v.id" :value="v.id">{{ v.label }}</option>
              </select>
            </div>

            <div class="control-group" :class="{ 'full-width': !(voiceMode === 'default' || legacyCloneVoices.length || legacyDesignVoices.length) }">
              <label class="control-label">音频格式</label>
              <select v-model="audioFormat" class="select-input">
                <option v-for="f in FORMATS" :key="f" :value="f">{{ f.toUpperCase() }}</option>
              </select>
            </div>

            <div class="control-group full-width" v-if="voiceMode === 'default'">
              <label class="control-label">默认通道风格提示 (style_hint)</label>
              <textarea
                v-model="styleHint"
                rows="2"
                class="text-input"
                placeholder="自然语言描述说话画面与质感，如：温柔甜美，像深夜电台主播一样轻柔"
              ></textarea>
            </div>

            <div class="control-group full-width" v-if="voiceMode === 'design'">
              <label class="control-label">声音设计描述 (design_description)</label>
              <textarea
                v-model="designDescription"
                rows="3"
                class="text-input"
                placeholder="描述期望创造的声音音色与气质，如：20岁少女声线，清亮灵动略带颗粒感"
              ></textarea>
            </div>

            <template v-if="voiceMode === 'clone'">
              <div class="control-group full-width">
                <label class="control-label">
                  克隆参考音频
                  <em class="field-note" v-if="selectedCloneFilename">当前：{{ selectedCloneFilename }}</em>
                </label>
                <div class="inline-row">
                  <select v-model="cloneAudioPath" class="select-input" style="flex:1;min-width:180px;">
                    <option value="">— 使用注册音色或上传新音频 —</option>
                    <option v-for="f in cloneAudioFiles" :key="f.path" :value="f.path">
                      {{ f.filename }}{{ f.used_by ? '（' + f.used_by + '）' : '' }}
                    </option>
                  </select>
                  <label class="cmd-btn sm" :class="{ disabled: uploadingClone }" style="cursor:pointer;">
                    <span v-if="uploadingClone" class="spinner"></span>
                    <span v-else v-html="icon('upload')"></span>
                    上传 wav/mp3
                    <input type="file" accept=".wav,.mp3" style="display:none;" @change="onUploadCloneAudio" :disabled="uploadingClone">
                  </label>
                </div>
              </div>

              <div class="control-group full-width">
                <label class="control-label">克隆风格控制 (user 通道)</label>
                <textarea
                  v-model="cloneStylePrompt"
                  rows="2"
                  class="text-input"
                  placeholder="控制克隆说话风格，如：语调松弛自然，句尾轻轻带笑意"
                ></textarea>
              </div>

              <div class="control-group full-width">
                <label class="control-label">音频标签 (assistant 开头前置)</label>
                <input
                  type="text"
                  v-model="cloneAudioTags"
                  class="text-input"
                  placeholder="如：[轻笑] 或 温柔（将自动前置到播报文本开头）"
                >
              </div>
            </template>
          </div>
        </template>

        <!-- 唱歌演绎通道 -->
        <template v-else>
          <div class="form-grid">
            <div class="control-group">
              <label class="control-label">
                唱歌预置音色
                <em class="field-note">仅基础模型支持</em>
              </label>
              <select v-model="singVoice" class="select-input">
                <option v-for="v in BUILTIN_VOICES" :key="v.id" :value="v.id">{{ v.label }}</option>
              </select>
            </div>

            <div class="control-group">
              <label class="control-label">音频格式</label>
              <select v-model="audioFormat" class="select-input">
                <option v-for="f in FORMATS" :key="f" :value="f">{{ f.toUpperCase() }}</option>
              </select>
            </div>

            <div class="control-group full-width" v-if="singStylesList.length">
              <label class="control-label">快选唱歌风格组 (sing_styles)</label>
              <select v-model="singStyleGroup" class="select-input" @change="onSingGroupChange">
                <option value="">— 手动输入或使用档案演绎 —</option>
                <option v-for="g in singStylesList" :key="g.name" :value="g.name">
                  {{ g.name }}{{ g.voice ? ' · ' + g.voice : '' }}{{ g.style ? ' — ' + g.style : '' }}
                </option>
              </select>
            </div>

            <div class="control-group full-width">
              <label class="control-label">演唱风格 / 组名 (sing_style)</label>
              <textarea
                v-model="singStyle"
                rows="2"
                class="text-input"
                placeholder="填风格组名（如：小雪）或内联演唱描述（如：像哄睡一样轻柔哼唱，带轻微气声）"
              ></textarea>
            </div>
          </div>
          <div class="hint-text">
            唱歌演绎将强制走 <code>mimo-v2.5-tts</code> 预置音色并自动注入 <code>(唱歌)</code> 标签；全局歌词 LLM 润色当前为 <b>{{ singPolishEnabled ? '开启' : '关闭' }}</b>。
          </div>
        </template>
      </div>

      <!-- 全息结果试听坞 -->
      <div v-if="audioSrc" class="hud-panel audio-dock holo-reveal" style="--d:30ms">
        <div class="hp-head">
          <div class="hp-title"><span v-html="icon('circle-check')"></span> 合成结果试听坞</div>
          <div class="audio-dock-meta">
            <span>{{ synthSummaryLabel }}</span>
            <span>·</span>
            <span>{{ synthActualFormat }}</span>
            <span v-if="synthDuration">· {{ synthDuration }}</span>
            <a :href="audioSrc" :download="'mimo_tts.' + (synthActualFormat || 'wav').toLowerCase()" class="cmd-btn sm">下载</a>
          </div>
        </div>
        <audio ref="audioRef" :src="audioSrc" controls class="audio-player"></audio>
      </div>
    </div>

    <!-- 右栏：链路预览 + 预置灵感 + 声学参数 + 导演联动 -->
    <div class="synth-col">
      <!-- 实时合成链路预览 -->
      <div class="hud-panel holo-reveal" style="--d:70ms">
        <div class="hp-head">
          <div class="hp-title"><span v-html="icon('overview')"></span> 实时合成链路预览</div>
          <span class="badge" :class="workKind === 'sing' ? 'sing' : voiceMode">
            {{ workKind === 'sing' ? 'SING' : voiceMode.toUpperCase() }}
          </span>
        </div>
        <div class="pipeline-readout">
          <div class="pipeline-row"><span>MODEL //</span><b>{{ effectiveModelLabel }}</b></div>
          <div class="pipeline-row"><span>PROFILE //</span><b>{{ selectedProfile ? (selectedProfile.name || selectedProfile.id) : '自由手调' }}</b></div>
          <div class="pipeline-row"><span>VOICE //</span><b>{{ effectiveVoiceSummary }}</b></div>
          <div class="pipeline-row"><span>FORMAT //</span><b>{{ audioFormat.toUpperCase() }}</b></div>
          <div class="pipeline-row"><span>DIRECTOR //</span><b>{{ directorChannelStatus }}</b></div>
        </div>
        <button class="cmd-btn primary" style="width:100%;justify-content:center;" @click="synthesize" :disabled="synthesizing">
          <span v-if="synthesizing" class="spinner"></span>
          <span v-else v-html="icon('microphone')"></span>
          {{ synthesizing ? '正在请求 MiMO 合成…' : (workKind === 'sing' ? '开始唱歌合成' : '立即合成语音') }}
        </button>
      </div>

      <!-- 预置灵感（PRESETS 2x4 卡片） -->
      <div class="hud-panel holo-reveal" style="--d:100ms">
        <div class="hp-head">
          <div class="hp-title"><span v-html="icon('sparkles')"></span> 预置灵感</div>
          <span class="hint-text">一键填音色、参数与风格提示</span>
        </div>
        <div class="presets-grid">
          <button
            v-for="p in PRESETS"
            :key="p.name"
            type="button"
            class="preset-card"
            :class="{ active: activePreset === p.name && !selectedProfileId && workKind === 'speak' }"
            @click="applyPreset(p)"
          >
            <div class="preset-card-top">
              <span class="preset-card-name">{{ p.label }}</span>
              <span class="preset-card-voice">{{ p.voice }}</span>
            </div>
            <span class="preset-card-desc">{{ p.desc }}</span>
          </button>
        </div>
      </div>

      <!-- 声学参数调节 -->
      <div class="hud-panel holo-reveal" style="--d:120ms">
        <div class="hp-head">
          <div class="hp-title"><span v-html="icon('adjustments')"></span> 声学参数</div>
          <button type="button" class="btn-link" @click="showAdvanced = !showAdvanced">
            {{ showAdvanced ? '收起高级项 ▴' : '方言与音量 ▾' }}
          </button>
        </div>
        <div class="form-grid">
          <div class="control-group full-width">
            <label class="control-label">情感基调</label>
            <select v-model="emotion" class="select-input">
              <option value="auto">自动检测 (auto)</option>
              <option value="off">关闭情感 (off)</option>
              <option v-for="e in EMOTION_OPTIONS" :key="e.value" :value="e.value">{{ e.label }}</option>
            </select>
          </div>
          <div class="control-group">
            <label class="control-label">语速 <span class="slider-value">{{ speed.toFixed(1) }}</span></label>
            <input type="range" class="slider" v-model.number="speed" min="0.5" max="2.0" step="0.1">
          </div>
          <div class="control-group">
            <label class="control-label">音高 <span class="slider-value">{{ pitch >= 0 ? '+' : '' }}{{ pitch }}</span></label>
            <input type="range" class="slider" v-model.number="pitch" min="-12" max="12" step="1">
          </div>
        </div>
        <div class="toggles-row">
          <div class="toggle-item"><span>呼吸声</span><label class="toggle"><input type="checkbox" v-model="breathEnabled"><span class="toggle-slider"></span></label></div>
          <div class="toggle-item"><span>重音</span><label class="toggle"><input type="checkbox" v-model="stressEnabled"><span class="toggle-slider"></span></label></div>
          <div class="toggle-item"><span>笑声</span><label class="toggle"><input type="checkbox" v-model="laughterEnabled"><span class="toggle-slider"></span></label></div>
          <div class="toggle-item"><span>停顿</span><label class="toggle"><input type="checkbox" v-model="pauseEnabled"><span class="toggle-slider"></span></label></div>
          <div class="toggle-item"><span>LLM 润色</span><label class="toggle"><input type="checkbox" v-model="voicePolishEnabled"><span class="toggle-slider"></span></label></div>
          <div class="toggle-item" title="MiMO API stream=true；仅默认非唱歌模式生效">
            <span>API 流式</span>
            <label class="toggle"><input type="checkbox" v-model="apiStreamSynthesis" :disabled="workKind !== 'speak' || voiceMode !== 'default'"><span class="toggle-slider"></span></label>
          </div>
        </div>
        <div v-show="showAdvanced" class="sub-block">
          <div class="form-grid">
            <div class="control-group">
              <label class="control-label">方言口音</label>
              <input type="text" v-model="dialect" placeholder="如：粤语、四川话，留空无方言" class="text-input">
            </div>
            <div class="control-group">
              <label class="control-label">音量</label>
              <select v-model="volume" class="select-input">
                <option value="">默认</option>
                <option value="轻声">轻声</option>
                <option value="正常">正常</option>
                <option value="大声">大声</option>
              </select>
            </div>
          </div>
        </div>
      </div>

      <!-- 导演模式联动台（折叠） -->
      <div class="hud-panel holo-reveal" style="--d:140ms">
        <div class="hp-head">
          <div class="hp-title"><span v-html="icon('sparkles')"></span> 导演模式联动台</div>
          <div class="inline-row">
            <button v-if="directorEnabled && showDirector" type="button" class="btn-link" @click="refreshDirectorState" :disabled="directorBusy">刷新</button>
            <button type="button" class="btn-link" @click="showDirector = !showDirector">
              {{ showDirector ? '收起 ▴' : '展开调试 ▾' }}
            </button>
          </div>
        </div>
        <div class="hint-text">
          当前目标会话 <code>{{ directorUid || 'webui' }}</code> · {{ directorChannelStatus }}
        </div>

        <div v-show="showDirector" class="sub-block">
          <div v-if="!directorEnabled" class="hint-text">
            <strong>导演模式未启用</strong> — 请在「引擎配置 → 导演模式」中打开总开关后刷新。
          </div>
          <template v-else>
            <div class="form-grid">
              <div class="control-group">
                <label class="control-label">目标会话 UID</label>
                <input type="text" v-model="directorUid" placeholder="默认 webui" class="text-input">
                <select
                  v-if="knownSessionUids.length"
                  class="select-input"
                  style="font-size:11.5px;padding:5px 8px;"
                  @change="e => { if (e.target.value) directorUid = e.target.value; e.target.value = ''; }"
                >
                  <option value="">— 从已知会话快速带入 UID —</option>
                  <option v-for="suid in knownSessionUids" :key="suid" :value="suid">{{ suid }}</option>
                </select>
              </div>
              <div class="control-group">
                <label class="control-label">应用方式</label>
                <select v-model="directorApplyMode" class="select-input">
                  <option value="session">会话常驻 (sticky)</option>
                  <option value="once">仅下一次 (pending)</option>
                </select>
              </div>
              <div class="control-group">
                <label class="control-label">角色（优先）</label>
                <select v-model="directorCharPick" class="select-input" :disabled="!directorCharactersEnabled">
                  <option value="">— 不用角色，用内置场景 —</option>
                  <option v-for="c in directorCharacters" :key="c.id" :value="c.id">
                    {{ c.name }}{{ c.voice ? '（' + c.voice + '）' : '' }}
                  </option>
                </select>
              </div>
              <div class="control-group">
                <label class="control-label">内置场景</label>
                <select v-model="directorScenePick" class="select-input">
                  <option v-for="s in directorScenes" :key="s.name" :value="s.name">{{ s.name }}</option>
                </select>
              </div>
              <div class="control-group">
                <label class="control-label">场景档案（自定义库）</label>
                <select v-model="directorSceneProfilePick" class="select-input">
                  <option value="">— 不用场景档案 —</option>
                  <option v-for="sp in directorSceneProfiles" :key="sp.id" :value="sp.id">{{ sp.name }}{{ sp.enabled === false ? '（已停用）' : '' }}</option>
                </select>
              </div>
              <div class="control-group full-width">
                <label class="control-label">自定义描述（优先于角色、场景档案与内置场景）</label>
                <textarea v-model="directorCustom" placeholder="场景名，或「角色：… / 场景：… / 指导：…」" rows="2" class="text-input"></textarea>
              </div>
            </div>
            <div class="hint-text">
              <div v-if="directorState.sticky"><span class="dir-layer">常驻</span>{{ directorState.sticky.summary }}</div>
              <div v-if="directorState.pending" style="margin-top:3px;"><span class="dir-layer dir-layer-once">一次</span>{{ directorState.pending.summary }}</div>
              <div v-if="directorState.profileScene" style="margin-top:3px;">档案默认场景（兜底）：{{ directorState.profileScene.summary }}</div>
              <div v-if="!directorState.sticky && !directorState.pending && !directorState.profileScene">当前会话未激活导演层</div>
            </div>
            <div class="inline-row">
              <button type="button" class="cmd-btn sm primary" @click="applyDirector" :disabled="directorBusy">
                <span v-if="directorBusy" class="spinner"></span> 应用到会话
              </button>
              <button type="button" class="cmd-btn sm" @click="clearDirector('all')" :disabled="directorBusy">清除并恢复</button>
              <button type="button" class="cmd-btn sm ghost" @click="clearDirector('sticky')" :disabled="directorBusy || !directorState.sticky">清常驻</button>
              <button type="button" class="cmd-btn sm ghost" @click="clearDirector('pending')" :disabled="directorBusy || !directorState.pending">清一次</button>
            </div>
          </template>
        </div>
      </div>
    </div>
  </div>
</div>
`
};
