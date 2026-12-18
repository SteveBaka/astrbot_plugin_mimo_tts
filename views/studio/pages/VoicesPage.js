import { apiGet, apiPost } from '../core/bridge.js';
import { icon, planetSvg } from '../core/icons.js';
import {
  BUILTIN_VOICES,
  modeLabel,
  modeBadgeClass,
  profileCardBadges,
  profileSummaryText,
  profileSourceChip
} from '../core/constants.js';
import {
  audioPlayer,
  playProfilePreview,
  resolveProfilePreviewMode,
  stopPreviewAudio,
  fileToBase64,
  showError,
  showSuccess
} from '../core/utils.js';
import { studioStore } from '../core/store.js';

const { ref, reactive, computed, onMounted, onUnmounted } = window.Vue;

export const VoicesPage = {
  setup() {
    const profiles = ref([]);
    const profileLoading = ref(false);
    const editingProfileId = ref('');
    const profileDeleteId = ref('');
    const modeFilter = ref('all');
    const justSavedId = ref('');
    let savedTimer = null;

    const migration = ref({
      needed: false,
      clone_count: 0,
      design_count: 0,
      pool_only_count: 0,
      session_count: 0,
      items: []
    });
    const migrating = ref(false);
    const migrationExpanded = ref(false);

    const profileForm = reactive({
      id: '',
      name: '',
      style_hint: '',
      design_description: '',
      preview_text: '',
      voice: '',
      emotion: '',
      speed: '',
      pitch: '',
      clone_style_prompt: '',
      clone_audio_tags: '',
      clone_audio_path: '',
      clone_audio_filename: '',
      has_clone_audio: false,
      avatar: '',
      avatar_b64: '',
      avatar_filename: '',
      sing_style: '',
      tts_mode: '',
      source_persona_id: '',
      notes: '',
      modes: [],
      director_scene_id: '',
      director_scene_name: '',
      director_character: '',
      director_scene: '',
      director_guidance: '',
      director_style_words: ''
    });
    const sectionTab = ref('voices');
    const sceneProfiles = ref([]);
    const sceneLoading = ref(false);
    const editingSceneId = ref('');
    const sceneDeleteId = ref('');
    const sceneTemplatePick = ref('');
    const builtinScenes = ref([]);
    const legacyCharacters = ref({ total: 0, pending: 0 });
    const migratingChars = ref(false);
    const sceneForm = reactive({
      id: '',
      name: '',
      character: '',
      scene: '',
      guidance: '',
      style_words: '',
      notes: '',
      enabled: true
    });
    const sceneGenText = ref('');
    const sceneGenBusy = ref(false);
    const sceneGenProviderPick = ref('');
    const scenePending = reactive({});
    const profilePending = reactive({});
    const sceneGuidancePlaceholder = '如：整体偏轻、偏慢，像怕吵醒别人，句间留一点气口。\n- 语速与顿挫：慢，短句后稍停。\n- 气声与实声：半气声，尾音收回。\n- 咬字肌理：软、圆，不咬重音。';

    const personas = ref([]);
    const personaPick = ref('');
    const compiling = ref(false);
    const personaAssistOpen = ref(false);
    const providers = ref([]);
    const providerPick = ref('');
    const providerDefault = ref('');
    const providerFallback = ref('');
    const polishing = ref(false);

    const profileCloneFile = ref(null);
    const profileCloneBusy = ref(false);
    const profilePickPath = ref('');
    const profileAudioFiles = ref([]);
    const avatarBusy = ref(false);
    const profileAdvanced = ref(false);
    const freeformOpen = ref(false);
    const freeformText = ref('');
    const freeformBusy = ref(false);
    const profileLockMode = ref(false);
    const SPEAK_MODES = ['default', 'clone', 'design'];
    const previewMode = ref('default');

    const globalTtsMode = computed(() => {
      const raw = String((studioStore.config && studioStore.config.tts_output_mode) || 'default').trim();
      return SPEAK_MODES.includes(raw) ? raw : 'default';
    });

    const speakPreviewModes = computed(() => {
      const raw = Array.isArray(profileForm.modes)
        ? profileForm.modes.filter(m => SPEAK_MODES.includes(m))
        : [];
      return raw.length ? raw : SPEAK_MODES;
    });

    const effectivePreviewMode = computed(() => {
      if (profileLockMode.value && SPEAK_MODES.includes(profileForm.tts_mode)) {
        return profileForm.tts_mode;
      }
      const list = speakPreviewModes.value;
      if (list.includes(previewMode.value)) return previewMode.value;
      return resolveProfilePreviewMode(profileForm, '', globalTtsMode.value);
    });

    function syncPreviewMode(preferReset = false) {
      if (profileLockMode.value && SPEAK_MODES.includes(profileForm.tts_mode)) {
        previewMode.value = profileForm.tts_mode;
        return;
      }
      if (!preferReset && speakPreviewModes.value.includes(previewMode.value)) return;
      previewMode.value = resolveProfilePreviewMode(profileForm, '', globalTtsMode.value);
    }

    function selectPreviewMode(mode) {
      if (!SPEAK_MODES.includes(mode)) return;
      if (audioPlayer.playingKey === (profileForm.id || '__draft__')) {
        stopPreviewAudio();
      }
      previewMode.value = mode;
    }

    function previewDraftSpeak() {
      return playProfilePreview(profileForm, 'speak', {
        mode: effectivePreviewMode.value,
        globalMode: globalTtsMode.value
      });
    }

    const defaultProviderLabel = computed(() => {
      if (providerDefault.value) return `跟随插件配置（${providerDefault.value}）`;
      if (providerFallback.value) return `AstrBot 默认模型（${providerFallback.value}）`;
      return 'AstrBot 默认对话模型';
    });

    const filteredProfiles = computed(() => {
      const f = modeFilter.value;
      if (f === 'all') return profiles.value;
      return profiles.value.filter(p => {
        const modes = Array.isArray(p.modes) ? p.modes : [];
        return !modes.length || modes.includes(f);
      });
    });

    const migrationSummary = computed(() => {
      const m = migration.value || {};
      const parts = [];
      if (m.clone_count) parts.push(`${m.clone_count} 个旧克隆音色`);
      if (m.design_count) parts.push(`${m.design_count} 个旧设计音色`);
      if (m.pool_only_count) parts.push(`${m.pool_only_count} 条风格池记录`);
      if (m.session_count) parts.push(`${m.session_count} 个会话引用`);
      return parts.join('、');
    });

    const profileNeedsCloneAudio = computed(() =>
      profileForm.modes.includes('clone') || !!(profileForm.clone_audio_path || '').trim()
    );

    const lockModeOptions = computed(() =>
      profileForm.modes.length ? profileForm.modes.slice() : ['default', 'clone', 'design', 'sing']
    );

    const editingIsExisting = computed(() =>
      !!editingProfileId.value && editingProfileId.value !== '__new__'
    );

    function profileMetaLine(p) {
      const badges = profileCardBadges(p).map(m => m.toUpperCase()).join(' · ');
      const usage = Number(p.usage) || 0;
      return `${badges} · ${usage > 0 ? usage + ' 会话' : '未绑定'}`;
    }

    function isPlayingKey(key) {
      return audioPlayer.playingKey === key;
    }

    function isLoadingKey(key) {
      return audioPlayer.loadingKey === key;
    }

    async function loadProfiles() {
      profileLoading.value = true;
      const res = await apiGet('profiles');
      if (res) {
        profiles.value = res.profiles || [];
        studioStore.profiles = profiles.value;
        legacyCharacters.value = res.legacy_characters || { total: 0, pending: 0 };
      }
      profileLoading.value = false;
    }

    async function migrateCharacters() {
      if (migratingChars.value) return;
      migratingChars.value = true;
      try {
        const res = await apiPost('profiles/migrate-characters', {});
        if (!res || res.error) {
          showError((res && res.error) || '迁移角色库失败');
          return;
        }
        showSuccess(`已导入旧角色库：新增 ${res.created || 0} 个档案，跳过 ${res.skipped || 0} 个`);
        await loadProfiles();
      } finally {
        migratingChars.value = false;
      }
    }

    async function loadScenes() {
      sceneLoading.value = true;
      try {
        const [spRes, dirRes] = await Promise.all([
          apiGet('scene-profiles'),
          apiGet('director/scenes')
        ]);
        if (spRes) sceneProfiles.value = spRes.scene_profiles || [];
        if (dirRes) builtinScenes.value = dirRes.scenes || [];
      } finally {
        sceneLoading.value = false;
      }
    }

    function profileDirectorLabel(p) {
      if (!p) return '';
      const sid = String(p.director_scene_id || '').trim();
      if (sid) {
        const hit = sceneProfiles.value.find(s => s.id === sid);
        return hit ? (hit.name || hit.id) : ('场景档案 ' + sid);
      }
      const hasInline = String(p.director_character || '').trim()
        || String(p.director_scene || '').trim()
        || String(p.director_guidance || '').trim()
        || (Array.isArray(p.director_style_words) && p.director_style_words.length);
      if (!hasInline) return '';
      return p.director_scene_name || p.director_character || p.director_scene || '自定义导演场景';
    }

    function isBlankValue(value) {
      return value === undefined || value === null || String(value).trim() === '';
    }

    function pendingCount(pendingBag) {
      return Object.keys(pendingBag || {}).length;
    }

    function clearPending(pendingBag) {
      Object.keys(pendingBag || {}).forEach(key => { delete pendingBag[key]; });
    }

    function applyGeneratedFields(target, incoming, pendingBag) {
      let filled = 0;
      clearPending(pendingBag);
      Object.keys(incoming || {}).forEach(key => {
        const val = incoming[key];
        if (isBlankValue(val)) return;
        if (isBlankValue(target[key])) {
          target[key] = val;
          filled += 1;
        } else if (String(target[key]).trim() !== String(val).trim()) {
          pendingBag[key] = val;
        }
      });
      return { filled, pending: pendingCount(pendingBag) };
    }

    function applyPendingField(target, pendingBag, key) {
      if (pendingBag[key] === undefined) return;
      target[key] = pendingBag[key];
      delete pendingBag[key];
    }

    function dismissPendingField(pendingBag, key) {
      delete pendingBag[key];
    }

    function applyAllPending(target, pendingBag) {
      Object.keys(pendingBag || {}).forEach(key => {
        target[key] = pendingBag[key];
        delete pendingBag[key];
      });
    }

    function dismissAllPending(pendingBag) {
      clearPending(pendingBag);
    }

    function reportGeneratedResult(filled, pendingNum, label) {
      if (filled && pendingNum) {
        showSuccess(`已填入 ${filled} 个空${label}；${pendingNum} 个已填字段下方有 AI 建议待确认是否覆盖`);
      } else if (filled) {
        showSuccess(`已填入 ${filled} 个${label}，可微调后保存`);
      } else if (pendingNum) {
        showSuccess(`原内容已保留；${pendingNum} 个已填字段下方有 AI 建议待确认是否覆盖`);
      } else {
        showError('模型未返回可用字段');
      }
    }

    function sceneFieldsFromDraft(p) {
      const draft = p || {};
      return {
        name: draft.name,
        character: draft.character,
        scene: draft.scene,
        guidance: draft.guidance,
        style_words: Array.isArray(draft.style_words)
          ? draft.style_words.join('、')
          : draft.style_words
      };
    }

    async function generateSceneWithLlm() {
      const desc = (sceneGenText.value || '').trim();
      if (!desc) {
        showError('先描述你想要的场景，再点 AI 生成');
        return;
      }
      if (sceneGenBusy.value) return;
      sceneGenBusy.value = true;
      try {
        const res = await apiPost('scene-profiles/generate', {
          description: desc,
          provider_id: sceneGenProviderPick.value
        });
        if (!res || res.error) {
          showError((res && res.error) || 'AI 生成场景失败');
          return;
        }
        const result = applyGeneratedFields(
          sceneForm,
          sceneFieldsFromDraft(res.profile),
          scenePending
        );
        reportGeneratedResult(result.filled, result.pending, '字段');
      } finally {
        sceneGenBusy.value = false;
      }
    }

    function resetSceneForm() {
      Object.assign(sceneForm, {
        id: '', name: '', character: '', scene: '', guidance: '',
        style_words: '', notes: '', enabled: true
      });
      sceneTemplatePick.value = '';
      sceneDeleteId.value = '';
      sceneGenText.value = '';
      clearPending(scenePending);
    }

    function newSceneProfile() {
      resetSceneForm();
      editingSceneId.value = '__new__';
    }

    function startEditScene(s) {
      resetSceneForm();
      editingSceneId.value = s.id;
      Object.assign(sceneForm, {
        id: s.id || '',
        name: s.name || '',
        character: s.character || '',
        scene: s.scene || '',
        guidance: s.guidance || '',
        style_words: Array.isArray(s.style_words) ? s.style_words.join('、') : String(s.style_words || ''),
        notes: s.notes || '',
        enabled: s.enabled !== false
      });
    }

    function closeSceneEditor() {
      editingSceneId.value = '';
      resetSceneForm();
    }

    function applySceneTemplate() {
      const t = builtinScenes.value.find(x => x.name === sceneTemplatePick.value);
      if (!t) return;
      const result = applyGeneratedFields(sceneForm, {
        name: t.name,
        character: t.character,
        scene: t.scene,
        guidance: t.guidance,
        style_words: (t.style_words || []).join('、')
      }, scenePending);
      reportGeneratedResult(result.filled, result.pending, '模板字段');
    }

    async function saveSceneProfile() {
      const name = (sceneForm.name || '').trim();
      if (!name) {
        showError('先填写场景档案名称');
        return;
      }
      const payload = {
        id: (sceneForm.id || '').trim() || undefined,
        name,
        character: (sceneForm.character || '').trim(),
        scene: (sceneForm.scene || '').trim(),
        guidance: (sceneForm.guidance || '').trim(),
        style_words: (sceneForm.style_words || '').split(/[\s,，、/|]+/).map(s => s.trim()).filter(Boolean),
        notes: (sceneForm.notes || '').trim(),
        enabled: sceneForm.enabled !== false
      };
      const res = await apiPost('scene-profiles/save', { scene_profile: payload });
      if (!res || res.error) {
        showError((res && res.error) || '保存场景档案失败');
        return;
      }
      showSuccess('场景档案已保存');
      closeSceneEditor();
      await loadScenes();
    }

    async function deleteEditingScene() {
      const sid = (sceneForm.id || '').trim();
      if (!sid) return;
      if (sceneDeleteId.value !== sid) {
        sceneDeleteId.value = sid;
        return;
      }
      sceneDeleteId.value = '';
      const res = await apiPost('scene-profiles/delete', { scene_profile_id: sid });
      if (!res || res.error) {
        showError((res && res.error) || '删除场景档案失败');
        return;
      }
      showSuccess('已删除场景档案: ' + (sceneForm.name || sid));
      closeSceneEditor();
      await loadScenes();
    }

    async function loadMigration() {
      const res = await apiGet('profiles/migration');
      if (res) migration.value = res;
    }

    async function runMigration() {
      if (migrating.value) return;
      migrating.value = true;
      try {
        const res = await apiPost('profiles/migrate', {});
        if (!res || res.error) {
          showError((res && res.error) || '迁移失败');
          return;
        }
        const msg = `迁移完成：新增 ${res.created || 0} 个`
          + (res.merged ? `、合并 ${res.merged} 个` : '')
          + (res.sessions_updated ? `、更新 ${res.sessions_updated} 个会话` : '')
          + '，旧数据已归档备份';
        showSuccess(msg);
        await Promise.all([loadProfiles(), loadMigration(), loadAudioFiles()]);
      } finally {
        migrating.value = false;
      }
    }

    function markJustSaved(pid) {
      if (!pid) return;
      justSavedId.value = pid;
      if (savedTimer) clearTimeout(savedTimer);
      savedTimer = setTimeout(() => { justSavedId.value = ''; }, 1600);
    }

    function resetProfileForm() {
      Object.assign(profileForm, {
        id: '',
        name: '',
        style_hint: '',
        design_description: '',
        preview_text: '',
        voice: '',
        emotion: '',
        speed: '',
        pitch: '',
        clone_style_prompt: '',
        clone_audio_tags: '',
        clone_audio_path: '',
        clone_audio_filename: '',
        has_clone_audio: false,
        avatar: '',
        avatar_b64: '',
        avatar_filename: '',
        sing_style: '',
        tts_mode: '',
        source_persona_id: '',
        notes: '',
        modes: [],
        director_scene_id: '',
        director_scene_name: '',
        director_character: '',
        director_scene: '',
        director_guidance: '',
        director_style_words: ''
      });
      profileCloneFile.value = null;
      profileLockMode.value = false;
      profilePickPath.value = '';
      profileDeleteId.value = '';
      clearPending(profilePending);
    }

    function closeEditor() {
      editingProfileId.value = '';
      resetProfileForm();
    }

    function startEditProfile(p) {
      resetProfileForm();
      editingProfileId.value = p.id;
      personaAssistOpen.value = false;
      profileAdvanced.value = false;
      freeformOpen.value = false;
      profileLockMode.value = !!p.tts_mode;
      Object.assign(profileForm, {
        id: p.id || '',
        name: p.name || '',
        style_hint: p.style_hint || '',
        design_description: p.design_description || '',
        preview_text: p.preview_text || '',
        voice: p.voice || '',
        emotion: p.emotion || '',
        speed: p.speed && Number(p.speed) > 0 ? String(p.speed) : '',
        pitch: p.pitch === null || p.pitch === undefined ? '' : String(p.pitch),
        clone_style_prompt: p.clone_style_prompt || '',
        clone_audio_tags: p.clone_audio_tags || '',
        clone_audio_path: p.clone_audio_path || '',
        clone_audio_filename: p.clone_audio_filename || '',
        has_clone_audio: !!p.has_clone_audio,
        avatar: p.avatar || '',
        avatar_b64: p.avatar_b64 || '',
        avatar_filename: p.avatar_filename || '',
        sing_style: p.sing_style || '',
        tts_mode: p.tts_mode || '',
        source_persona_id: p.source_persona_id || '',
        notes: p.notes || '',
        modes: Array.isArray(p.modes) ? p.modes.slice() : [],
        director_scene_id: p.director_scene_id || '',
        director_scene_name: p.director_scene_name || '',
        director_character: p.director_character || '',
        director_scene: p.director_scene || '',
        director_guidance: p.director_guidance || '',
        director_style_words: Array.isArray(p.director_style_words)
          ? p.director_style_words.join('、')
          : String(p.director_style_words || '')
      });
      syncPreviewMode(true);
    }

    function newProfile() {
      resetProfileForm();
      editingProfileId.value = '__new__';
      personaAssistOpen.value = true;
      profileAdvanced.value = false;
      freeformOpen.value = false;
      freeformText.value = '';
      syncPreviewMode(true);
    }

    async function saveProfile() {
      const beforeIds = new Set(profiles.value.map(x => x.id));
      const speed = profileForm.speed === ''
        ? 0
        : Math.max(0.5, Math.min(2, Number(profileForm.speed) || 1));
      const pitch = profileForm.pitch === ''
        ? null
        : Math.max(-12, Math.min(12, Math.round(Number(profileForm.pitch) || 0)));

      const payload = {
        id: profileForm.id.trim() || undefined,
        name: profileForm.name.trim(),
        style_hint: profileForm.style_hint.trim(),
        design_description: profileForm.design_description.trim(),
        preview_text: profileForm.preview_text.trim(),
        voice: profileForm.voice.trim(),
        emotion: profileForm.emotion.trim(),
        speed,
        pitch,
        clone_style_prompt: profileForm.clone_style_prompt.trim(),
        clone_audio_tags: profileForm.clone_audio_tags.trim(),
        clone_audio_path: profileForm.clone_audio_path.trim(),
        avatar: profileForm.avatar.trim(),
        sing_style: profileForm.sing_style.trim(),
        tts_mode: profileLockMode.value ? profileForm.tts_mode.trim() : '',
        source_persona_id: profileForm.source_persona_id.trim(),
        notes: profileForm.notes.trim(),
        modes: profileForm.modes.slice(),
        director_scene_id: (profileForm.director_scene_id || '').trim(),
        director_scene_name: (profileForm.director_scene_name || '').trim(),
        director_character: (profileForm.director_character || '').trim(),
        director_scene: (profileForm.director_scene || '').trim(),
        director_guidance: (profileForm.director_guidance || '').trim(),
        director_style_words: (profileForm.director_style_words || '')
          .split(/[\s,，、/|]+/)
          .map(s => s.trim())
          .filter(Boolean)
      };

      const res = await apiPost('profiles/save', { profile: payload });
      if (!res || res.error) {
        showError((res && res.error) || '保存失败');
        return;
      }

      let savedId = payload.id || '';
      if (!savedId && Array.isArray(res.profiles)) {
        const added = res.profiles.find(x => x && x.id && !beforeIds.has(x.id));
        if (added) savedId = added.id;
      }
      showSuccess('风格档案已保存');
      closeEditor();
      await Promise.all([loadProfiles(), loadAudioFiles()]);
      markJustSaved(savedId);
    }

    async function deleteEditingProfile() {
      const pid = (profileForm.id || '').trim();
      if (!pid) return;
      if (profileDeleteId.value !== pid) {
        profileDeleteId.value = pid;
        return;
      }
      profileDeleteId.value = '';
      const res = await apiPost('profiles/delete', { profile_id: pid });
      if (!res || res.error) {
        showError((res && res.error) || '删除失败');
        return;
      }
      showSuccess('已删除档案: ' + (profileForm.name || pid));
      closeEditor();
      await Promise.all([loadProfiles(), loadAudioFiles()]);
    }

    async function onProfileAvatarChange(e) {
      const file = (e.target.files && e.target.files[0]) || null;
      if (!file || avatarBusy.value) return;
      avatarBusy.value = true;
      try {
        const b64 = await fileToBase64(file);
        const res = await apiPost('profiles/avatar', {
          profile_id: editingIsExisting.value ? profileForm.id : '',
          file_b64: b64,
          filename: file.name || 'avatar.png'
        });
        if (!res || res.error) {
          showError((res && res.error) || '头像上传失败');
          return;
        }
        profileForm.avatar = res.avatar_path || '';
        profileForm.avatar_b64 = res.avatar_b64 || '';
        profileForm.avatar_filename = res.avatar_filename || '';
        showSuccess('头像已更新');
        if (editingIsExisting.value) loadProfiles();
      } catch (err) {
        showError('图片读取失败：' + (err.message || err));
      } finally {
        avatarBusy.value = false;
        e.target.value = '';
      }
    }

    async function removeProfileAvatar() {
      if (avatarBusy.value) return;
      avatarBusy.value = true;
      try {
        const res = await apiPost('profiles/avatar', {
          profile_id: editingIsExisting.value ? profileForm.id : '',
          avatar_path: profileForm.avatar || '',
          remove: true
        });
        if (!res || res.error) {
          showError((res && res.error) || '头像移除失败');
          return;
        }
        profileForm.avatar = '';
        profileForm.avatar_b64 = '';
        profileForm.avatar_filename = '';
        showSuccess('头像已移除');
        if (editingIsExisting.value) loadProfiles();
      } finally {
        avatarBusy.value = false;
      }
    }

    async function loadAudioFiles() {
      const res = await apiGet('voices/clone-audio-files');
      if (res) profileAudioFiles.value = res.files || [];
    }

    function onProfileCloneFileChange(e) {
      profileCloneFile.value = (e.target.files && e.target.files[0]) || null;
    }

    async function submitProfileCloneAudio(body) {
      const res = await apiPost('profiles/clone-audio', Object.assign({
        profile_id: editingIsExisting.value ? profileForm.id : '',
        stem: profileForm.name || profileForm.id || ''
      }, body));
      if (!res || res.error) {
        showError((res && res.error) || '参考音频设置失败');
        return;
      }
      profileForm.clone_audio_path = res.audio_path || '';
      profileForm.clone_audio_filename = res.audio_filename || '';
      profileForm.has_clone_audio = true;
      if (!profileForm.modes.includes('clone')) toggleProfileMode('clone');
      profileCloneFile.value = null;
      profilePickPath.value = '';
      showSuccess('参考音频已绑定: ' + (res.audio_filename || ''));
      loadAudioFiles();
      if (editingIsExisting.value) loadProfiles();
    }

    async function uploadProfileCloneAudio() {
      const file = profileCloneFile.value;
      if (!file) {
        showError('先选择一个 mp3 / wav 文件');
        return;
      }
      if (profileCloneBusy.value) return;
      profileCloneBusy.value = true;
      try {
        const b64 = await fileToBase64(file);
        await submitProfileCloneAudio({ file_b64: b64, filename: file.name || 'audio.wav' });
      } catch (e) {
        showError('音频文件读取失败：' + (e.message || e));
      } finally {
        profileCloneBusy.value = false;
      }
    }

    async function bindProfileCloneFile() {
      const p = (profilePickPath.value || '').trim();
      if (!p) {
        showError('先选择一个已有音频文件');
        return;
      }
      if (profileCloneBusy.value) return;
      profileCloneBusy.value = true;
      try {
        await submitProfileCloneAudio({ audio_path: p });
      } finally {
        profileCloneBusy.value = false;
      }
    }

    function clearProfileCloneAudio() {
      profileForm.clone_audio_path = '';
      profileForm.clone_audio_filename = '';
      profileForm.has_clone_audio = false;
    }

    function toggleProfileMode(mode) {
      const idx = profileForm.modes.indexOf(mode);
      if (idx >= 0) profileForm.modes.splice(idx, 1);
      else profileForm.modes.push(mode);
      if (profileLockMode.value) {
        const opts = lockModeOptions.value;
        if (!opts.includes(profileForm.tts_mode)) {
          profileForm.tts_mode = opts[0] || '';
          if (!opts.length) profileLockMode.value = false;
        }
      }
      syncPreviewMode();
    }

    function onProfileLockChange() {
      if (!profileLockMode.value) {
        syncPreviewMode();
        return;
      }
      if (!lockModeOptions.value.includes(profileForm.tts_mode)) {
        profileForm.tts_mode = lockModeOptions.value[0];
      }
      syncPreviewMode(true);
    }

    async function loadPersonas() {
      const res = await apiGet('personas');
      if (res) personas.value = res.personas || [];
    }

    async function loadProviders() {
      const res = await apiGet('providers');
      if (res) {
        providers.value = res.providers || [];
        providerDefault.value = res.default || '';
        providerFallback.value = res.fallback_model || '';
        providerPick.value = res.default || '';
      }
    }

    async function compileFromPersona() {
      if (!personaPick.value) {
        showError('请先选择一个人格');
        return;
      }
      compiling.value = true;
      try {
        const res = await apiPost('personas/compile', {
          persona_id: personaPick.value,
          provider_id: providerPick.value
        });
        if (!res || res.error) {
          showError((res && res.error) || '编译失败');
        } else if (res.profile) {
          const p = res.profile;
          const modes = Array.isArray(profileForm.modes) ? profileForm.modes.slice() : [];
          if ((p.style_hint || '').trim()) {
            if (!modes.includes('default')) modes.push('default');
            if (!modes.includes('clone')) modes.push('clone');
          }
          if ((p.design_description || '').trim() && !modes.includes('design')) {
            modes.push('design');
          }
          const incoming = {
            name: p.name,
            style_hint: p.style_hint,
            design_description: p.design_description,
            preview_text: p.preview_text,
            voice: p.voice,
            emotion: p.emotion,
            speed: p.speed && Number(p.speed) > 0 ? String(p.speed) : '',
            pitch: p.pitch === null || p.pitch === undefined ? '' : String(p.pitch),
            clone_style_prompt: p.clone_style_prompt,
            director_character: p.director_character,
            director_scene: p.director_scene,
            director_guidance: p.director_guidance,
            director_style_words: Array.isArray(p.director_style_words)
              ? p.director_style_words.join('、')
              : p.director_style_words
          };
          profileForm.source_persona_id = p.source_persona_id || personaPick.value;
          profileForm.modes = modes;
          const result = applyGeneratedFields(profileForm, incoming, profilePending);
          if (profilePending.emotion || profilePending.speed || profilePending.pitch) {
            profileAdvanced.value = true;
          }
          syncPreviewMode(true);
          reportGeneratedResult(result.filled, result.pending, '字段');
        }
      } finally {
        compiling.value = false;
      }
    }

    async function polishProfileText() {
      const texts = {};
      ['style_hint', 'clone_style_prompt', 'design_description'].forEach(key => {
        const value = (profileForm[key] || '').trim();
        if (value) texts[key] = value;
      });
      if (!Object.keys(texts).length) {
        showError('先填写一段风格指令或音色描述，再点 AI 优化');
        return;
      }
      if (polishing.value) return;
      polishing.value = true;
      try {
        const res = await apiPost('personas/polish', {
          texts,
          persona_id: personaPick.value || profileForm.source_persona_id,
          provider_id: providerPick.value
        });
        if (!res || res.error) {
          showError((res && res.error) || '优化失败，原文已保留');
          return;
        }
        Object.keys(res.fields || {}).forEach(key => {
          const value = String(res.fields[key] || '').trim();
          if (value) profileForm[key] = value;
        });
        showSuccess('已优化，未保存；确认后点「保存档案」');
      } finally {
        polishing.value = false;
      }
    }

    function openFreeform() {
      freeformOpen.value = true;
      freeformText.value = freeformText.value || '';
    }

    async function applyFreeform() {
      const text = (freeformText.value || '').trim();
      if (!text) {
        showError('先粘贴一段描述');
        return;
      }
      if (freeformBusy.value) return;
      freeformBusy.value = true;
      try {
        const res = await apiPost('personas/compile', {
          raw_prompt: text,
          provider_id: providerPick.value
        });
        if (!res || res.error) {
          showError((res && res.error) || '解析失败，原文已保留，可手动填入');
          return;
        }
        const profile = res.profile || {};
        const incoming = {
          name: profile.name,
          style_hint: profile.style_hint,
          design_description: profile.design_description,
          preview_text: profile.preview_text,
          voice: profile.voice,
          emotion: profile.emotion,
          director_character: profile.director_character,
          director_scene: profile.director_scene,
          director_guidance: profile.director_guidance,
          director_style_words: Array.isArray(profile.director_style_words)
            ? profile.director_style_words.join('、')
            : profile.director_style_words
        };
        const result = applyGeneratedFields(profileForm, incoming, profilePending);
        freeformOpen.value = false;
        reportGeneratedResult(result.filled, result.pending, '字段');
      } finally {
        freeformBusy.value = false;
      }
    }

    function onKeydown(e) {
      if (e.key === 'Escape' && editingProfileId.value) closeEditor();
    }

    async function loadConfigMeta() {
      const res = await apiGet('config');
      if (res && res.config) {
        studioStore.config = res.config;
      }
    }

    onMounted(() => {
      loadConfigMeta();
      loadProfiles();
      loadScenes();
      loadMigration();
      loadPersonas();
      loadProviders();
      loadAudioFiles();
      window.addEventListener('keydown', onKeydown);
    });

    onUnmounted(() => {
      window.removeEventListener('keydown', onKeydown);
      if (savedTimer) clearTimeout(savedTimer);
    });

    return {
      BUILTIN_VOICES,
      icon,
      planetSvg,
      audioPlayer,
      profiles,
      filteredProfiles,
      profileLoading,
      editingProfileId,
      editingIsExisting,
      profileDeleteId,
      modeFilter,
      justSavedId,
      profileForm,
      modeLabel,
      modeBadgeClass,
      profileCardBadges,
      profileSummaryText,
      profileSourceChip,
      profileMetaLine,
      isPlayingKey,
      isLoadingKey,
      playProfilePreview,
      newProfile,
      startEditProfile,
      closeEditor,
      saveProfile,
      deleteEditingProfile,
      migration,
      migrating,
      migrationExpanded,
      migrationSummary,
      runMigration,
      personas,
      personaPick,
      compiling,
      personaAssistOpen,
      compileFromPersona,
      providers,
      providerPick,
      defaultProviderLabel,
      polishing,
      polishProfileText,
      profileNeedsCloneAudio,
      toggleProfileMode,
      profileLockMode,
      lockModeOptions,
      onProfileLockChange,
      globalTtsMode,
      speakPreviewModes,
      effectivePreviewMode,
      syncPreviewMode,
      selectPreviewMode,
      previewDraftSpeak,
      profileCloneFile,
      profileCloneBusy,
      profilePickPath,
      profileAudioFiles,
      onProfileCloneFileChange,
      uploadProfileCloneAudio,
      bindProfileCloneFile,
      clearProfileCloneAudio,
      avatarBusy,
      onProfileAvatarChange,
      removeProfileAvatar,
      profileAdvanced,
      freeformOpen,
      freeformText,
      freeformBusy,
      openFreeform,
      applyFreeform,
      sectionTab,
      sceneProfiles,
      sceneLoading,
      editingSceneId,
      sceneDeleteId,
      sceneTemplatePick,
      builtinScenes,
      legacyCharacters,
      migratingChars,
      sceneForm,
      migrateCharacters,
      profileDirectorLabel,
      newSceneProfile,
      startEditScene,
      closeSceneEditor,
      applySceneTemplate,
      saveSceneProfile,
      deleteEditingScene,
      sceneGenText,
      sceneGenBusy,
      sceneGenProviderPick,
      scenePending,
      profilePending,
      sceneGuidancePlaceholder,
      pendingCount,
      applyPendingField,
      dismissPendingField,
      applyAllPending,
      dismissAllPending,
      generateSceneWithLlm
    };
  },
  template: `
<div class="page-container voices-page">
  <div class="top-rail holo-reveal" style="--d:30ms">
    <div>
      <div class="sys-tag"><span>SYS.02 // VOICE ARCHIVE PLANETS</span></div>
      <div class="main-title">
        <span v-html="icon('planet')"></span> 音色与风格档案
        <span class="count-pill">{{ profiles.length }}</span>
      </div>
    </div>
    <div class="rail-actions">
      <button
        v-if="legacyCharacters.pending > 0"
        type="button"
        class="cmd-btn sm"
        :disabled="migratingChars"
        @click="migrateCharacters"
        title="把旧导演角色库条目导入为风格档案（原角色库保留）"
      >
        {{ migratingChars ? '导入中…' : '导入旧角色库 (' + legacyCharacters.pending + ')' }}
      </button>
      <button v-if="sectionTab === 'voices'" type="button" class="cmd-btn primary" @click="newProfile">
        <span v-html="icon('plus')"></span> 新建档案
      </button>
      <button v-else type="button" class="cmd-btn primary" @click="newSceneProfile">
        <span v-html="icon('plus')"></span> 新建场景档案
      </button>
    </div>
  </div>

  <div class="inline-row" style="margin: 2px 0 10px; gap: 8px;">
    <button type="button" class="filter-pill" :class="{ active: sectionTab === 'voices' }" @click="sectionTab = 'voices'">
      风格档案 ({{ profiles.length }})
    </button>
    <button type="button" class="filter-pill" :class="{ active: sectionTab === 'scenes' }" @click="sectionTab = 'scenes'">
      场景档案 ({{ sceneProfiles.length }})
    </button>
  </div>

  <div v-if="sectionTab === 'voices' && migration.needed" class="migration-banner">
    <div style="flex:1;min-width:260px;">
      <div class="migration-title">
        <span v-html="icon('alert-circle')"></span>
        <span>检测到旧版自定义音色数据，建议一键迁移为风格档案</span>
      </div>
      <p class="hint-text">
        发现 {{ migrationSummary }}。迁移后所有旧克隆/设计音色与风格配置将合并为新版「风格档案」，音频与头像原文件保持不动，旧注册表自动备份留档。
      </p>
      <div v-if="migrationExpanded && migration.items && migration.items.length" class="migration-items">
        <span v-for="item in migration.items" :key="item.type + ':' + item.id" class="migration-chip">
          <span class="badge" :class="item.type">{{ item.type === 'design' ? '设计' : '克隆' }}</span>
          <span>{{ item.name || item.id }}</span>
        </span>
      </div>
    </div>
    <div class="inline-row">
      <button type="button" class="cmd-btn sm primary" :disabled="migrating" @click="runMigration">
        {{ migrating ? '迁移中…' : '一键迁移为风格档案' }}
      </button>
      <button v-if="migration.items && migration.items.length" type="button" class="cmd-btn sm" @click="migrationExpanded = !migrationExpanded">
        {{ migrationExpanded ? '收起明细' : '查看明细 (' + migration.items.length + ')' }}
      </button>
    </div>
  </div>

  <div v-if="sectionTab === 'voices'" class="hud-panel holo-reveal" style="--d:80ms">
    <div class="hp-head">
      <div class="hp-title">
        <span v-html="icon('palette')"></span>
        <span>档案星系阵列</span>
      </div>
      <div class="filter-pills">
        <button type="button" class="filter-pill" :class="{ active: modeFilter === 'all' }" @click="modeFilter = 'all'">全部</button>
        <button type="button" class="filter-pill" :class="{ active: modeFilter === 'default' }" @click="modeFilter = 'default'">默认</button>
        <button type="button" class="filter-pill" :class="{ active: modeFilter === 'clone' }" @click="modeFilter = 'clone'">克隆</button>
        <button type="button" class="filter-pill" :class="{ active: modeFilter === 'design' }" @click="modeFilter = 'design'">设计</button>
        <button type="button" class="filter-pill" :class="{ active: modeFilter === 'sing' }" @click="modeFilter = 'sing'">唱歌</button>
      </div>
    </div>

    <p class="hint-text">
      档案是<strong>引用</strong>不是拷贝：同一档案可同时配好预置音色、克隆参考音频、设计描述与唱歌风格，多个会话共用、修改同步。优先级：单次请求 &gt; 档案 &gt; 会话字段 &gt; 全局配置。
    </p>

    <div v-if="profileLoading" class="loading-box"><span class="spinner"></span> 扫描档案星域中…</div>

    <div v-else-if="profiles.length === 0" class="profiles-empty-state">
      <img class="profiles-empty-logo" src="./logo.png" alt="MiMO TTS">
      <div style="font-size:15px;font-weight:700;">还没有风格档案</div>
      <p class="hint-text" style="max-width:460px;">
        在档案里统一绑定预置音色、克隆参考音频、设计描述与朗读风格，各会话可直接引用并同步更新。
        <template v-if="migration.needed"><br>检测到旧版自定义音色数据，也可以直接点上方「一键迁移为风格档案」导入。</template>
      </p>
      <button type="button" class="cmd-btn primary" @click="newProfile">
        <span v-html="icon('sparkles')"></span> 新建第一个档案（支持人格生成）
      </button>
    </div>

    <div v-else-if="filteredProfiles.length === 0" class="empty-hint">
      当前模式筛选下暂无风格档案
    </div>

    <div v-else class="profile-grid-box">
      <div class="profile-grid">
        <div
          v-for="p in filteredProfiles"
          :key="p.id"
          class="p-slot"
          style="cursor:pointer;"
          :class="{
            active: isPlayingKey(p.id) || isPlayingKey(p.id + ':sing'),
            editing: editingProfileId === p.id,
            'just-saved': justSavedId === p.id
          }"
          @click="startEditProfile(p)"
        >
          <div class="p-head">
            <div v-if="p.avatar_b64" class="p-avatar">
              <img :src="p.avatar_b64" alt="">
            </div>
            <div v-else v-html="planetSvg(p, 'vp')"></div>
            <div class="p-head-info">
              <div class="p-name" :title="p.name || p.id">{{ p.name || p.id }}</div>
              <div class="p-meta">{{ profileMetaLine(p) }}</div>
            </div>
            <span v-if="isPlayingKey(p.id) || isPlayingKey(p.id + ':sing')" class="p-playing">PLAYING</span>
          </div>

          <div class="profile-meta-badges">
            <span
              v-for="m in profileCardBadges(p)"
              :key="m"
              class="badge"
              :class="modeBadgeClass(m)"
            >{{ modeLabel(m) }}</span>
            <span v-if="p.clone_audio_path && p.has_clone_audio === false" class="badge warn">缺音频</span>
          </div>

          <div class="p-desc">{{ profileSummaryText(p) }}</div>
          <div v-if="profileDirectorLabel(p)" class="hint-text" style="margin-top:4px;">
            导演场景：{{ profileDirectorLabel(p) }}
          </div>

          <div class="p-foot">
            <span class="p-chip" :title="profileSourceChip(p)">{{ profileSourceChip(p) }}</span>
            <div class="p-foot-actions" @click.stop>
              <button
                type="button"
                class="p-play"
                :class="{ 'is-stop': isPlayingKey(p.id) }"
                :disabled="isLoadingKey(p.id)"
                @click="playProfilePreview(p, 'speak', { globalMode: globalTtsMode })"
              >
                <template v-if="isLoadingKey(p.id)">合成中</template>
                <template v-else-if="isPlayingKey(p.id)">■ 停止</template>
                <template v-else>▶ 试听</template>
              </button>
              <button
                v-if="(p.sing_style || '').trim() || (Array.isArray(p.modes) && p.modes.includes('sing'))"
                type="button"
                class="p-play"
                :class="{ 'is-stop': isPlayingKey(p.id + ':sing') }"
                :disabled="isLoadingKey(p.id + ':sing')"
                @click="playProfilePreview(p, 'sing')"
                title="试唱一句"
              >
                <template v-if="isLoadingKey(p.id + ':sing')">合成中</template>
                <template v-else-if="isPlayingKey(p.id + ':sing')">■ 停唱</template>
                <template v-else>♪ 试唱</template>
              </button>
              <button type="button" class="cmd-btn sm icon-only" @click="startEditProfile(p)" title="编辑档案">
                <span v-html="icon('edit')"></span>
              </button>
            </div>
          </div>

          <div v-if="isPlayingKey(p.id) || isPlayingKey(p.id + ':sing')" class="p-progress">
            <b :style="{ width: audioPlayer.progress + '%' }"></b>
          </div>
        </div>
      </div>
    </div>
  </div>

  <div v-if="sectionTab === 'scenes'" class="hud-panel holo-reveal" style="--d:80ms">
    <div class="hp-head">
      <div class="hp-title">
        <span v-html="icon('palette')"></span>
        <span>场景风格档案库</span>
        <span class="count-pill">{{ sceneProfiles.length }}</span>
      </div>
    </div>
    <p class="hint-text">
      场景档案是可复用的导演表演语境（角色 / 场景 / 指导 / 风格词），与音色档案解耦：同一个声音可以搭配多个场景。可被风格档案引用为默认导演场景，也可在会话导演区直接选用；会话的 /direct 设置优先于档案默认场景。
    </p>
    <div v-if="sceneLoading" class="loading-box"><span class="spinner"></span> 读取场景档案中…</div>
    <div v-else-if="sceneProfiles.length === 0" class="empty-hint">
      还没有自定义场景档案 — 点右上角「新建场景档案」，可从内置场景模板开始修改。
    </div>
    <div v-else class="profile-grid-box">
      <div class="profile-grid">
        <div v-for="s in sceneProfiles" :key="s.id" class="p-slot" style="cursor:pointer;" @click="startEditScene(s)">
          <div class="p-head">
            <div v-html="planetSvg(s, 'sp')"></div>
            <div class="p-head-info">
              <div class="p-name" :title="s.name || s.id">{{ s.name || s.id }}</div>
              <div class="p-meta">{{ s.enabled === false ? '已停用' : (Array.isArray(s.style_words) ? s.style_words.join(' · ') : '') }}</div>
            </div>
          </div>
          <div class="p-desc">{{ s.character || s.scene || s.guidance || '（无表演描述）' }}</div>
          <div class="p-foot">
            <span class="p-chip" :title="s.notes || s.id">{{ s.id }}</span>
            <div class="p-foot-actions" @click.stop>
              <button type="button" class="cmd-btn sm icon-only" @click="startEditScene(s)" title="编辑场景档案">
                <span v-html="icon('edit')"></span>
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <teleport to="body">
    <transition name="sheet">
      <div v-if="editingProfileId" class="profile-sheet-backdrop" @click.self="closeEditor">
        <div class="profile-sheet" role="dialog" aria-modal="true">
          <div class="profile-sheet-head">
            <div class="sheet-head-left">
              <div v-if="profileForm.avatar_b64" class="p-avatar">
                <img :src="profileForm.avatar_b64" alt="">
              </div>
              <div v-else v-html="planetSvg(profileForm, 'ed')"></div>
              <div>
                <div class="sheet-title-row">
                  <span class="sheet-title">{{ editingIsExisting ? (profileForm.name || profileForm.id) : '新建风格档案' }}</span>
                  <span v-if="profileForm.source_persona_id" class="badge default">源自人格 {{ profileForm.source_persona_id }}</span>
                  <span v-if="editingIsExisting" class="badge">{{ profileForm.id }}</span>
                </div>
                <div class="sheet-sub">修改并保存后，所有引用此档案的会话会自动同步</div>
              </div>
            </div>
            <button type="button" class="cmd-btn sm icon-only" @click="closeEditor" title="关闭 (Esc)">
              <span v-html="icon('x')"></span>
            </button>
          </div>

          <div class="profile-sheet-body">
            <div v-if="pendingCount(profilePending)" class="ai-pending-box">
              <div class="ai-pending-text">AI 生成未覆盖已填字段，请在对应字段下方确认是否覆盖（共 {{ pendingCount(profilePending) }} 项）。</div>
              <div class="ai-pending-actions">
                <button type="button" class="cmd-btn sm primary" @click="applyAllPending(profileForm, profilePending)">全部覆盖</button>
                <button type="button" class="cmd-btn sm ghost" @click="dismissAllPending(profilePending)">全部保留</button>
              </div>
            </div>
            <div class="sheet-persona-box">
              <div class="sheet-persona-head">
                <div class="sheet-persona-title">
                  <span v-html="icon('sparkles')"></span>
                  <span>人格助手 · 一键生成 / 模型选择</span>
                </div>
                <button type="button" class="cmd-btn sm" @click="personaAssistOpen = !personaAssistOpen">
                  {{ personaAssistOpen ? '收起' : '展开' }}
                </button>
              </div>
              <div v-if="personaAssistOpen" class="sheet-persona-body">
                <p class="hint-text" style="margin-bottom:10px;">
                  读取 AstrBot 人格 prompt 自动生成下方第 1~5 步草稿，保存后才会生效；运行时不读人格，不增加延迟。此处模型同时用于第 2 步「AI 优化」。
                </p>
                <div class="form-grid">
                  <div class="control-group">
                    <label class="control-label">人格</label>
                    <select v-model="personaPick" class="select-input">
                      <option value="">选择人格...</option>
                      <option v-for="p in personas" :key="p.persona_id" :value="p.persona_id">
                        {{ p.name }}（{{ p.prompt_length }} 字）
                      </option>
                    </select>
                  </div>
                  <div class="control-group">
                    <label class="control-label">生成 / 优化模型</label>
                    <select v-model="providerPick" class="select-input" :title="providerPick || defaultProviderLabel">
                      <option value="">{{ defaultProviderLabel }}</option>
                      <option v-for="p in providers" :key="p.id" :value="p.id">{{ p.id }}</option>
                    </select>
                  </div>
                </div>
                <div class="inline-row" style="margin-top:10px;">
                  <button type="button" class="cmd-btn sm primary" @click="compileFromPersona" :disabled="compiling || personas.length === 0">
                    {{ compiling ? '生成中…' : '从人格生成草稿并填入' }}
                  </button>
                  <span v-if="personas.length === 0" class="hint-text">未读到 AstrBot 人格，也可配合第 2 步 AI 优化或手动填写</span>
                </div>
              </div>
            </div>

            <div class="form-step">
              <div class="step-num">1</div>
              <div class="step-body">
                <div class="step-head">基础信息与头像</div>
                <div class="form-grid">
                  <div class="control-group">
                    <label class="control-label">档案名</label>
                    <input type="text" v-model="profileForm.name" class="text-input" placeholder="如：森林·软萌直率音">
                    <div v-if="profilePending.name" class="ai-pending-box">
                      <div class="ai-pending-text">已填内容已保留。AI 建议：{{ profilePending.name }}</div>
                      <div class="ai-pending-actions">
                        <button type="button" class="cmd-btn sm primary" @click="applyPendingField(profileForm, profilePending, 'name')">覆盖</button>
                        <button type="button" class="cmd-btn sm ghost" @click="dismissPendingField(profilePending, 'name')">保留原值</button>
                      </div>
                    </div>
                  </div>
                  <div class="control-group">
                    <label class="control-label">预置音色 <em class="field-note">默认模式使用，留空 = 跟随会话</em></label>
                    <select v-model="profileForm.voice" class="select-input">
                      <option value="">不绑定（跟随会话）</option>
                      <option v-for="v in BUILTIN_VOICES" :key="v.id" :value="v.id">{{ v.label }}</option>
                    </select>
                    <div v-if="profilePending.voice" class="ai-pending-box">
                      <div class="ai-pending-text">已填内容已保留。AI 建议：{{ profilePending.voice }}</div>
                      <div class="ai-pending-actions">
                        <button type="button" class="cmd-btn sm primary" @click="applyPendingField(profileForm, profilePending, 'voice')">覆盖</button>
                        <button type="button" class="cmd-btn sm ghost" @click="dismissPendingField(profilePending, 'voice')">保留原值</button>
                      </div>
                    </div>
                  </div>

                  <div class="control-group full-width">
                    <label class="control-label">对应 AstrBot 人格 <em class="field-note">可选，标识此档案关联的人格</em></label>
                    <select v-model="profileForm.source_persona_id" class="select-input">
                      <option value="">未配置</option>
                      <option
                        v-if="profileForm.source_persona_id && !personas.some(p => p.persona_id === profileForm.source_persona_id)"
                        :value="profileForm.source_persona_id"
                      >{{ profileForm.source_persona_id }}（原绑定）</option>
                      <option v-for="p in personas" :key="p.persona_id" :value="p.persona_id">{{ p.name || p.persona_id }}</option>
                    </select>
                  </div>

                  <div class="control-group full-width">
                    <label class="control-label">人物头像 <em class="field-note">可选，未上传时显示程序化小星球（png/jpg/webp ≤ 3MB）</em></label>
                    <div class="inline-row">
                      <label class="cmd-btn sm">
                        <span v-html="icon('upload')"></span>
                        <span>{{ avatarBusy ? '上传中…' : (profileForm.avatar_b64 ? '更换头像' : '上传头像') }}</span>
                        <input type="file" accept=".png,.jpg,.jpeg,.webp" @change="onProfileAvatarChange" :disabled="avatarBusy" style="display:none;">
                      </label>
                      <button v-if="profileForm.avatar_b64" type="button" class="cmd-btn sm danger" :disabled="avatarBusy" @click="removeProfileAvatar">移除头像</button>
                      <span class="hint-text">{{ profileForm.avatar_filename || '当前使用程序化星系星球' }}</span>
                    </div>
                  </div>

                  <div class="control-group full-width">
                    <label class="control-label">可用模式 <em class="field-note">不勾 = 不限制</em></label>
                    <div class="mode-chips">
                      <button type="button" class="mode-chip" :class="{ on: profileForm.modes.includes('default') }" @click="toggleProfileMode('default')">默认（预置音色）</button>
                      <button type="button" class="mode-chip" :class="{ on: profileForm.modes.includes('clone') }" @click="toggleProfileMode('clone')">克隆</button>
                      <button type="button" class="mode-chip" :class="{ on: profileForm.modes.includes('design') }" @click="toggleProfileMode('design')">设计</button>
                      <button type="button" class="mode-chip" :class="{ on: profileForm.modes.includes('sing') }" @click="toggleProfileMode('sing')">唱歌</button>
                    </div>
                    <label class="lock-row">
                      <input type="checkbox" v-model="profileLockMode" @change="onProfileLockChange">
                      <span>强制使用指定输出模式</span>
                      <select v-if="profileLockMode" v-model="profileForm.tts_mode" class="select-input lock-select" @change="syncPreviewMode(true)">
                        <option v-for="m in lockModeOptions" :key="m" :value="m">{{ modeLabel(m) }}</option>
                      </select>
                    </label>
                    <p class="hint-text">
                      可用模式决定此档案出现在哪些切换列表（/voiceclone、/voicedesign、会话页选档案）。不勾「强制」时，真实对话按各自会话模式执行（当前全局默认：<strong>{{ modeLabel(globalTtsMode) }}</strong>）；如需试听与对话始终走同一模式，请勾选「强制使用指定输出模式」。
                    </p>
                  </div>

                  <div v-if="profileNeedsCloneAudio" class="control-group full-width">
                    <label class="control-label">克隆参考音频 <em class="field-note">克隆模式直接读取本档案音频</em></label>
                    <div v-if="profileForm.clone_audio_path" class="clone-audio-current">
                      <span>当前文件：<strong>{{ profileForm.clone_audio_filename || profileForm.clone_audio_path }}</strong></span>
                      <span v-if="profileForm.has_clone_audio === false" class="badge warn">文件缺失</span>
                      <button type="button" class="cmd-btn sm ghost" style="margin-left:auto;" @click="clearProfileCloneAudio">清除</button>
                    </div>
                    <div class="inline-row">
                      <label class="cmd-btn sm">
                        <span v-html="icon('upload')"></span>
                        <span>选择本地音频</span>
                        <input type="file" accept=".mp3,.wav" @change="onProfileCloneFileChange" :disabled="profileCloneBusy" style="display:none;">
                      </label>
                      <button type="button" class="cmd-btn sm primary" :disabled="profileCloneBusy || !profileCloneFile" @click="uploadProfileCloneAudio">
                        {{ profileCloneBusy ? '处理中…' : '上传并绑定' }}
                      </button>
                      <span class="hint-text">{{ profileCloneFile ? profileCloneFile.name : '支持 mp3 / wav，≤ 20MB' }}</span>
                    </div>
                    <div v-if="profileAudioFiles.length" class="inline-row">
                      <select v-model="profilePickPath" class="select-input" style="flex:1;min-width:200px;">
                        <option value="">或选择服务器已有音频…</option>
                        <option v-for="f in profileAudioFiles" :key="f.path" :value="f.path">
                          {{ f.filename }}{{ f.used_by ? '（已用于 ' + f.used_by + '）' : '（未绑定）' }}
                        </option>
                      </select>
                      <button type="button" class="cmd-btn sm" :disabled="profileCloneBusy || !profilePickPath" @click="bindProfileCloneFile">选用此文件</button>
                    </div>
                  </div>

                  <div class="control-group full-width">
                    <label class="control-label">备注 <em class="field-note">只给自己看</em></label>
                    <input type="text" v-model="profileForm.notes" class="text-input" placeholder="这个档案适合什么场景">
                  </div>
                </div>
              </div>
            </div>

            <div class="form-step">
              <div class="step-num">2</div>
              <div class="step-body">
                <div class="step-head">
                  朗读风格 <span class="chan-tag">自然语言控制通道</span>
                  <div class="step-head-actions">
                    <button type="button" class="cmd-btn sm" @click="openFreeform">从描述填入</button>
                    <button type="button" class="cmd-btn sm" :disabled="polishing" @click="polishProfileText">
                      <span v-html="icon('sparkles')"></span> {{ polishing ? '优化中…' : 'AI 优化' }}
                    </button>
                  </div>
                </div>
                <p class="hint-text">三个字段按模式各自生效，互不干扰。AI 优化只改写已填文字，不新增音频标签。</p>
                <div v-if="freeformOpen" class="sub-block">
                  <textarea v-model="freeformText" rows="3" class="text-input" placeholder="粘贴一段描述或人格片段，例如：说话温柔、语速偏慢、句尾轻轻上扬，像深夜电台主播"></textarea>
                  <div class="inline-row">
                    <button type="button" class="cmd-btn sm primary" :disabled="freeformBusy" @click="applyFreeform">
                      {{ freeformBusy ? '解析中…' : '解析并填入' }}
                    </button>
                    <button type="button" class="cmd-btn sm ghost" @click="freeformOpen = false">取消</button>
                  </div>
                </div>
                <div class="control-group full-width">
                  <label class="control-label">风格指令 <em class="field-note">预置、克隆模式读取</em></label>
                  <textarea v-model="profileForm.style_hint" rows="3" class="text-input" placeholder="如：温柔治愈的年轻女声，语速偏慢，像深夜电台主播在耳边低语"></textarea>
                  <div v-if="profilePending.style_hint" class="ai-pending-box">
                    <div class="ai-pending-text">已填内容已保留。AI 建议：{{ profilePending.style_hint }}</div>
                    <div class="ai-pending-actions">
                      <button type="button" class="cmd-btn sm primary" @click="applyPendingField(profileForm, profilePending, 'style_hint')">覆盖</button>
                      <button type="button" class="cmd-btn sm ghost" @click="dismissPendingField(profilePending, 'style_hint')">保留原值</button>
                    </div>
                  </div>
                </div>
                <div class="control-group full-width">
                  <label class="control-label">音色描述 <em class="field-note">设计模式专用：年龄、性别、质感、口音</em></label>
                  <textarea v-model="profileForm.design_description" rows="2" class="text-input" placeholder="设计模式读取；留空 = 回退全局设计描述"></textarea>
                  <span class="hint-text">设计模式每次按描述即兴生成，不同文本或长短句会有轻微声线波动；若要求声线 100% 稳定一致，建议使用「默认（预置音色）」或「克隆」模式。</span>
                  <div v-if="profilePending.design_description" class="ai-pending-box">
                    <div class="ai-pending-text">已填内容已保留。AI 建议：{{ profilePending.design_description }}</div>
                    <div class="ai-pending-actions">
                      <button type="button" class="cmd-btn sm primary" @click="applyPendingField(profileForm, profilePending, 'design_description')">覆盖</button>
                      <button type="button" class="cmd-btn sm ghost" @click="dismissPendingField(profilePending, 'design_description')">保留原值</button>
                    </div>
                  </div>
                </div>
                <div class="control-group full-width">
                  <label class="control-label">克隆风格 <em class="field-note">克隆模式专用，留空回退「风格指令」</em></label>
                  <textarea v-model="profileForm.clone_style_prompt" rows="2" class="text-input" placeholder="克隆模式补充风格，可留空"></textarea>
                  <div v-if="profilePending.clone_style_prompt" class="ai-pending-box">
                    <div class="ai-pending-text">已填内容已保留。AI 建议：{{ profilePending.clone_style_prompt }}</div>
                    <div class="ai-pending-actions">
                      <button type="button" class="cmd-btn sm primary" @click="applyPendingField(profileForm, profilePending, 'clone_style_prompt')">覆盖</button>
                      <button type="button" class="cmd-btn sm ghost" @click="dismissPendingField(profilePending, 'clone_style_prompt')">保留原值</button>
                    </div>
                  </div>
                </div>
                <div v-if="profileNeedsCloneAudio" class="control-group full-width">
                  <label class="control-label">克隆音频标签 <em class="field-note">注入播报正文开头，留空不注入</em></label>
                  <input type="text" v-model="profileForm.clone_audio_tags" class="text-input" placeholder="如：(轻声 温柔) [轻笑]">
                </div>
              </div>
            </div>

            <div class="form-step">
              <div class="step-num">3</div>
              <div class="step-body">
                <div class="step-head">导演场景 <span class="chan-tag">可选 · 档案默认表演语境</span></div>
                <p class="hint-text">
                  导演模式开启时，default / 克隆 / 唱歌模式会在风格指令后追加此场景骨架；设计模式不注入。会话的 /direct 一次性或常驻设置优先于此。
                </p>
                <div class="form-grid">
                  <div class="control-group full-width">
                    <label class="control-label">引用场景档案 <em class="field-note">优先于下方自定义字段</em></label>
                    <select v-model="profileForm.director_scene_id" class="select-input">
                      <option value="">不使用场景档案（用下方自定义字段）</option>
                      <option
                        v-if="profileForm.director_scene_id && !sceneProfiles.some(s => s.id === profileForm.director_scene_id)"
                        :value="profileForm.director_scene_id"
                      >{{ profileForm.director_scene_id }}（场景档案已删除）</option>
                      <option v-for="s in sceneProfiles" :key="s.id" :value="s.id">{{ s.name || s.id }}</option>
                    </select>
                  </div>
                  <div class="control-group full-width">
                    <label class="control-label">角色身份 <em class="field-note">角色：…</em></label>
                    <input type="text" v-model="profileForm.director_character" class="text-input" placeholder="如：二十岁出头的邻家学姐，说话轻、尾音软">
                    <div v-if="profilePending.director_character" class="ai-pending-box">
                      <div class="ai-pending-text">已填内容已保留。AI 建议：{{ profilePending.director_character }}</div>
                      <div class="ai-pending-actions">
                        <button type="button" class="cmd-btn sm primary" @click="applyPendingField(profileForm, profilePending, 'director_character')">覆盖</button>
                        <button type="button" class="cmd-btn sm ghost" @click="dismissPendingField(profilePending, 'director_character')">保留原值</button>
                      </div>
                    </div>
                  </div>
                  <div class="control-group full-width">
                    <label class="control-label">场景 <em class="field-note">场景：…</em></label>
                    <input type="text" v-model="profileForm.director_scene" class="text-input" placeholder="如：深夜，窝在被窝里小声打电话">
                    <div v-if="profilePending.director_scene" class="ai-pending-box">
                      <div class="ai-pending-text">已填内容已保留。AI 建议：{{ profilePending.director_scene }}</div>
                      <div class="ai-pending-actions">
                        <button type="button" class="cmd-btn sm primary" @click="applyPendingField(profileForm, profilePending, 'director_scene')">覆盖</button>
                        <button type="button" class="cmd-btn sm ghost" @click="dismissPendingField(profilePending, 'director_scene')">保留原值</button>
                      </div>
                    </div>
                  </div>
                  <div class="control-group full-width">
                    <label class="control-label">表演指导 <em class="field-note">指导：…</em></label>
                    <textarea v-model="profileForm.director_guidance" rows="2" class="text-input" placeholder="语速、顿挫、气声与咬字要点，不写身体动作"></textarea>
                    <div v-if="profilePending.director_guidance" class="ai-pending-box">
                      <div class="ai-pending-text">已填内容已保留。AI 建议：{{ profilePending.director_guidance }}</div>
                      <div class="ai-pending-actions">
                        <button type="button" class="cmd-btn sm primary" @click="applyPendingField(profileForm, profilePending, 'director_guidance')">覆盖</button>
                        <button type="button" class="cmd-btn sm ghost" @click="dismissPendingField(profilePending, 'director_guidance')">保留原值</button>
                      </div>
                    </div>
                  </div>
                  <div class="control-group full-width">
                    <label class="control-label">风格词 <em class="field-note">逗号/顿号分隔，最多 8 个</em></label>
                    <input type="text" v-model="profileForm.director_style_words" class="text-input" placeholder="如：温柔、磁性、轻声">
                    <div v-if="profilePending.director_style_words" class="ai-pending-box">
                      <div class="ai-pending-text">已填内容已保留。AI 建议：{{ profilePending.director_style_words }}</div>
                      <div class="ai-pending-actions">
                        <button type="button" class="cmd-btn sm primary" @click="applyPendingField(profileForm, profilePending, 'director_style_words')">覆盖</button>
                        <button type="button" class="cmd-btn sm ghost" @click="dismissPendingField(profilePending, 'director_style_words')">保留原值</button>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <div class="form-step">
              <div class="step-num">4</div>
              <div class="step-body">
                <div class="step-head">唱歌演绎 <span class="chan-tag">唱歌模式读取</span></div>
                <div class="control-group full-width">
                  <textarea v-model="profileForm.sing_style" rows="2" class="text-input" placeholder="风格库组名，或直接写演唱描述（如：像哄睡一样轻柔地哼唱，带一点气声）；留空 = 跟随会话"></textarea>
                </div>
                <p class="hint-text">/sing -s 可直接用档案名演唱；唱歌仅预置音色，绑定克隆/设计音色时自动回退预置音色。</p>
              </div>
            </div>

            <div class="form-step">
              <div class="step-num">5</div>
              <div class="step-body">
                <div class="step-head">
                  参数微调 <span class="chan-tag">按需展开</span>
                  <button type="button" class="cmd-btn sm" style="margin-left:auto;" @click="profileAdvanced = !profileAdvanced">
                    {{ profileAdvanced ? '收起' : '展开' }}
                  </button>
                </div>
                <p v-if="!profileAdvanced" class="hint-text">
                  当前：情感 {{ profileForm.emotion || '跟随会话' }} · 语速 {{ profileForm.speed || '跟随会话' }} · 音高 {{ profileForm.pitch || '跟随会话' }}
                </p>
                <div v-if="profileAdvanced" class="form-grid-3">
                  <div class="control-group">
                    <label class="control-label">情感</label>
                    <input type="text" v-model="profileForm.emotion" class="text-input" placeholder="留空 = 跟随会话">
                    <div v-if="profilePending.emotion" class="ai-pending-box">
                      <div class="ai-pending-text">已填内容已保留。AI 建议：{{ profilePending.emotion }}</div>
                      <div class="ai-pending-actions">
                        <button type="button" class="cmd-btn sm primary" @click="applyPendingField(profileForm, profilePending, 'emotion')">覆盖</button>
                        <button type="button" class="cmd-btn sm ghost" @click="dismissPendingField(profilePending, 'emotion')">保留原值</button>
                      </div>
                    </div>
                  </div>
                  <div class="control-group">
                    <label class="control-label">语速 <em class="field-note">0.5~2</em></label>
                    <input type="number" step="0.05" min="0.5" max="2" v-model="profileForm.speed" class="text-input" placeholder="不覆盖">
                    <div v-if="profilePending.speed" class="ai-pending-box">
                      <div class="ai-pending-text">已填内容已保留。AI 建议：{{ profilePending.speed }}</div>
                      <div class="ai-pending-actions">
                        <button type="button" class="cmd-btn sm primary" @click="applyPendingField(profileForm, profilePending, 'speed')">覆盖</button>
                        <button type="button" class="cmd-btn sm ghost" @click="dismissPendingField(profilePending, 'speed')">保留原值</button>
                      </div>
                    </div>
                  </div>
                  <div class="control-group">
                    <label class="control-label">音高 <em class="field-note">-12~12</em></label>
                    <input type="number" step="1" min="-12" max="12" v-model="profileForm.pitch" class="text-input" placeholder="不覆盖">
                    <div v-if="profilePending.pitch" class="ai-pending-box">
                      <div class="ai-pending-text">已填内容已保留。AI 建议：{{ profilePending.pitch }}</div>
                      <div class="ai-pending-actions">
                        <button type="button" class="cmd-btn sm primary" @click="applyPendingField(profileForm, profilePending, 'pitch')">覆盖</button>
                        <button type="button" class="cmd-btn sm ghost" @click="dismissPendingField(profilePending, 'pitch')">保留原值</button>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <div class="form-step">
              <div class="step-num">6</div>
              <div class="step-body">
                <div class="step-head">试听文本 <span class="chan-tag">留空用默认自我介绍句</span></div>
                <div class="control-group full-width">
                  <textarea v-model="profileForm.preview_text" rows="2" class="text-input" placeholder="留空 = 「你好，我是档案名，很高兴认识你。」"></textarea>
                  <div v-if="profilePending.preview_text" class="ai-pending-box">
                    <div class="ai-pending-text">已填内容已保留。AI 建议：{{ profilePending.preview_text }}</div>
                    <div class="ai-pending-actions">
                      <button type="button" class="cmd-btn sm primary" @click="applyPendingField(profileForm, profilePending, 'preview_text')">覆盖</button>
                      <button type="button" class="cmd-btn sm ghost" @click="dismissPendingField(profilePending, 'preview_text')">保留原值</button>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div class="profile-sheet-foot">
            <div class="sheet-foot-left">
              <template v-if="editingIsExisting">
                <template v-if="profileDeleteId === profileForm.id">
                  <button type="button" class="cmd-btn sm danger" @click="deleteEditingProfile">确认删除档案</button>
                  <button type="button" class="cmd-btn sm ghost" @click="profileDeleteId = ''">取消</button>
                </template>
                <button v-else type="button" class="cmd-btn sm danger" @click="deleteEditingProfile">
                  <span v-html="icon('trash')"></span> 删除档案
                </button>
              </template>
            </div>
            <div class="sheet-foot-right">
              <div
                v-if="!(profileLockMode && ['default', 'clone', 'design'].includes(profileForm.tts_mode)) && speakPreviewModes.length > 1"
                class="preview-mode-pills"
                role="group"
                aria-label="试听输出模式"
              >
                <button
                  v-for="m in speakPreviewModes"
                  :key="m"
                  type="button"
                  class="preview-mode-pill"
                  :class="['is-' + m, { active: effectivePreviewMode === m }]"
                  :title="'以' + modeLabel(m) + '模式试听草稿'"
                  @click="selectPreviewMode(m)"
                >{{ modeLabel(m) }}</button>
              </div>
              <button
                type="button"
                class="cmd-btn sm preview-speak-btn"
                :class="[
                  'is-mode-' + effectivePreviewMode,
                  { playing: isPlayingKey(profileForm.id || '__draft__') }
                ]"
                :disabled="isLoadingKey(profileForm.id || '__draft__')"
                @click="previewDraftSpeak"
              >
                <template v-if="isLoadingKey(profileForm.id || '__draft__')">试听中…</template>
                <template v-else-if="isPlayingKey(profileForm.id || '__draft__')">■ 停止试听</template>
                <template v-else>▶ 试听 · {{ modeLabel(effectivePreviewMode) }}</template>
              </button>
              <button
                v-if="(profileForm.sing_style || '').trim() || profileForm.modes.includes('sing')"
                type="button"
                class="cmd-btn sm"
                :class="{ playing: isPlayingKey((profileForm.id || '__draft__') + ':sing') }"
                :disabled="isLoadingKey((profileForm.id || '__draft__') + ':sing')"
                @click="playProfilePreview(profileForm, 'sing')"
              >
                <template v-if="isLoadingKey((profileForm.id || '__draft__') + ':sing')">试唱中…</template>
                <template v-else-if="isPlayingKey((profileForm.id || '__draft__') + ':sing')">■ 停止试唱</template>
                <template v-else>♪ 试唱草稿</template>
              </button>
              <button type="button" class="cmd-btn sm ghost" @click="closeEditor">取消</button>
              <button type="button" class="cmd-btn primary" @click="saveProfile">
                <span v-html="icon('save')"></span> 保存档案
              </button>
            </div>
          </div>
        </div>
      </div>
    </transition>
  </teleport>

  <teleport to="body">
    <transition name="sheet">
      <div v-if="editingSceneId" class="profile-sheet-backdrop" @click.self="closeSceneEditor">
        <div class="profile-sheet" role="dialog" aria-modal="true">
          <div class="profile-sheet-head">
            <div class="sheet-head-left">
              <div v-html="planetSvg(sceneForm, 'sp')"></div>
              <div>
                <div class="sheet-title-row">
                  <span class="sheet-title">{{ editingSceneId !== '__new__' ? (sceneForm.name || sceneForm.id) : '新建场景档案' }}</span>
                  <span v-if="editingSceneId !== '__new__'" class="badge">{{ sceneForm.id }}</span>
                </div>
                <div class="sheet-sub">场景档案是导演模式的表演语境，可供多个风格档案或会话复用</div>
              </div>
            </div>
            <button type="button" class="cmd-btn sm icon-only" @click="closeSceneEditor" title="关闭 (Esc)">
              <span v-html="icon('x')"></span>
            </button>
          </div>

          <div class="profile-sheet-body">
            <div class="ai-pending-box" style="border-style:solid; border-color: var(--line-hi); background: rgba(92, 225, 230, 0.05); margin: 0 0 12px;">
              <label class="control-label" style="margin:0;">
                AI 生成场景
                <em class="field-note">描述想法，LLM 整理成角色 / 场景 / 指导；只填空白字段，已填内容会在字段下方提示是否覆盖</em>
              </label>
              <textarea
                v-model="sceneGenText"
                rows="2"
                class="text-input"
                placeholder="如：深夜和喜欢的人躲在被窝里小声打电话，有点困又舍不得挂，声音轻、慢，带一点鼻音和轻笑"
              ></textarea>
              <div class="inline-row">
                <select v-model="sceneGenProviderPick" class="select-input" style="flex:1;min-width:180px;" :title="sceneGenProviderPick || defaultProviderLabel">
                  <option value="">{{ defaultProviderLabel }}</option>
                  <option v-for="p in providers" :key="p.id" :value="p.id">{{ p.id }}</option>
                </select>
                <button type="button" class="cmd-btn sm primary" :disabled="sceneGenBusy" @click="generateSceneWithLlm">
                  <span v-if="sceneGenBusy" class="spinner"></span>{{ sceneGenBusy ? '生成中…' : 'AI 生成场景' }}
                </button>
              </div>
              <div v-if="pendingCount(scenePending)" class="ai-pending-actions">
                <span class="hint-text">已填字段有 {{ pendingCount(scenePending) }} 项 AI 建议待确认：</span>
                <button type="button" class="cmd-btn sm primary" @click="applyAllPending(sceneForm, scenePending)">全部覆盖</button>
                <button type="button" class="cmd-btn sm ghost" @click="dismissAllPending(scenePending)">全部保留</button>
              </div>
            </div>

            <div class="form-grid">
              <div class="control-group full-width">
                <label class="control-label">从内置场景模板开始 <em class="field-note">可选；同样只填空白字段，已填字段会在下方提示覆盖</em></label>
                <div class="inline-row">
                  <select v-model="sceneTemplatePick" class="select-input" style="flex:1;">
                    <option value="">选择内置场景…</option>
                    <option v-for="t in builtinScenes" :key="t.name" :value="t.name">{{ t.name }}</option>
                  </select>
                  <button type="button" class="cmd-btn sm" :disabled="!sceneTemplatePick" @click="applySceneTemplate">填入模板</button>
                </div>
              </div>
              <div class="control-group">
                <label class="control-label">场景档案名称 <em class="field-note">用于下拉与 /direct 匹配</em></label>
                <input type="text" v-model="sceneForm.name" class="text-input" placeholder="如：深夜电话聊天（简短好认）">
                <div v-if="scenePending.name" class="ai-pending-box">
                  <div class="ai-pending-text">已填内容已保留。AI 建议：{{ scenePending.name }}</div>
                  <div class="ai-pending-actions">
                    <button type="button" class="cmd-btn sm primary" @click="applyPendingField(sceneForm, scenePending, 'name')">覆盖</button>
                    <button type="button" class="cmd-btn sm ghost" @click="dismissPendingField(scenePending, 'name')">保留原值</button>
                  </div>
                </div>
              </div>
              <div class="control-group">
                <label class="control-label">状态</label>
                <label class="lock-row">
                  <input type="checkbox" v-model="sceneForm.enabled">
                  <span>启用（可在下拉中选用）</span>
                </label>
              </div>
              <div class="control-group full-width">
                <label class="control-label">角色身份 <em class="field-note">写「谁在说 + 什么语气身份」</em></label>
                <input
                  type="text"
                  v-model="sceneForm.character"
                  class="text-input"
                  placeholder="如：窝在被窝里跟喜欢的人打电话的二十岁女生，声音轻、尾音软，带点困意"
                >
                <div v-if="scenePending.character" class="ai-pending-box">
                  <div class="ai-pending-text">已填内容已保留。AI 建议：{{ scenePending.character }}</div>
                  <div class="ai-pending-actions">
                    <button type="button" class="cmd-btn sm primary" @click="applyPendingField(sceneForm, scenePending, 'character')">覆盖</button>
                    <button type="button" class="cmd-btn sm ghost" @click="dismissPendingField(scenePending, 'character')">保留原值</button>
                  </div>
                </div>
              </div>
              <div class="control-group full-width">
                <label class="control-label">场景 <em class="field-note">写「在哪里 + 什么氛围」</em></label>
                <input
                  type="text"
                  v-model="sceneForm.scene"
                  class="text-input"
                  placeholder="如：深夜卧室，关着灯，手机贴着耳边，周围很安静"
                >
                <div v-if="scenePending.scene" class="ai-pending-box">
                  <div class="ai-pending-text">已填内容已保留。AI 建议：{{ scenePending.scene }}</div>
                  <div class="ai-pending-actions">
                    <button type="button" class="cmd-btn sm primary" @click="applyPendingField(sceneForm, scenePending, 'scene')">覆盖</button>
                    <button type="button" class="cmd-btn sm ghost" @click="dismissPendingField(scenePending, 'scene')">保留原值</button>
                  </div>
                </div>
              </div>
              <div class="control-group full-width">
                <label class="control-label">表演指导 <em class="field-note">写朗读感觉，不写身体动作、不用 [标签]</em></label>
                <textarea
                  v-model="sceneForm.guidance"
                  rows="3"
                  class="text-input"
                  :placeholder="sceneGuidancePlaceholder"
                ></textarea>
                <span class="hint-text">建议格式：先总述整体感觉，再分「语速与顿挫 / 气声与实声 / 咬字肌理」三点。</span>
                <div v-if="scenePending.guidance" class="ai-pending-box">
                  <div class="ai-pending-text">已填内容已保留。AI 建议：{{ scenePending.guidance }}</div>
                  <div class="ai-pending-actions">
                    <button type="button" class="cmd-btn sm primary" @click="applyPendingField(sceneForm, scenePending, 'guidance')">覆盖</button>
                    <button type="button" class="cmd-btn sm ghost" @click="dismissPendingField(scenePending, 'guidance')">保留原值</button>
                  </div>
                </div>
              </div>
              <div class="control-group full-width">
                <label class="control-label">风格词 <em class="field-note">2~4 个，顿号或逗号分隔</em></label>
                <input
                  type="text"
                  v-model="sceneForm.style_words"
                  class="text-input"
                  placeholder="如：温柔、磁性、轻声（2~4 个风格词）"
                >
                <div v-if="scenePending.style_words" class="ai-pending-box">
                  <div class="ai-pending-text">已填内容已保留。AI 建议：{{ scenePending.style_words }}</div>
                  <div class="ai-pending-actions">
                    <button type="button" class="cmd-btn sm primary" @click="applyPendingField(sceneForm, scenePending, 'style_words')">覆盖</button>
                    <button type="button" class="cmd-btn sm ghost" @click="dismissPendingField(scenePending, 'style_words')">保留原值</button>
                  </div>
                </div>
              </div>
              <div class="control-group full-width">
                <label class="control-label">备注 <em class="field-note">只给自己看</em></label>
                <input type="text" v-model="sceneForm.notes" class="text-input" placeholder="如：适合 22:00 后 / 深夜私聊">
              </div>
            </div>
          </div>

          <div class="profile-sheet-foot">
            <div class="sheet-foot-left">
              <template v-if="editingSceneId !== '__new__'">
                <template v-if="sceneDeleteId === sceneForm.id">
                  <button type="button" class="cmd-btn sm danger" @click="deleteEditingScene">确认删除场景</button>
                  <button type="button" class="cmd-btn sm ghost" @click="sceneDeleteId = ''">取消</button>
                </template>
                <button v-else type="button" class="cmd-btn sm danger" @click="deleteEditingScene">
                  <span v-html="icon('trash')"></span> 删除场景
                </button>
              </template>
            </div>
            <div class="sheet-foot-right">
              <button type="button" class="cmd-btn sm ghost" @click="closeSceneEditor">取消</button>
              <button type="button" class="cmd-btn primary" @click="saveSceneProfile">
                <span v-html="icon('save')"></span> 保存场景
              </button>
            </div>
          </div>
        </div>
      </div>
    </transition>
  </teleport>
</div>
`
};
