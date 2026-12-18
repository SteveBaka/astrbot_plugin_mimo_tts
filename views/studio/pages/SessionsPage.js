import { apiGet, apiPost, plainClone } from '../core/bridge.js';
import {
  BUILTIN_VOICES,
  EMOTION_OPTIONS,
  FORMATS
} from '../core/constants.js';
import { icon } from '../core/icons.js';
import { studioStore } from '../core/store.js';
import { showError, showSuccess } from '../core/utils.js';

const { ref, reactive, computed, onMounted, nextTick } = window.Vue;

function parseDirectorPkg(raw) {
  if (!raw || typeof raw !== 'string') return null;
  const text = raw.trim();
  if (!text || text.length <= 2) return null;
  try {
    const d = JSON.parse(text);
    if (!d || typeof d !== 'object') return null;
    const sceneName = String(d.scene_name || '');
    const characterId = String(d.character_id || '');
    const character = String(d.character || '');
    const guidance = String(d.guidance || '');
    const scene = String(d.scene || '');
    if (!sceneName && !characterId && !character && !guidance && !scene) return null;
    const tail = (character || guidance || scene).slice(0, 40);
    let summary = sceneName;
    if (tail) summary = summary ? `${summary} / ${tail}` : tail;
    return {
      scene_name: sceneName,
      character_id: characterId,
      summary: summary || '（空）'
    };
  } catch (_) {
    return null;
  }
}

function directorLayerLabel(raw) {
  const pkg = parseDirectorPkg(raw);
  if (!pkg) return '';
  return pkg.scene_name || pkg.character_id || pkg.summary || '已设置';
}

function directorInfo(settings) {
  const s = settings || {};
  const snap = s.director_snapshot;
  const stickyLabel = directorLayerLabel(s.director_sticky);
  const pendingLabel = directorLayerLabel(s.director_pending);
  return {
    sticky: !!stickyLabel,
    pending: !!pendingLabel,
    stickyLabel,
    pendingLabel,
    snapshotVoice: snap && snap.voice ? snap.voice : '',
    snapshotMode: snap && snap.tts_mode ? snap.tts_mode : ''
  };
}

function detectChannelBadge(uid, umo) {
  const u = String(uid || '').trim();
  const m = String(umo || '').trim();
  if (u === 'webui') return { label: 'WEBUI', cls: 'ch-webui' };
  if (u.startsWith('group:') || m.includes('GroupMessage')) {
    return { label: '群聊', cls: 'ch-group' };
  }
  if (u.startsWith('session:') || u.startsWith('conversation:') || m.includes('FriendMessage')) {
    return { label: '私聊', cls: '' };
  }
  if (u.startsWith('user:')) return { label: '用户', cls: '' };
  return { label: '会话', cls: '' };
}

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

export const SessionsPage = {
  setup() {
    const sessions = ref({});
    const loading = ref(false);
    const editingUid = ref('');
    const confirmAction = ref({ uid: '', type: '' });
    const searchQuery = ref('');
    const filterTab = ref('all'); // all | bound | unbound | director | muted
    const showVocalTuning = ref(false);

    const editForm = reactive({
      profile_id: '',
      tts_mode: 'default',
      format: '',
      voice: 'mimo_default',
      emotion: '',
      sing_style: '',
      style_hint: '',
      speed: 1.0,
      pitch: 0,
      tts_enabled: true,
      text_enabled: null,
      text_async: null,
      enable_segmentation: null,
      enable_voice_polish: null,
      breath: false,
      stress: false,
      laughter: false,
      pause: false,
      dialect: '',
      volume: ''
    });

    const profiles = ref([]);
    const personas = ref([]);
    const globalConfig = ref({});
    const singStylesList = ref([]);

    const directorMeta = ref({
      enabled: false,
      charactersEnabled: false,
      scenes: [],
      characters: [],
      sceneProfiles: []
    });
    const dirForm = reactive({
      charPick: '',
      scenePick: '',
      sceneProfilePick: '',
      customText: '',
      applyMode: 'session',
      busy: false
    });
    const editDirector = ref({ sticky: null, pending: null, snapVoice: '', snapMode: '', profileScene: '' });

    function getScrollEl() {
      return (
        document.querySelector('.main-content') ||
        document.scrollingElement ||
        document.documentElement
      );
    }

    function captureScroll() {
      const el = getScrollEl();
      return el ? el.scrollTop : 0;
    }

    function restoreScroll(y) {
      nextTick(() => {
        const el = getScrollEl();
        if (el) el.scrollTop = y;
      });
    }

    function syncStoreSessions() {
      studioStore.sessions = plainClone(sessions.value || {});
    }

    function mergeSessionsMap(nextMap) {
      const next = nextMap || {};
      const merged = {};
      Object.keys(sessions.value || {}).forEach(k => {
        if (next[k]) merged[k] = next[k];
      });
      Object.keys(next).forEach(k => {
        if (!(k in merged)) merged[k] = next[k];
      });
      sessions.value = merged;
      syncStoreSessions();
    }

    function patchOneSession(uid, nextData) {
      if (!nextData) {
        if (sessions.value[uid]) delete sessions.value[uid];
        syncStoreSessions();
        return;
      }
      if (sessions.value[uid]) {
        sessions.value[uid].settings = nextData.settings || {};
        sessions.value[uid].format = nextData.format || '';
        sessions.value[uid].effective_format = nextData.effective_format || nextData.format || 'wav';
        sessions.value[uid].umo = nextData.umo || '';
      } else {
        sessions.value[uid] = nextData;
      }
      syncStoreSessions();
    }

    function profileDirectorSummary(p) {
      if (!p) return '';
      const sid = String(p.director_scene_id || '').trim();
      if (sid) {
        const hit = (directorMeta.value.sceneProfiles || []).find(s => s.id === sid);
        return hit ? (hit.name || hit.id) : ('场景档案 ' + sid);
      }
      const hasInline = String(p.director_character || '').trim()
        || String(p.director_scene || '').trim()
        || String(p.director_guidance || '').trim()
        || (Array.isArray(p.director_style_words) && p.director_style_words.length);
      if (!hasInline) return '';
      return p.director_scene_name || p.director_character || p.director_scene || '自定义导演场景';
    }

    function fillDirectorFromSettings(settings) {
      const s = settings || {};
      const snap = s.director_snapshot;
      const prof = profileById(s.profile_id);
      editDirector.value = {
        sticky: parseDirectorPkg(s.director_sticky),
        pending: parseDirectorPkg(s.director_pending),
        snapVoice: snap && snap.voice ? snap.voice : '',
        snapMode: snap && snap.tts_mode ? snap.tts_mode : '',
        profileScene: profileDirectorSummary(prof)
      };
    }

    async function loadDirectorAssets() {
      const res = await apiGet('director/scenes');
      if (res) {
        const chars = (res.characters || []).slice().sort((a, b) =>
          String(a.name || a.id || '').localeCompare(String(b.name || b.id || ''), 'zh-Hans-CN')
        );
        directorMeta.value = {
          enabled: !!res.enabled,
          charactersEnabled: !!res.characters_enabled,
          scenes: res.scenes || [],
          characters: chars,
          sceneProfiles: res.scene_profiles || []
        };
        if (!dirForm.scenePick && directorMeta.value.scenes.length) {
          dirForm.scenePick = directorMeta.value.scenes[0].name;
        }
      }
    }

    async function loadSessions(opts) {
      const silent = !!(opts && opts.silent);
      const y = captureScroll();
      if (!silent) loading.value = true;
      try {
        const res = await apiGet('sessions');
        if (res && res.sessions) {
          mergeSessionsMap(res.sessions);
        } else if (!silent && res === null) {
          showError('会话列表加载失败');
        }
      } finally {
        if (!silent) loading.value = false;
        if (silent) restoreScroll(y);
      }
    }

    async function pullOneSession(uid) {
      const res = await apiGet('sessions');
      if (!res || !res.sessions) return false;
      patchOneSession(uid, res.sessions[uid]);
      return true;
    }

    async function refreshEditFromSessions(uid) {
      const y = captureScroll();
      await pullOneSession(uid);
      if (editingUid.value !== uid) {
        restoreScroll(y);
        return;
      }
      const data = sessions.value[uid];
      if (data) {
        const settings = data.settings || {};
        editForm.voice = settings.voice || 'mimo_default';
        editForm.tts_mode = settings.tts_mode || 'default';
        fillDirectorFromSettings(settings);
      }
      restoreScroll(y);
    }

    async function refreshDirectorSection(uid) {
      dirForm.busy = true;
      try {
        await loadDirectorAssets();
        await refreshEditFromSessions(uid);
        showSuccess('导演状态已刷新');
      } finally {
        dirForm.busy = false;
      }
    }

    async function loadProfiles() {
      const res = await apiGet('profiles');
      if (res) {
        profiles.value = res.profiles || [];
        studioStore.profiles = profiles.value.slice();
      }
    }

    async function loadPersonas() {
      const res = await apiGet('personas');
      if (res && Array.isArray(res.personas)) {
        personas.value = res.personas;
      }
    }

    async function loadGlobalConfig() {
      const res = await apiGet('config');
      if (res && res.config) {
        globalConfig.value = res.config;
        singStylesList.value = parseSingStylesList(res.config.sing_styles);
      }
    }

    function profileById(id) {
      const pid = String(id || '').trim();
      if (!pid) return null;
      return (profiles.value || []).find(x => x && x.id === pid) || null;
    }

    function profileName(id) {
      if (!id) return '未绑定';
      const hit = profileById(id);
      return hit ? (hit.name || hit.id) : `${id}（已删除）`;
    }

    function effectiveSessionVoice(s) {
      const prof = profileById(s && s.profile_id);
      if (prof && (prof.voice || '').trim()) return prof.voice.trim();
      return (s && s.voice) || 'mimo_default';
    }

    function effectiveSessionMode(s) {
      const prof = profileById(s && s.profile_id);
      if (prof && (prof.tts_mode || '').trim()) return prof.tts_mode.trim();
      return (s && s.tts_mode) || globalConfig.value.tts_output_mode || 'default';
    }

    function triLabel(val, globalBool) {
      if (val === null || val === undefined) {
        return `跟随(${globalBool ? '开' : '关'})`;
      }
      return val ? '开' : '关';
    }

    function triClass(val, globalBool) {
      const effective = (val === null || val === undefined) ? !!globalBool : !!val;
      return effective ? 'on' : 'off';
    }

    function formatDisplay(data) {
      if (!data) return 'WAV';
      if (data.format) return String(data.format).toUpperCase();
      const eff = data.effective_format || globalConfig.value.audio_format || 'wav';
      return `跟随(${String(eff).toUpperCase()})`;
    }

    function startEdit(uid) {
      confirmAction.value = { uid: '', type: '' };
      if (editingUid.value === uid) {
        cancelEdit();
        return;
      }
      editingUid.value = uid;
      const s = sessions.value[uid];
      if (s) {
        const settings = s.settings || {};
        editForm.profile_id = settings.profile_id || '';
        editForm.tts_mode = settings.tts_mode || 'default';
        editForm.format = s.format || '';
        editForm.voice = settings.voice || 'mimo_default';
        editForm.emotion = settings.emotion || '';
        editForm.sing_style = settings.sing_style || '';
        editForm.style_hint = settings.style_hint || '';
        editForm.speed = Number(settings.speed ?? 1.0);
        editForm.pitch = Number(settings.pitch ?? 0);
        editForm.tts_enabled = settings.tts_enabled !== false;
        editForm.text_enabled = settings.text_enabled === undefined ? null : settings.text_enabled;
        editForm.text_async = settings.text_async === undefined ? null : settings.text_async;
        editForm.enable_segmentation = settings.enable_segmentation === undefined ? null : settings.enable_segmentation;
        editForm.enable_voice_polish = settings.enable_voice_polish === undefined ? null : settings.enable_voice_polish;
        editForm.breath = !!settings.breath;
        editForm.stress = !!settings.stress;
        editForm.laughter = !!settings.laughter;
        editForm.pause = !!settings.pause;
        editForm.dialect = settings.dialect || '';
        editForm.volume = settings.volume || '';
        showVocalTuning.value = !!(
          settings.breath ||
          settings.stress ||
          settings.laughter ||
          settings.pause ||
          settings.dialect ||
          settings.volume
        );
        fillDirectorFromSettings(settings);
      }
      dirForm.customText = '';
      dirForm.sceneProfilePick = '';
      loadDirectorAssets();
    }

    function cancelEdit() {
      editingUid.value = '';
      dirForm.customText = '';
      dirForm.sceneProfilePick = '';
    }

    async function applySessionDirector(uid) {
      if (!directorMeta.value.enabled) {
        showError('导演模式未启用，请先在引擎配置中打开');
        return;
      }
      const body = { uid, mode: dirForm.applyMode };
      const custom = dirForm.customText.trim();
      if (custom) {
        body.text = custom;
      } else if (dirForm.charPick) {
        body.character_id = dirForm.charPick;
      } else if (dirForm.sceneProfilePick) {
        body.scene_profile_id = dirForm.sceneProfilePick;
      } else if (dirForm.scenePick) {
        body.text = dirForm.scenePick;
      } else {
        showError('请选择场景档案、角色、内置场景，或填写自定义描述');
        return;
      }
      dirForm.busy = true;
      try {
        const res = await apiPost('director/apply', body);
        if (!res) {
          showError('应用失败：接口无响应，请查看日志');
        } else if (res.error) {
          showError(res.error);
        } else {
          const layerLabel = body.mode === 'once' ? '一次性' : '常驻';
          showSuccess(`已设置本会话${layerLabel}导演配置`);
          dirForm.customText = '';
          await refreshEditFromSessions(uid);
        }
      } finally {
        dirForm.busy = false;
      }
    }

    async function saveCustomAsSceneProfile(uid) {
      const text = (dirForm.customText || '').trim();
      if (!text) {
        showError('请先填写自定义描述 / 三维稿');
        return;
      }
      dirForm.busy = true;
      try {
        const res = await apiPost('scene-profiles/from-text', { text, uid });
        if (!res || res.error) {
          showError((res && res.error) || '保存场景档案失败');
          return;
        }
        const savedName = res.scene_profile && res.scene_profile.name
          ? res.scene_profile.name
          : '';
        showSuccess('已保存为场景档案' + (savedName ? '：' + savedName : ''));
        await loadDirectorAssets();
        if (res.scene_profile && res.scene_profile.id) {
          dirForm.sceneProfilePick = res.scene_profile.id;
          dirForm.customText = '';
          dirForm.charPick = '';
        }
      } finally {
        dirForm.busy = false;
      }
    }

    async function clearSessionDirector(uid, layer) {
      if (!directorMeta.value.enabled) {
        showError('导演模式未启用，请先在引擎配置中打开');
        return;
      }
      dirForm.busy = true;
      try {
        const res = await apiPost('director/clear', { uid, layer: layer || 'all' });
        if (!res) {
          showError('清除失败：接口无响应，请查看日志');
        } else if (res.error) {
          showError(res.error);
        } else {
          const target = layer || 'all';
          if (target === 'sticky') showSuccess('已清除常驻配置');
          else if (target === 'pending') showSuccess('已清除一次性配置');
          else if (res.restored) showSuccess('已清除导演配置，并恢复进入前音色/模式');
          else showSuccess('已清除导演配置（常驻 + 一次性）');
          await refreshEditFromSessions(uid);
        }
      } finally {
        dirForm.busy = false;
      }
    }

    async function saveSession(uid) {
      dirForm.busy = true;
      try {
        const payload = {
          uid,
          format: editForm.format,
          settings: {
            profile_id: editForm.profile_id,
            tts_mode: editForm.tts_mode,
            voice: editForm.voice,
            emotion: editForm.emotion,
            sing_style: editForm.sing_style,
            style_hint: editForm.style_hint,
            speed: Number(editForm.speed),
            pitch: Number(editForm.pitch),
            tts_enabled: editForm.tts_enabled,
            text_enabled: editForm.text_enabled,
            text_async: editForm.text_async,
            enable_segmentation: editForm.enable_segmentation,
            enable_voice_polish: editForm.enable_voice_polish,
            breath: editForm.breath,
            stress: editForm.stress,
            laughter: editForm.laughter,
            pause: editForm.pause,
            dialect: editForm.dialect.trim(),
            volume: editForm.volume
          }
        };
        const res = await apiPost('sessions/update', payload);
        if (!res) {
          showError('保存失败：接口无响应，请查看日志');
        } else if (res.error) {
          showError(res.error);
        } else {
          showSuccess('会话配置已保存');
          const y = captureScroll();
          await pullOneSession(uid);
          restoreScroll(y);
        }
      } finally {
        dirForm.busy = false;
      }
    }

    function askConfirm(uid, type) {
      confirmAction.value = { uid, type };
    }

    function cancelConfirm() {
      confirmAction.value = { uid: '', type: '' };
    }

    async function resetSession(uid) {
      confirmAction.value = { uid: '', type: '' };
      const res = await apiPost('sessions/reset', { uid });
      if (!res) {
        showError('重置失败：接口无响应');
      } else if (res.error) {
        showError(res.error);
      } else {
        showSuccess('会话已重置为默认');
        const y = captureScroll();
        if (editingUid.value === uid) cancelEdit();
        await pullOneSession(uid);
        restoreScroll(y);
      }
    }

    async function deleteSession(uid) {
      confirmAction.value = { uid: '', type: '' };
      const res = await apiPost('sessions/delete', { uid });
      if (!res) {
        showError('删除失败：接口无响应');
      } else if (res.error) {
        showError(res.error);
      } else {
        showSuccess('会话已删除');
        if (editingUid.value === uid) cancelEdit();
        delete sessions.value[uid];
        syncStoreSessions();
      }
    }

    function formatMode(mode) {
      if (mode === 'design') return '设计';
      if (mode === 'clone') return '克隆';
      return '默认';
    }

    const directorSummaries = computed(() => {
      const map = {};
      const src = sessions.value || {};
      Object.keys(src).forEach(uid => {
        map[uid] = directorInfo(src[uid] && src[uid].settings);
      });
      return map;
    });

    const filterCounts = computed(() => {
      const entries = Object.entries(sessions.value || {});
      let bound = 0;
      let unbound = 0;
      let director = 0;
      let muted = 0;
      entries.forEach(([uid, data]) => {
        const s = (data && data.settings) || {};
        if (s.profile_id) bound += 1;
        else unbound += 1;
        const d = directorSummaries.value[uid];
        if (d && (d.sticky || d.pending)) director += 1;
        if (s.tts_enabled === false) muted += 1;
      });
      return { all: entries.length, bound, unbound, director, muted };
    });

    const filteredSessions = computed(() => {
      const q = searchQuery.value.trim().toLowerCase();
      const tab = filterTab.value;
      const entries = Object.entries(sessions.value || {});
      return entries.filter(([uid, data]) => {
        const s = (data && data.settings) || {};
        if (tab === 'bound' && !s.profile_id) return false;
        if (tab === 'unbound' && s.profile_id) return false;
        if (tab === 'muted' && s.tts_enabled !== false) return false;
        if (tab === 'director') {
          const d = directorSummaries.value[uid];
          if (!d || (!d.sticky && !d.pending)) return false;
        }
        if (!q) return true;
        const umo = (data.umo || '').toLowerCase();
        const pname = profileName(s.profile_id).toLowerCase();
        return uid.toLowerCase().includes(q) || umo.includes(q) || pname.includes(q);
      });
    });

    const sessionCount = computed(() => Object.keys(sessions.value || {}).length);
    const globalMode = computed(() => globalConfig.value.tts_output_mode || '');
    const globalFormatLabel = computed(() => String(globalConfig.value.audio_format || 'wav').toUpperCase());
    const effectiveMode = computed(() => editForm.tts_mode || globalMode.value || 'default');

    const visibleProfiles = computed(() => {
      const mode = effectiveMode.value;
      return profiles.value.filter(p => {
        if (p.id === editForm.profile_id) return true;
        const modes = Array.isArray(p.modes) ? p.modes : [];
        return modes.length === 0 || modes.indexOf(mode) >= 0;
      });
    });

    const hiddenProfileCount = computed(() => profiles.value.length - visibleProfiles.value.length);

    const activeEditProfile = computed(() => profileById(editForm.profile_id));

    function isOverriddenByProfile(field) {
      const prof = activeEditProfile.value;
      if (!prof) return false;
      if (field === 'speed') return !!(prof.speed && Number(prof.speed) > 0);
      if (field === 'pitch') return prof.pitch !== null && prof.pitch !== undefined && prof.pitch !== '';
      return String(prof[field] || '').trim() !== '';
    }

    const editVoiceOptions = computed(() => {
      const list = BUILTIN_VOICES.slice();
      const cur = String(editForm.voice || '').trim();
      if (cur && !list.find(v => v.id === cur)) {
        list.push({ id: cur, label: `${cur}（自定义/旧音色）` });
      }
      return list;
    });

    const selectedProfilePersona = computed(() => {
      const pid = (editForm.profile_id || '').trim();
      if (!pid) return '未配置';
      const prof = profileById(pid);
      const personaId = prof && prof.source_persona_id ? String(prof.source_persona_id).trim() : '';
      if (!personaId) return '未配置';
      const hit = (personas.value || []).find(p => p && p.persona_id === personaId);
      return (hit && hit.name) ? hit.name : personaId;
    });

    const vocalTuningSummary = computed(() => {
      const tags = [];
      if (editForm.breath) tags.push('呼吸');
      if (editForm.stress) tags.push('重音');
      if (editForm.laughter) tags.push('笑声');
      if (editForm.pause) tags.push('停顿');
      if (editForm.dialect) tags.push(editForm.dialect);
      if (editForm.volume && editForm.volume !== '正常') tags.push(editForm.volume);
      return tags.length ? tags.join(' · ') : '全默认';
    });

    const triControls = computed(() => {
      const cfg = globalConfig.value || {};
      return [
        {
          key: 'text_enabled',
          title: 'TTS 时文字同步输出',
          globalVal: cfg.send_text_with_tts !== false
        },
        {
          key: 'text_async',
          title: '文字异步发送',
          globalVal: !!cfg.send_text_async
        },
        {
          key: 'enable_segmentation',
          title: '启用文本分段',
          globalVal: !!cfg.enable_segmentation
        },
        {
          key: 'enable_voice_polish',
          title: '启用 LLM 润色',
          globalVal: !!cfg.enable_voice_polish
        }
      ];
    });

    onMounted(() => {
      loadSessions();
      loadDirectorAssets();
      loadProfiles();
      loadPersonas();
      loadGlobalConfig();
    });

    return {
      sessions,
      loading,
      editingUid,
      confirmAction,
      editForm,
      searchQuery,
      filterTab,
      filterCounts,
      filteredSessions,
      sessionCount,
      showVocalTuning,
      vocalTuningSummary,
      FORMATS,
      EMOTION_OPTIONS,
      singStylesList,
      globalConfig,
      globalFormatLabel,
      directorMeta,
      dirForm,
      editDirector,
      directorSummaries,
      visibleProfiles,
      hiddenProfileCount,
      effectiveMode,
      activeEditProfile,
      editVoiceOptions,
      selectedProfilePersona,
      triControls,
      icon,
      loadSessions,
      startEdit,
      cancelEdit,
      saveSession,
      askConfirm,
      cancelConfirm,
      resetSession,
      deleteSession,
      formatMode,
      profileName,
      effectiveSessionVoice,
      effectiveSessionMode,
      triLabel,
      triClass,
      formatDisplay,
      detectChannelBadge,
      isOverriddenByProfile,
      applySessionDirector,
      saveCustomAsSceneProfile,
      clearSessionDirector,
      refreshDirectorSection
    };
  },
  template: `
<div class="page-container sessions-page">
  <div class="top-rail holo-reveal" style="--d:30ms">
    <div>
      <div class="sys-tag">
        <span>SYS.04 // SESSION ROUTING</span>
        <span class="sys-status">{{ sessionCount }} CHANNELS</span>
      </div>
      <div class="main-title"><span v-html="icon('messages')"></span> 会话绑定</div>
    </div>
    <div class="rail-actions">
      <button type="button" class="cmd-btn sm mono" @click="loadSessions" :disabled="loading">
        <span v-html="icon('refresh')"></span> 刷新
      </button>
    </div>
  </div>

  <!-- 筛选胶囊与搜索栏 -->
  <div class="hud-panel holo-reveal" style="--d:45ms">
    <div class="sessions-toolbar-filters">
      <div class="filter-pills">
        <button type="button" class="filter-pill" :class="{ active: filterTab === 'all' }" @click="filterTab = 'all'">
          全部 ({{ filterCounts.all }})
        </button>
        <button type="button" class="filter-pill" :class="{ active: filterTab === 'bound' }" @click="filterTab = 'bound'">
          已绑档案 ({{ filterCounts.bound }})
        </button>
        <button type="button" class="filter-pill" :class="{ active: filterTab === 'unbound' }" @click="filterTab = 'unbound'">
          未绑档案 ({{ filterCounts.unbound }})
        </button>
        <button type="button" class="filter-pill" :class="{ active: filterTab === 'director' }" @click="filterTab = 'director'">
          导演激活 ({{ filterCounts.director }})
        </button>
        <button type="button" class="filter-pill" :class="{ active: filterTab === 'muted' }" @click="filterTab = 'muted'">
          自动TTS已关 ({{ filterCounts.muted }})
        </button>
      </div>
      <div class="inline-row" style="min-width:220px;flex:0 1 280px;">
        <input
          v-model="searchQuery"
          type="text"
          class="text-input"
          style="padding:6px 10px;font-size:12px;"
          placeholder="搜索 UID / UMO / 档案名…"
        >
      </div>
    </div>
  </div>

  <div v-if="loading" class="loading-box"><span class="spinner"></span> 正在同步会话路由…</div>

  <div v-else-if="filteredSessions.length === 0" class="hud-panel">
    <div class="empty-hint">暂无{{ searchQuery || filterTab !== 'all' ? '匹配的' : '' }}会话数据</div>
  </div>

  <div v-else class="sessions-list">
    <div
      v-for="[uid, data] in filteredSessions"
      :key="uid"
      class="hud-panel session-card holo-reveal"
      :class="{
        'is-editing': editingUid === uid,
        'is-muted-tts': data.settings && data.settings.tts_enabled === false
      }"
      style="--d:60ms"
    >
      <div class="session-header-top">
        <div class="session-id-block">
          <div class="session-id-row">
            <span class="channel-pill" :class="detectChannelBadge(uid, data.umo).cls">
              {{ detectChannelBadge(uid, data.umo).label }}
            </span>
            <span class="session-uid">{{ uid }}</span>
            <span v-if="data.settings && data.settings.tts_enabled === false" class="badge warn">TTS 已静默</span>
          </div>
          <div v-if="data.umo" class="session-umo">{{ data.umo }}</div>
        </div>

        <div class="inline-row">
          <template v-if="confirmAction.uid === uid && confirmAction.type === 'reset'">
            <button type="button" class="cmd-btn sm primary" @click="resetSession(uid)">确认重置</button>
            <button type="button" class="cmd-btn sm ghost" @click="cancelConfirm">取消</button>
          </template>
          <template v-else-if="confirmAction.uid === uid && confirmAction.type === 'delete'">
            <button type="button" class="cmd-btn sm danger" @click="deleteSession(uid)">确认删除</button>
            <button type="button" class="cmd-btn sm ghost" @click="cancelConfirm">取消</button>
          </template>
          <template v-else>
            <button type="button" class="cmd-btn sm" :class="{ primary: editingUid === uid }" @click="startEdit(uid)">
              <span v-html="icon('edit')"></span> {{ editingUid === uid ? '收起配置' : '配置会话' }}
            </button>
            <button type="button" class="cmd-btn sm ghost" @click="askConfirm(uid, 'reset')" title="重置会话">
              <span v-html="icon('reset')"></span>
            </button>
            <button type="button" class="cmd-btn sm danger" @click="askConfirm(uid, 'delete')" title="删除会话">
              <span v-html="icon('trash')"></span>
            </button>
          </template>
        </div>
      </div>

      <!-- 折叠态：完整对齐 /ttsconfig 输出矩阵 -->
      <template v-if="editingUid !== uid">
        <div class="session-route-strip">
          <span class="route-tag">音色人格: <b>{{ profileName(data.settings && data.settings.profile_id) }}</b></span>
          <span class="route-sep">/</span>
          <span class="route-tag">输出模式: <b>{{ formatMode(effectiveSessionMode(data.settings)) }}</b></span>
          <span class="route-sep">/</span>
          <span class="route-tag">音色: <b>{{ effectiveSessionVoice(data.settings) }}</b></span>
          <span class="route-sep">/</span>
          <span class="route-tag">格式: <b>{{ formatDisplay(data) }}</b></span>
        </div>

        <div class="ttsconfig-grid">
          <div class="tcfg-cell"><span class="tcfg-k">情感</span><span class="tcfg-v">{{ (data.settings && data.settings.emotion) || '自动' }}</span></div>
          <div class="tcfg-cell"><span class="tcfg-k">语速 / 音高</span><span class="tcfg-v">{{ (data.settings && data.settings.speed) ?? 1.0 }} / {{ (data.settings && data.settings.pitch >= 0) ? '+' : '' }}{{ (data.settings && data.settings.pitch) ?? 0 }}</span></div>
          <div class="tcfg-cell"><span class="tcfg-k">呼吸 / 重音</span><span class="tcfg-v">{{ data.settings?.breath ? '开' : '关' }} / {{ data.settings?.stress ? '开' : '关' }}</span></div>
          <div class="tcfg-cell"><span class="tcfg-k">笑声 / 停顿</span><span class="tcfg-v">{{ data.settings?.laughter ? '开' : '关' }} / {{ data.settings?.pause ? '开' : '关' }}</span></div>
          <div class="tcfg-cell"><span class="tcfg-k">方言 / 音量</span><span class="tcfg-v">{{ data.settings?.dialect || '无' }} / {{ data.settings?.volume || '正常' }}</span></div>
          <div class="tcfg-cell">
            <span class="tcfg-k">自动 TTS</span>
            <span class="tcfg-v" :class="data.settings?.tts_enabled !== false ? 'on' : 'off'">{{ data.settings?.tts_enabled !== false ? '开' : '关' }}</span>
          </div>
          <div class="tcfg-cell">
            <span class="tcfg-k">文字同步</span>
            <span class="tcfg-v" :class="triClass(data.settings?.text_enabled, globalConfig.send_text_with_tts !== false)">
              {{ triLabel(data.settings?.text_enabled, globalConfig.send_text_with_tts !== false) }}
            </span>
          </div>
          <div class="tcfg-cell">
            <span class="tcfg-k">文字异步</span>
            <span class="tcfg-v" :class="triClass(data.settings?.text_async, !!globalConfig.send_text_async)">
              {{ triLabel(data.settings?.text_async, !!globalConfig.send_text_async) }}
            </span>
          </div>
          <div class="tcfg-cell">
            <span class="tcfg-k">文本分段</span>
            <span class="tcfg-v" :class="triClass(data.settings?.enable_segmentation, !!globalConfig.enable_segmentation)">
              {{ triLabel(data.settings?.enable_segmentation, !!globalConfig.enable_segmentation) }}
            </span>
          </div>
          <div class="tcfg-cell">
            <span class="tcfg-k">LLM 润色</span>
            <span class="tcfg-v" :class="triClass(data.settings?.enable_voice_polish, !!globalConfig.enable_voice_polish)">
              {{ triLabel(data.settings?.enable_voice_polish, !!globalConfig.enable_voice_polish) }}
            </span>
          </div>
          <div class="tcfg-cell">
            <span class="tcfg-k">唱歌风格</span>
            <span class="tcfg-v accent">{{ data.settings?.sing_style || '跟随档案/全局' }}</span>
          </div>
        </div>

        <div
          v-if="directorSummaries[uid] && (directorSummaries[uid].sticky || directorSummaries[uid].pending || directorSummaries[uid].snapshotVoice)"
          class="session-director-bar"        >
          <span v-if="directorSummaries[uid].sticky">
            <span class="dir-layer">常驻</span><b>{{ directorSummaries[uid].stickyLabel }}</b>
          </span>
          <span v-if="directorSummaries[uid].pending">
            <span class="dir-layer dir-layer-once">一次性</span><b>{{ directorSummaries[uid].pendingLabel }}</b>
          </span>
          <span v-if="directorSummaries[uid].snapshotVoice || directorSummaries[uid].snapshotMode" class="hint-text">
            进入前快照：{{ directorSummaries[uid].snapshotVoice || '—' }} / {{ directorSummaries[uid].snapshotMode || '—' }}
          </span>
        </div>
      </template>

      <!-- 展开编辑态：四分区重构 -->
      <div v-else class="session-edit-sections">
        <!-- 1. 声线与档案路由 -->
        <div class="edit-section-box">
          <div class="edit-section-head">
            <div class="edit-section-title"><span v-html="icon('planet')"></span> 1. 声线与档案路由</div>
            <span class="hint-text">档案非空字段优先于下方会话覆盖</span>
          </div>
          <div class="form-grid">
            <div class="control-group">
              <label class="control-label">
                风格档案（音色人格）
                <em class="field-note">按当前输出模式过滤</em>
              </label>
              <select v-model="editForm.profile_id" class="select-input">
                <option value="">不绑定（用下方会话字段 / 全局）</option>
                <option v-for="p in visibleProfiles" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
              </select>
              <span v-if="hiddenProfileCount" class="hint-text">
                还有 {{ hiddenProfileCount }} 个档案未声明用于「{{ effectiveMode }}」模式，已隐藏
              </span>
            </div>

            <div class="control-group">
              <label class="control-label">档案源自人格</label>
              <input type="text" :value="selectedProfilePersona" class="text-input" disabled>
            </div>

            <div class="control-group">
              <label class="control-label">
                输出模式
                <span v-if="isOverriddenByProfile('tts_mode')" class="override-lock-pill">
                  由档案「{{ activeEditProfile.name || activeEditProfile.id }}」接管 ({{ activeEditProfile.tts_mode }})
                </span>
              </label>
              <select v-model="editForm.tts_mode" class="select-input">
                <option value="default">默认 (default)</option>
                <option value="design">设计 (design)</option>
                <option value="clone">克隆 (clone)</option>
              </select>
            </div>

            <div class="control-group">
              <label class="control-label">音频格式 (/ttsformat)</label>
              <select v-model="editForm.format" class="select-input">
                <option value="">跟随全局（当前 {{ globalFormatLabel }}）</option>
                <option v-for="f in FORMATS" :key="f" :value="f">{{ f.toUpperCase() }}</option>
              </select>
            </div>

            <div class="control-group">
              <label class="control-label">
                预置 / 会话音色
                <span v-if="isOverriddenByProfile('voice')" class="override-lock-pill">
                  由档案接管 ({{ activeEditProfile.voice }})
                </span>
              </label>
              <select v-model="editForm.voice" class="select-input">
                <option v-for="v in editVoiceOptions" :key="v.id" :value="v.id">{{ v.label }}</option>
              </select>
            </div>

            <div class="control-group">
              <label class="control-label">
                情感覆盖
                <span v-if="isOverriddenByProfile('emotion')" class="override-lock-pill">
                  由档案接管 ({{ activeEditProfile.emotion }})
                </span>
              </label>
              <select v-model="editForm.emotion" class="select-input">
                <option value="">自动检测 (auto)</option>
                <option value="off">关闭情感 (off)</option>
                <option v-for="e in EMOTION_OPTIONS" :key="e.value" :value="e.value">{{ e.label }}</option>
              </select>
            </div>

            <div class="control-group">
              <label class="control-label">
                唱歌风格组 (/sing)
                <span v-if="isOverriddenByProfile('sing_style')" class="override-lock-pill">
                  由档案接管
                </span>
              </label>
              <input
                type="text"
                v-model="editForm.sing_style"
                maxlength="20"
                :list="'sing-styles-list-' + uid"
                class="text-input"
                placeholder="留空 = 用档案 / 全局；可填风格组名"
              >
              <datalist :id="'sing-styles-list-' + uid">
                <option v-for="g in singStylesList" :key="g.name" :value="g.name"></option>
              </datalist>
            </div>

            <div class="control-group">
              <label class="control-label">
                风格提示 (style_hint)
                <span v-if="isOverriddenByProfile('style_hint')" class="override-lock-pill">
                  由档案接管
                </span>
              </label>
              <input type="text" v-model="editForm.style_hint" class="text-input" placeholder="留空 = 用档案 / 全局；如：温柔甜美">
            </div>

            <div class="control-group">
              <label class="control-label">
                语速
                <span v-if="isOverriddenByProfile('speed')" class="override-lock-pill">档案接管 {{ activeEditProfile.speed }}</span>
                <span class="slider-value" style="margin-left:auto;">{{ Number(editForm.speed).toFixed(1) }}</span>
              </label>
              <input type="range" class="slider" v-model.number="editForm.speed" min="0.5" max="2.0" step="0.1">
            </div>

            <div class="control-group">
              <label class="control-label">
                音高
                <span v-if="isOverriddenByProfile('pitch')" class="override-lock-pill">档案接管 {{ activeEditProfile.pitch >= 0 ? '+' : '' }}{{ activeEditProfile.pitch }}</span>
                <span class="slider-value" style="margin-left:auto;">{{ editForm.pitch >= 0 ? '+' : '' }}{{ editForm.pitch }}</span>
              </label>
              <input type="range" class="slider" v-model.number="editForm.pitch" min="-12" max="12" step="1">
            </div>
          </div>
        </div>

        <!-- 2. 行为与流水线开关（真三态分段器） -->
        <div class="edit-section-box">
          <div class="edit-section-head">
            <div class="edit-section-title"><span v-html="icon('adjustments')"></span> 2. 行为与流水线开关</div>
            <span class="hint-text">「跟随全局」随引擎配置联动，支持随时还原</span>
          </div>

          <div class="toggle-field">
            <div>
              <div class="tri-title">当前对话自动 TTS (/ttson · /ttsoff)</div>
              <div class="tri-sub">关闭后仅手动指令如 /mimo_say 或 /sing 触发语音</div>
            </div>
            <label class="toggle"><input type="checkbox" v-model="editForm.tts_enabled"><span class="toggle-slider"></span></label>
          </div>

          <div class="tri-list">
            <div v-for="item in triControls" :key="item.key" class="tri-row">
              <div class="tri-meta">
                <span class="tri-title">{{ item.title }}</span>
                <span class="tri-sub">全局当前：{{ item.globalVal ? '开' : '关' }}</span>
              </div>
              <div class="tri-switch">
                <button
                  type="button"
                  class="tri-btn"
                  :class="{ active: editForm[item.key] === null }"
                  @click="editForm[item.key] = null"
                >跟随</button>
                <button
                  type="button"
                  class="tri-btn is-on"
                  :class="{ active: editForm[item.key] === true }"
                  @click="editForm[item.key] = true"
                >开</button>
                <button
                  type="button"
                  class="tri-btn is-off"
                  :class="{ active: editForm[item.key] === false }"
                  @click="editForm[item.key] = false"
                >关</button>
              </div>
            </div>
          </div>
        </div>

        <!-- 3. 发声微调（默认折叠） -->
        <div class="edit-section-box">
          <div class="edit-section-head" style="border-bottom:none;padding-bottom:0;">
            <div class="edit-section-title">
              <span v-html="icon('microphone')"></span> 3. 发声微调（对齐 /ttsconfig）
              <span class="badge">{{ vocalTuningSummary }}</span>
            </div>
            <button type="button" class="btn-link" @click="showVocalTuning = !showVocalTuning">
              {{ showVocalTuning ? '收起微调 ▴' : '展开微调 ▾' }}
            </button>
          </div>

          <template v-if="showVocalTuning">
            <div class="toggles-row" style="padding-top:8px;border-top:1px solid var(--line-soft);">
              <div class="toggle-item"><span>呼吸声</span><label class="toggle"><input type="checkbox" v-model="editForm.breath"><span class="toggle-slider"></span></label></div>
              <div class="toggle-item"><span>重音</span><label class="toggle"><input type="checkbox" v-model="editForm.stress"><span class="toggle-slider"></span></label></div>
              <div class="toggle-item"><span>笑声</span><label class="toggle"><input type="checkbox" v-model="editForm.laughter"><span class="toggle-slider"></span></label></div>
              <div class="toggle-item"><span>停顿</span><label class="toggle"><input type="checkbox" v-model="editForm.pause"><span class="toggle-slider"></span></label></div>
            </div>
            <div class="form-grid">
              <div class="control-group">
                <label class="control-label">方言口音</label>
                <input type="text" v-model="editForm.dialect" class="text-input" placeholder="如：粤语，留空表示无">
              </div>
              <div class="control-group">
                <label class="control-label">音量</label>
                <select v-model="editForm.volume" class="select-input">
                  <option value="">正常（默认）</option>
                  <option value="轻声">轻声</option>
                  <option value="正常">正常</option>
                  <option value="大声">大声</option>
                </select>
              </div>
            </div>
          </template>
        </div>

        <!-- 4. 导演模式 -->
        <div class="session-director">
          <div class="edit-section-head">
            <div class="edit-section-title"><span v-html="icon('sparkles')"></span> 4. 导演模式</div>
            <div class="inline-row">
              <span class="hint-text">应用/清除立即生效，与 /direct 同步</span>
              <button type="button" class="btn-link" @click="refreshDirectorSection(uid)" :disabled="dirForm.busy">刷新状态</button>
            </div>
          </div>

          <div v-if="!directorMeta.enabled" class="hint-text">
            导演模式未启用 — 请在「引擎配置 → 导演模式」中打开「启用导演模式」。
          </div>

          <template v-else>
            <div class="hint-text" style="display:flex;flex-direction:column;gap:4px;">
              <div v-if="editDirector.sticky">
                <span class="dir-layer">常驻</span>
                <span>{{ editDirector.sticky.summary }}</span>
                <span v-if="editDirector.sticky.character_id"> [{{ editDirector.sticky.character_id }}]</span>
              </div>
              <div v-else>常驻：未设置</div>
              <div v-if="editDirector.pending">
                <span class="dir-layer dir-layer-once">一次</span>
                <span>{{ editDirector.pending.summary }}</span>
                <span v-if="editDirector.pending.character_id"> [{{ editDirector.pending.character_id }}]</span>
              </div>
              <div v-else>一次：未设置</div>
              <div v-if="editDirector.profileScene">档案默认场景（兜底）：{{ editDirector.profileScene }}</div>
              <div v-if="editDirector.snapVoice || editDirector.snapMode">
                进入前快照：{{ editDirector.snapVoice || '—' }} / {{ editDirector.snapMode || '—' }}（清除时自动恢复）
              </div>
            </div>

            <div class="form-grid-3">
              <div class="control-group">
                <label class="control-label">角色（优先）</label>
                <select v-model="dirForm.charPick" class="select-input" :disabled="!directorMeta.charactersEnabled || !!dirForm.customText.trim() || !!dirForm.sceneProfilePick">
                  <option value="">— 不用角色，用右侧场景 —</option>
                  <option v-for="c in directorMeta.characters" :key="c.id" :value="c.id">
                    {{ c.name }}{{ c.voice ? '（' + c.voice + (c.tts_mode ? ' / ' + c.tts_mode : '') + '）' : '' }}
                  </option>
                </select>
                <span v-if="!directorMeta.charactersEnabled" class="hint-text">配置中未开启「启用角色库」</span>
              </div>

              <div class="control-group">
                <label class="control-label">内置场景</label>
                <select v-model="dirForm.scenePick" class="select-input" :disabled="!!dirForm.charPick || !!dirForm.customText.trim() || !!dirForm.sceneProfilePick">
                  <option v-for="s in directorMeta.scenes" :key="s.name" :value="s.name">{{ s.name }}</option>
                </select>
              </div>

              <div class="control-group">
                <label class="control-label">场景档案（自定义库）</label>
                <select v-model="dirForm.sceneProfilePick" class="select-input" :disabled="!!dirForm.charPick || !!dirForm.customText.trim()">
                  <option value="">— 不用场景档案 —</option>
                  <option v-for="sp in directorMeta.sceneProfiles" :key="sp.id" :value="sp.id">{{ sp.name }}{{ sp.enabled === false ? '（已停用）' : '' }}</option>
                </select>
                <span v-if="!(directorMeta.sceneProfiles || []).length" class="hint-text">可在「音色与风格档案 → 场景档案」新建</span>
              </div>

              <div class="control-group">
                <label class="control-label">应用方式</label>
                <select v-model="dirForm.applyMode" class="select-input">
                  <option value="session">会话常驻（持续生效）</option>
                  <option value="once">仅下一次（优先，用尽回落）</option>
                </select>
              </div>

              <div class="control-group full-width">
                <label class="control-label">自定义描述 / 三维稿 / 自然语言（优先于角色与内置场景）</label>
                <textarea
                  v-model="dirForm.customText"
                  rows="2"
                  class="text-input"
                  placeholder="可选：填内置场景名、三维稿（角色：… / 场景：… / 指导：…），开启 LLM 解析后可填自然语言"
                ></textarea>
                <div v-if="dirForm.customText.trim()" class="inline-row" style="margin-top:6px;">
                  <button type="button" class="cmd-btn sm" :disabled="dirForm.busy" @click="saveCustomAsSceneProfile(uid)">存为场景档案</button>
                  <span class="hint-text">解析当前文本并保存到场景档案库，下次可直接选用</span>
                </div>
              </div>
            </div>

            <div class="inline-row">
              <button type="button" class="cmd-btn sm primary" @click="applySessionDirector(uid)" :disabled="dirForm.busy">
                <span v-if="dirForm.busy" class="spinner"></span> 应用导演
              </button>
              <button type="button" class="cmd-btn sm" @click="clearSessionDirector(uid, 'all')" :disabled="dirForm.busy">
                清除并恢复
              </button>
              <button type="button" class="cmd-btn sm ghost" @click="clearSessionDirector(uid, 'sticky')" :disabled="dirForm.busy || !editDirector.sticky">
                只清常驻
              </button>
              <button type="button" class="cmd-btn sm ghost" @click="clearSessionDirector(uid, 'pending')" :disabled="dirForm.busy || !editDirector.pending">
                只清一次
              </button>
            </div>
            <div class="hint-text">提示：保存会话配置与「应用导演」独立生效；分层清除在两层都空后才恢复快照。</div>
          </template>
        </div>

        <div class="inline-row" style="justify-content:flex-end;margin-top:4px;">
          <button type="button" class="cmd-btn ghost" @click="cancelEdit" :disabled="dirForm.busy">取消</button>
          <button type="button" class="cmd-btn primary" @click="saveSession(uid)" :disabled="dirForm.busy">
            <span v-if="dirForm.busy" class="spinner"></span>
            <span v-else v-html="icon('save')"></span>
            保存会话
          </button>
        </div>
      </div>
    </div>
  </div>
</div>
`
};
