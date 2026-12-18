import { apiGet, apiPost, plainClone } from '../core/bridge.js';
import { CONFIG_SECTIONS, CONFIG_TABS } from '../core/constants.js';
import { icon } from '../core/icons.js';
import { studioStore } from '../core/store.js';
import { showError, showSuccess } from '../core/utils.js';

const { ref, reactive, computed, onMounted, onBeforeUnmount } = window.Vue;
const { onBeforeRouteLeave } = window.VueRouter;

const TAB_STORAGE_KEY = 'mimo_studio_config_tab';
const JSON_LIST_KEYS = new Set(['sing_styles', 'director_characters']);
const RELOAD_HINT_KEYS = new Set(['timeout', 'max_retries']);

function multiToArr(v) {
  if (Array.isArray(v)) {
    return v.map(String).map(s => s.trim()).filter(Boolean);
  }
  if (v === undefined || v === null || v === '') return [];
  return String(v).split(/[\s,，、]+/).map(x => x.trim()).filter(Boolean);
}

function normalizeJsonPayload(key, rawText) {
  let parsed;
  try {
    parsed = JSON.parse(rawText || '[]');
  } catch (e) {
    throw new Error(`${key || 'JSON'} 格式错误：${e.message || e}`);
  }
  if (JSON_LIST_KEYS.has(key) && parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
    parsed = [parsed];
  }
  return JSON.stringify(parsed, null, 2);
}

function readInitialTabId() {
  try {
    const saved = window.sessionStorage.getItem(TAB_STORAGE_KEY);
    if (saved && CONFIG_TABS.some(t => t.id === saved)) return saved;
  } catch (e) { /* ignore */ }
  return CONFIG_TABS[0].id;
}

export const ConfigPage = {
  setup() {
    const tabs = CONFIG_TABS;
    const activeTabId = ref(readInitialTabId());

    const config = reactive({});
    const configSaved = reactive({});
    const jsonText = reactive({});
    const jsonSaved = reactive({});
    const configBaseline = reactive({});

    const providers = ref([]);
    const providerFallback = ref('');
    const manualProviderKeys = reactive({});
    const expandedPrompts = reactive({});

    const loading = ref(false);
    const saving = ref(false);
    const multiOpenKey = ref('');

    const guardModal = reactive({
      visible: false,
      mode: 'tab',
      targetTabId: '',
      pendingNext: null
    });

    const activeTab = computed(
      () => tabs.find(t => t.id === activeTabId.value) || tabs[0]
    );

    function isFieldDirty(f) {
      if (config[f.key] === undefined && f.type !== 'json') return false;
      if (f.type === 'json') {
        try {
          const tok = normalizeJsonPayload(f.key, jsonText[f.key]);
          return configBaseline[f.key] !== tok;
        } catch (e) {
          // 语法暂不完整时与原始文本比对，保证用户编辑不会在切页时静默丢失
          return (jsonText[f.key] ?? '') !== (jsonSaved[f.key] ?? '');
        }
      }
      if (f.type === 'multi') {
        return configBaseline[f.key] !== JSON.stringify(multiToArr(config[f.key]));
      }
      return configBaseline[f.key] !== JSON.stringify(plainClone(config[f.key]));
    }

    function tabDirtyFields(tab) {
      if (!tab) return [];
      const list = [];
      for (const sec of tab.sections || []) {
        for (const f of sec.fields || []) {
          if (isFieldDirty(f)) list.push(f);
        }
      }
      return list;
    }

    const dirtyFields = computed(() => tabDirtyFields(activeTab.value));
    const dirtyCount = computed(() => dirtyFields.value.length);

    const dirtySummaryLabels = computed(() => {
      const names = dirtyFields.value.map(f => f.label);
      if (names.length <= 3) return names.join('、');
      return `${names.slice(0, 3).join('、')} 等 ${names.length} 项`;
    });

    const streamSegmentConflict = computed(() =>
      !!(config.stream_llm_tts_compat && config.enable_segmentation)
    );

    const profileSummary = computed(() => {
      let arr = [];
      const raw = config.voice_profiles;
      if (Array.isArray(raw)) {
        arr = raw;
      } else if (typeof raw === 'string' && raw.trim()) {
        try {
          const parsed = JSON.parse(raw);
          if (Array.isArray(parsed)) arr = parsed;
        } catch (e) { /* ignore */ }
      }
      const counts = { default: 0, clone: 0, design: 0, sing: 0 };
      arr.forEach(p => {
        const modes = Array.isArray(p && p.modes) && p.modes.length ? p.modes : ['default'];
        modes.forEach(m => {
          if (Object.prototype.hasOwnProperty.call(counts, m)) counts[m] += 1;
        });
      });
      return { total: arr.length, counts };
    });

    function setTabId(id) {
      activeTabId.value = id;
      multiOpenKey.value = '';
      try {
        window.sessionStorage.setItem(TAB_STORAGE_KEY, id);
      } catch (e) { /* ignore */ }
    }

    function multiLabel(field, val) {
      const hit = (field.options || []).find(o => o.value === val);
      return hit ? (hit.label || hit.value) : val;
    }

    function toggleMultiOpen(key) {
      multiOpenKey.value = multiOpenKey.value === key ? '' : key;
    }

    function toggleMultiVal(field, val) {
      const arr = multiToArr(config[field.key]);
      const idx = arr.indexOf(val);
      if (idx >= 0) arr.splice(idx, 1);
      else arr.push(val);
      config[field.key] = arr;
    }

    function removeMultiVal(field, val) {
      config[field.key] = multiToArr(config[field.key]).filter(x => x !== val);
    }

    function providerEmptyText(field) {
      const base = field.emptyLabel || '跟随当前对话模型';
      if (providerFallback.value) {
        if (field.key === 'sing_polish_llm_provider' || field.key === 'director_parse_llm_provider') {
          return `${base}（当前默认：${providerFallback.value}）`;
        }
        return `AstrBot 默认模型（${providerFallback.value}）`;
      }
      return base;
    }

    function hasCustomProviderValue(key) {
      const val = String(config[key] || '').trim();
      if (!val) return false;
      return !providers.value.some(p => p.id === val);
    }

    function toggleManualProvider(key) {
      manualProviderKeys[key] = !manualProviderKeys[key];
    }

    function togglePromptExpanded(key) {
      expandedPrompts[key] = !expandedPrompts[key];
    }

    function promptCharCount(key) {
      return String(config[key] || '').trim().length;
    }

    function fieldTokenStrict(f) {
      if (f.type === 'json') return normalizeJsonPayload(f.key, jsonText[f.key]);
      if (f.type === 'multi') return JSON.stringify(multiToArr(config[f.key]));
      return JSON.stringify(plainClone(config[f.key]));
    }

    function formatJsonField(key) {
      try {
        const parsed = JSON.parse(jsonText[key] || '[]');
        jsonText[key] = JSON.stringify(parsed, null, 2);
      } catch (e) {
        showError('格式化失败：' + (e.message || e));
      }
    }

    function applyLoadedConfig(rawCfg) {
      studioStore.config = plainClone(rawCfg);
      Object.keys(config).forEach(k => delete config[k]);
      Object.keys(configSaved).forEach(k => delete configSaved[k]);
      Object.keys(jsonText).forEach(k => delete jsonText[k]);
      Object.keys(jsonSaved).forEach(k => delete jsonSaved[k]);
      Object.keys(configBaseline).forEach(k => delete configBaseline[k]);

      Object.keys(rawCfg).forEach(k => {
        config[k] = plainClone(rawCfg[k]);
      });

      CONFIG_SECTIONS.forEach(s => {
        s.fields.forEach(f => {
          if (f.type === 'multi') {
            config[f.key] = multiToArr(config[f.key]);
          } else if (f.type === 'json') {
            const v = config[f.key];
            if (v === undefined || v === null || v === '') {
              jsonText[f.key] = '[]';
            } else if (typeof v === 'string') {
              try { jsonText[f.key] = JSON.stringify(JSON.parse(v), null, 2); }
              catch (e) { jsonText[f.key] = v; }
            } else {
              jsonText[f.key] = JSON.stringify(v, null, 2);
            }
            jsonSaved[f.key] = jsonText[f.key];
          }
          configSaved[f.key] = plainClone(config[f.key]);
          try {
            configBaseline[f.key] = fieldTokenStrict(f);
          } catch (e) { /* keep empty baseline when invalid */ }
        });
      });
    }

    async function loadProviders() {
      const res = await apiGet('providers');
      if (res) {
        providers.value = Array.isArray(res.providers) ? res.providers : [];
        providerFallback.value = String(res.fallback_model || '').trim();
      }
    }

    async function fetchAndApplyConfig() {
      loading.value = true;
      try {
        const [cfgRes, _prov] = await Promise.all([apiGet('config'), loadProviders()]);
        if (cfgRes && cfgRes.config) {
          applyLoadedConfig(cfgRes.config);
        } else {
          showError('读取配置失败（接口无响应）');
        }
      } finally {
        loading.value = false;
      }
    }

    function requestReload() {
      if (dirtyCount.value > 0) {
        guardModal.mode = 'reload';
        guardModal.targetTabId = '';
        guardModal.pendingNext = null;
        guardModal.visible = true;
        return;
      }
      fetchAndApplyConfig();
    }

    function discardActiveTab(silent = false) {
      const targetTab = activeTab.value;
      if (!targetTab) return;
      for (const sec of targetTab.sections || []) {
        for (const f of sec.fields || []) {
          if (f.type === 'json') {
            jsonText[f.key] = jsonSaved[f.key] ?? '[]';
          }
          if (configSaved[f.key] !== undefined) {
            config[f.key] = plainClone(configSaved[f.key]);
          }
        }
      }
      multiOpenKey.value = '';
      if (!silent) showSuccess('已还原为修改前配置');
    }

    async function saveActiveTab() {
      const tab = activeTab.value;
      if (!tab) return false;
      saving.value = true;
      try {
        const payload = {};
        const tokens = {};
        const jsonUpdates = {};
        for (const sec of tab.sections || []) {
          for (const f of sec.fields || []) {
            if (!isFieldDirty(f)) continue;
            const token = fieldTokenStrict(f);
            tokens[f.key] = token;
            if (f.type === 'json') {
              payload[f.key] = token;
              jsonUpdates[f.key] = token;
            } else if (f.type === 'multi') {
              payload[f.key] = multiToArr(config[f.key]);
            } else {
              payload[f.key] = plainClone(config[f.key]);
            }
          }
        }

        const changedKeys = Object.keys(payload);
        if (!changedKeys.length) {
          showSuccess(`「${tab.label}」暂无未保存改动`);
          return true;
        }

        const res = await apiPost('config/update', payload);
        if (res && res.error) {
          showError(res.error);
          return false;
        }
        if (!res) {
          showError('保存失败：接口无响应（请查看浏览器控制台）');
          return false;
        }

        changedKeys.forEach(k => {
          if (jsonUpdates[k] !== undefined) {
            jsonText[k] = jsonUpdates[k];
            jsonSaved[k] = jsonUpdates[k];
          }
          configSaved[k] = plainClone(payload[k]);
          configBaseline[k] = tokens[k];
          studioStore.config[k] = plainClone(payload[k]);
        });

        const needsReload = changedKeys.some(k => RELOAD_HINT_KEYS.has(k));
        showSuccess(
          needsReload
            ? `「${tab.label}」已保存并落盘（部分配置需重载插件后生效）`
            : `「${tab.label}」已保存并落盘`
        );
        return true;
      } catch (e) {
        showError('保存失败：' + (e && e.message ? e.message : e));
        return false;
      } finally {
        saving.value = false;
      }
    }

    function requestSwitchTab(targetId) {
      if (targetId === activeTabId.value) return;
      if (dirtyCount.value > 0) {
        guardModal.mode = 'tab';
        guardModal.targetTabId = targetId;
        guardModal.pendingNext = null;
        guardModal.visible = true;
        return;
      }
      setTabId(targetId);
    }

    function closeGuardCancel() {
      const nextFn = guardModal.pendingNext;
      guardModal.visible = false;
      guardModal.pendingNext = null;
      guardModal.targetTabId = '';
      if (typeof nextFn === 'function') nextFn(false);
    }

    function closeGuardDiscard() {
      const mode = guardModal.mode;
      const targetTab = guardModal.targetTabId;
      const nextFn = guardModal.pendingNext;
      discardActiveTab(true);
      guardModal.visible = false;
      guardModal.pendingNext = null;
      guardModal.targetTabId = '';

      if (mode === 'tab' && targetTab) {
        setTabId(targetTab);
      } else if (mode === 'reload') {
        fetchAndApplyConfig();
      } else if (mode === 'route' && typeof nextFn === 'function') {
        nextFn();
      }
    }

    async function closeGuardSave() {
      const ok = await saveActiveTab();
      const mode = guardModal.mode;
      const targetTab = guardModal.targetTabId;
      const nextFn = guardModal.pendingNext;
      if (!ok) {
        guardModal.visible = false;
        guardModal.pendingNext = null;
        guardModal.targetTabId = '';
        if (mode === 'route' && typeof nextFn === 'function') nextFn(false);
        return;
      }

      guardModal.visible = false;
      guardModal.pendingNext = null;
      guardModal.targetTabId = '';
      if (mode === 'tab' && targetTab) {
        setTabId(targetTab);
      } else if (mode === 'reload') {
        fetchAndApplyConfig();
      } else if (mode === 'route' && typeof nextFn === 'function') {
        nextFn();
      }
    }

    onBeforeRouteLeave((_to, _from, next) => {
      if (dirtyCount.value <= 0) {
        next();
        return;
      }
      guardModal.mode = 'route';
      guardModal.targetTabId = '';
      guardModal.pendingNext = next;
      guardModal.visible = true;
    });

    function handleBeforeUnload(e) {
      if (dirtyCount.value > 0) {
        e.preventDefault();
        e.returnValue = '';
      }
    }

    function handleDocClick(e) {
      if (!multiOpenKey.value) return;
      if (e.target && e.target.closest && e.target.closest('.multi-select-wrap')) return;
      multiOpenKey.value = '';
    }

    onMounted(() => {
      fetchAndApplyConfig();
      window.addEventListener('beforeunload', handleBeforeUnload);
      document.addEventListener('click', handleDocClick);
    });

    onBeforeUnmount(() => {
      window.removeEventListener('beforeunload', handleBeforeUnload);
      document.removeEventListener('click', handleDocClick);
    });

    return {
      tabs,
      activeTabId,
      activeTab,
      config,
      jsonText,
      providers,
      manualProviderKeys,
      expandedPrompts,
      loading,
      saving,
      multiOpenKey,
      dirtyCount,
      dirtySummaryLabels,
      streamSegmentConflict,
      profileSummary,
      guardModal,
      icon,
      isFieldDirty,
      requestReload,
      requestSwitchTab,
      saveActiveTab,
      discardActiveTab,
      formatJsonField,
      multiToArr,
      multiLabel,
      toggleMultiOpen,
      toggleMultiVal,
      removeMultiVal,
      providerEmptyText,
      hasCustomProviderValue,
      toggleManualProvider,
      togglePromptExpanded,
      promptCharCount,
      closeGuardCancel,
      closeGuardDiscard,
      closeGuardSave
    };
  },
  template: `
<div class="page-container config-page" :class="{ 'has-dirty-dock': dirtyCount > 0 }">
  <div class="top-rail holo-reveal" style="--d:30ms">
    <div>
      <div class="sys-tag">
        <span>SYS.03 // ENGINE PARAMETERS</span>
        <span class="sys-status">{{ dirtyCount > 0 ? dirtyCount + ' UNSAVED' : 'SYNCED' }}</span>
      </div>
      <div class="main-title">引擎配置</div>
    </div>
    <div class="rail-actions">
      <button type="button" class="cmd-btn mono" @click="requestReload" :disabled="loading || saving">
        <span v-if="loading" class="spinner"></span>
        <span v-else v-html="icon('refresh')"></span>
        重新读取
      </button>
      <button
        type="button"
        class="cmd-btn primary"
        @click="saveActiveTab"
        :disabled="loading || saving || dirtyCount === 0"
      >
        <span v-if="saving" class="spinner"></span>
        <span v-else v-html="icon('save')"></span>
        {{ saving ? '保存中…' : (dirtyCount > 0 ? '保存本页 (' + dirtyCount + ')' : '本页已同步') }}
      </button>
    </div>
  </div>

  <div v-if="loading" class="loading-box"><span class="spinner"></span> 正在同步引擎参数与对话模型列表…</div>

  <template v-else>
    <nav class="cfg-tabs-rail holo-reveal" style="--d:50ms" role="tablist" aria-label="引擎配置分类">
      <button
        v-for="tab in tabs"
        :key="tab.id"
        type="button"
        role="tab"
        :aria-selected="activeTabId === tab.id"
        class="cfg-tab"
        :class="{ active: activeTabId === tab.id, dirty: activeTabId === tab.id && dirtyCount > 0 }"
        @click="requestSwitchTab(tab.id)"
      >
        <span class="cfg-tab-code">{{ tab.code }}</span>
        <span class="cfg-tab-ic" v-html="icon(tab.ic)"></span>
        <span class="cfg-tab-label">{{ tab.label }}</span>
        <span
          v-if="activeTabId === tab.id && dirtyCount > 0"
          class="cfg-tab-dirty-dot"
          :title="'本页有 ' + dirtyCount + ' 项未保存更改'"
        >{{ dirtyCount }}</span>
      </button>
    </nav>

    <div class="cfg-tab-banner holo-reveal" style="--d:70ms">
      <div class="cfg-tab-banner-title">
        <span class="mono" style="color:var(--cyan);">[{{ activeTab.code }}]</span>
        <strong>{{ activeTab.label }}</strong>
      </div>
      <span class="cfg-tab-banner-sub">{{ activeTab.subtitle }}</span>
    </div>

    <div v-if="activeTab.id === 'output' && streamSegmentConflict" class="hud-alert" role="status">
      <span v-html="icon('alert-circle')"></span>
      <span>
        <strong>自动回复「流式 + 分段」为二选一：</strong>已同时开启「流式输出自动 TTS 兼容」与「文本分段」。
        流式下文字由平台直播全文，插件自动补音降级为<strong>全文一条音</strong>；
        段字+段音仅非流式自动回复生效。
      </span>
    </div>

    <div
      v-for="(section, sIdx) in activeTab.sections"
      :key="section.title"
      class="hud-panel holo-reveal"
      :style="{ '--d': (90 + sIdx * 35) + 'ms' }"
    >
      <div class="hp-head">
        <div class="hp-title"><span v-html="icon(section.ic)"></span> {{ section.title }}</div>
      </div>

      <div v-if="section.desc" class="config-section-desc">
        <span>{{ section.desc }}</span>
        <router-link v-if="section.linkTo && !section.profileSummaryCard" :to="section.linkTo" class="cmd-btn sm primary">
          {{ section.linkText || '前往配置 →' }}
        </router-link>
      </div>

      <div v-if="section.profileSummaryCard" class="cfg-profiles-banner">
        <div class="cfg-profiles-info">
          <div class="cfg-profiles-count">
            <span class="badge default">已同步档案</span>
            <strong>{{ profileSummary.total }} 个风格档案</strong>
          </div>
          <div class="hint-text">
            支持默认 {{ profileSummary.counts.default }} · 克隆 {{ profileSummary.counts.clone }} · 设计 {{ profileSummary.counts.design }} · 唱歌 {{ profileSummary.counts.sing }}（不在此页提供裸 JSON 编辑，避免与档案页冲突）
          </div>
        </div>
        <router-link :to="section.linkTo || '/voices'" class="cmd-btn sm primary">
          {{ section.linkText || '前往管理风格档案 →' }}
        </router-link>
      </div>

      <div v-if="section.fields && section.fields.length" class="cfg-fields-grid">
        <div
          v-for="field in section.fields"
          :key="field.key"
          class="cfg-field"
          :class="{
            'is-full': field.fullWidth || field.type === 'json' || field.type === 'textarea' || field.type === 'multi',
            'is-dirty': isFieldDirty(field)
          }"
        >
          <template v-if="field.type === 'bool'">
            <div class="cfg-toggle-card">
              <div class="cfg-toggle-copy">
                <div class="cfg-field-label-row">
                  <span class="control-label" style="margin:0;">{{ field.label }}</span>
                  <span v-if="isFieldDirty(field)" class="cfg-dirty-tag">已改</span>
                </div>
                <div v-if="field.hint" class="cfg-field-hint">{{ field.hint }}</div>
              </div>
              <label class="toggle">
                <input type="checkbox" v-model="config[field.key]">
                <span class="toggle-slider"></span>
              </label>
            </div>
          </template>

          <template v-else-if="field.collapsible">
            <div class="cfg-collapse-box">
              <div class="cfg-collapse-head" @click="togglePromptExpanded(field.key)">
                <div class="cfg-collapse-left">
                  <span class="control-label" style="margin:0;">{{ field.label }}</span>
                  <span class="badge">{{ promptCharCount(field.key) ? promptCharCount(field.key) + ' 字' : '使用内置默认' }}</span>
                  <span v-if="isFieldDirty(field)" class="cfg-dirty-tag">已改</span>
                </div>
                <button type="button" class="btn-link" @click.stop="togglePromptExpanded(field.key)">
                  {{ expandedPrompts[field.key] ? '收起提示词 ▴' : '展开编辑 ▾' }}
                </button>
              </div>
              <div v-if="field.hint" class="cfg-field-hint" style="margin-top:4px;">{{ field.hint }}</div>
              <textarea
                v-if="expandedPrompts[field.key]"
                v-model="config[field.key]"
                :rows="field.rows || 6"
                class="text-input"
                style="margin-top:8px;"
                :placeholder="field.hint || ''"
              ></textarea>
            </div>
          </template>

          <template v-else>
            <div class="cfg-field-label-row">
              <label class="control-label" style="margin:0;">{{ field.label }}</label>
              <span v-if="isFieldDirty(field)" class="cfg-dirty-tag">已改</span>
              <button
                v-if="field.type === 'provider'"
                type="button"
                class="btn-link cfg-mode-switch"
                @click="toggleManualProvider(field.key)"
              >
                {{ manualProviderKeys[field.key] ? '切回模型下拉' : '手动输入 ID' }}
              </button>
            </div>

            <input
              v-if="field.type === 'text' || field.type === 'password'"
              :type="field.type"
              v-model="config[field.key]"
              class="text-input"
              :placeholder="field.hint || ''"
            >

            <input
              v-else-if="field.type === 'number'"
              type="number"
              v-model.number="config[field.key]"
              class="text-input"
              :placeholder="field.hint || ''"
            >

            <select v-else-if="field.type === 'select'" v-model="config[field.key]" class="select-input">
              <option v-for="opt in field.options" :key="opt" :value="opt">{{ opt || '(空)' }}</option>
            </select>

            <template v-else-if="field.type === 'provider'">
              <input
                v-if="manualProviderKeys[field.key]"
                type="text"
                v-model="config[field.key]"
                class="text-input"
                :placeholder="providerEmptyText(field)"
              >
              <select v-else v-model="config[field.key]" class="select-input">
                <option value="">{{ providerEmptyText(field) }}</option>
                <option
                  v-for="p in providers"
                  :key="p.id"
                  :value="p.id"
                >{{ p.model && p.model !== p.id ? p.id + '（' + p.model + '）' : p.id }}</option>
                <option v-if="hasCustomProviderValue(field.key)" :value="config[field.key]">
                  {{ config[field.key] }}（当前已配置）
                </option>
              </select>
            </template>

            <div v-else-if="field.type === 'multi'" class="multi-select-wrap">
              <div
                class="multi-chips"
                role="button"
                tabindex="0"
                @click="toggleMultiOpen(field.key)"
                @keydown.enter.prevent="toggleMultiOpen(field.key)"
              >
                <span v-if="!multiToArr(config[field.key]).length" class="hint-text">点击选择…</span>
                <span v-for="val in multiToArr(config[field.key])" :key="val" class="multi-chip">
                  {{ multiLabel(field, val) }}
                  <button type="button" class="multi-chip-x" @click.stop="removeMultiVal(field, val)" aria-label="移除">×</button>
                </span>
                <span class="multi-caret">{{ multiOpenKey === field.key ? '▴' : '▾' }}</span>
              </div>
              <div v-if="multiOpenKey === field.key" class="multi-dropdown">
                <label v-for="opt in field.options" :key="opt.value" class="multi-option">
                  <input
                    type="checkbox"
                    :value="opt.value"
                    :checked="multiToArr(config[field.key]).indexOf(opt.value) >= 0"
                    @change="toggleMultiVal(field, opt.value)"
                  >
                  <span>{{ opt.label || opt.value }}</span>
                </label>
              </div>
            </div>

            <div v-else-if="field.type === 'slider'" class="slider-row">
              <input
                type="range"
                class="slider"
                v-model.number="config[field.key]"
                :min="field.min"
                :max="field.max"
                :step="field.step"
              >
              <span class="slider-value">{{ config[field.key] }}</span>
            </div>

            <textarea
              v-else-if="field.type === 'textarea'"
              v-model="config[field.key]"
              :rows="field.rows || 4"
              class="text-input"
              :placeholder="field.hint || ''"
            ></textarea>

            <div v-else-if="field.type === 'json'" class="json-editor-wrap">
              <textarea
                v-model="jsonText[field.key]"
                :rows="field.rows || 10"
                class="text-input json-editor"
                :placeholder="field.hint || 'JSON 数组，最外层必须有 [ ]'"
                spellcheck="false"
              ></textarea>
              <div class="json-editor-bar">
                <button type="button" class="btn-link" @click="formatJsonField(field.key)">格式化 JSON</button>
                <span class="hint-text">每项之间用逗号分隔；保存后立即生效</span>
              </div>
            </div>

            <div v-if="field.hint" class="cfg-field-hint">{{ field.hint }}</div>
          </template>
        </div>
      </div>
    </div>
  </template>

  <transition name="dock-pop">
    <div v-if="!loading && dirtyCount > 0" class="cfg-dirty-dock" role="region" aria-label="未保存配置快捷操作">
      <div class="cfg-dock-status">
        <span class="cfg-dock-dot"></span>
        <span>有 <strong>{{ dirtyCount }}</strong> 项未保存的更改</span>
      </div>
      <div class="cfg-dock-actions">
        <button type="button" class="cmd-btn sm" @click="discardActiveTab()" :disabled="saving">
          放弃
        </button>
        <button type="button" class="cmd-btn sm primary" @click="saveActiveTab" :disabled="saving">
          <span v-if="saving" class="spinner"></span>
          {{ saving ? '保存中…' : '保存配置' }}
        </button>
      </div>
    </div>
  </transition>

  <transition name="sheet">
    <div v-if="guardModal.visible" class="profile-sheet-backdrop" @click.self="closeGuardCancel">
      <div class="cfg-guard-modal" role="dialog" aria-modal="true" aria-labelledby="cfg-guard-title">
        <div class="cfg-guard-head">
          <span class="cfg-guard-ic" v-html="icon('alert-circle')"></span>
          <div>
            <div id="cfg-guard-title" class="sheet-title">检测到未保存的配置改动</div>
            <div class="sheet-sub">当前「{{ activeTab.label }}」页有 {{ dirtyCount }} 项改动尚未保存</div>
          </div>
        </div>
        <div class="cfg-guard-body">
          <p class="cfg-guard-desc">
            已修改字段：<strong>{{ dirtySummaryLabels }}</strong>。
          </p>
          <p class="hint-text" style="margin-top:6px;">
            {{ guardModal.mode === 'tab' ? '切换配置分类前请选择如何处理当前页改动：' : (guardModal.mode === 'reload' ? '重新读取将从服务端拉取最新配置，请选择如何处理当前改动：' : '离开引擎配置页前请选择如何处理当前页改动：') }}
          </p>
        </div>
        <div class="cfg-guard-foot">
          <button type="button" class="cmd-btn" @click="closeGuardCancel" :disabled="saving">取消</button>
          <div class="cfg-guard-right">
            <button type="button" class="cmd-btn danger" @click="closeGuardDiscard" :disabled="saving">
              不保存并退出
            </button>
            <button type="button" class="cmd-btn primary" @click="closeGuardSave" :disabled="saving">
              <span v-if="saving" class="spinner"></span>
              {{ saving ? '保存中…' : '保存配置' }}
            </button>
          </div>
        </div>
      </div>
    </div>
  </transition>
</div>
`
};
