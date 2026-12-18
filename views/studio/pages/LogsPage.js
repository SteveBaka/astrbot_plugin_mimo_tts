import { apiGet } from '../core/bridge.js';
import { icon } from '../core/icons.js';
import { studioStore } from '../core/store.js';
import { copyText, showError, showSuccess } from '../core/utils.js';

const { ref, reactive, computed, watch, onMounted, onBeforeUnmount } = window.Vue;
const { useRoute } = window.VueRouter;

const LOG_TABS = [
  { id: 'synth', code: '01', label: '合成追踪', sub: '一次合成一条核心卡片：模式、档案、耗时、话术与报错' },
  { id: 'issues', code: '02', label: '警告与报错', sub: '聚焦合成失败、润色超时/异常与其他告警记录' },
  { id: 'all', code: '03', label: '全部日志', sub: '来自 AstrBot 4.30 原生日志通道的本插件完整时间线' },
  { id: 'system', code: '04', label: '系统事件', sub: '生命周期、人格助手编译、导演场景与引擎运行状态' }
];

const SOURCE_LABELS = {
  auto_tts: '自动回复',
  stream_compat: '流式补音',
  segment: '分段投递',
  tts_cmd: '/tts 指令',
  sing_cmd: '/sing 指令',
  nl_voice: '自然语言朗读',
  nl_sing: '自然语言唱歌',
  creative: '创作工具',
  webui: '合成工作台',
  preview: '音色试听',
  llm_reply: '自动回复',
  explicit_read: '指令朗读',
  explicit_sing: '唱歌'
};

const MODE_LABELS = {
  default: 'DEFAULT',
  design: 'DESIGN',
  clone: 'CLONE',
  sing: 'SING'
};

const KIND_LABELS = {
  synth: 'SYNTH',
  polish: 'POLISH',
  persona: 'PERSONA',
  director: 'DIRECTOR',
  system: 'SYSTEM'
};

function formatDuration(ms) {
  const n = Number(ms) || 0;
  if (n <= 0) return '—';
  if (n < 1000) return `${n}ms`;
  return `${(n / 1000).toFixed(2)}s`;
}

function shortUid(uid) {
  const s = String(uid || '').trim();
  if (!s) return '—';
  if (s.length <= 24) return s;
  const parts = s.split(':');
  if (parts.length >= 2) {
    const tail = parts[parts.length - 1];
    return `${parts[0]}:…:${tail.length > 14 ? tail.slice(0, 12) + '…' : tail}`;
  }
  return `${s.slice(0, 22)}…`;
}

export const LogsPage = {
  setup() {
    const route = useRoute();
    const validTabs = new Set(LOG_TABS.map(t => t.id));
    const initTab = validTabs.has(String(route.query.tab || ''))
      ? String(route.query.tab)
      : 'synth';

    const activeTab = ref(initTab);
    const logs = ref([]);
    const counts = reactive({ synth: 0, issues: 0, all: 0, system: 0 });
    const sessions = ref([]);
    const sourcesState = reactive({ broker_ok: false, file_ok: false });
    const stats = ref(Object.assign({}, studioStore.logStats));
    const loading = ref(false);

    const filterUid = ref('');
    const filterMode = ref('');
    const filterSource = ref('');
    const searchQuery = ref('');
    const includeDebug = ref(false);
    const autoRefresh = ref(false);
    const expandedIds = reactive({});

    let pollTimer = null;
    let searchTimer = null;

    const currentTabMeta = computed(
      () => LOG_TABS.find(t => t.id === activeTab.value) || LOG_TABS[0]
    );

    const hasActiveFilter = computed(() =>
      !!(filterUid.value || filterMode.value || filterSource.value || searchQuery.value.trim())
    );

    const sourceBadgeText = computed(() => {
      if (sourcesState.broker_ok && sourcesState.file_ok) return 'BROKER + FILE';
      if (sourcesState.broker_ok) return 'BROKER ONLY';
      if (sourcesState.file_ok) return 'FILE ARCHIVE';
      return 'STANDBY';
    });

    const healthBadge = computed(() => {
      const h = stats.value.health || 'healthy';
      if (h === 'error') return { cls: 'danger', text: `ERROR · ${stats.value.error_count || 0}` };
      if (h === 'degraded') return { cls: 'warn', text: `WARN · ${(stats.value.warn_count || 0) + (stats.value.error_count || 0)}` };
      return { cls: '', text: `24H · ${stats.value.total_synth || 0} SYNTH` };
    });

    async function loadLogs({ silent = false } = {}) {
      if (!silent) loading.value = true;
      try {
        const params = {
          tab: activeTab.value,
          limit: 120,
          window_hours: 24
        };
        if (filterUid.value) params.uid = filterUid.value;
        if (filterMode.value) params.mode = filterMode.value;
        if (filterSource.value) params.source = filterSource.value;
        if (searchQuery.value.trim()) params.q = searchQuery.value.trim();
        if (includeDebug.value) params.include_debug = '1';

        const [res, statsRes] = await Promise.all([
          apiGet('logs', params),
          apiGet('logs/stats', { window_hours: 24 })
        ]);
        if (res && typeof res === 'object') {
          logs.value = Array.isArray(res.logs) ? res.logs : [];
          if (res.counts) {
            counts.synth = Number(res.counts.synth) || 0;
            counts.issues = Number(res.counts.issues) || 0;
            counts.all = Number(res.counts.all) || 0;
            counts.system = Number(res.counts.system) || 0;
          }
          sessions.value = Array.isArray(res.sessions) ? res.sessions : [];
          if (res.sources) {
            sourcesState.broker_ok = !!res.sources.broker_ok;
            sourcesState.file_ok = !!res.sources.file_ok;
          }
          if (activeTab.value === 'all' && !hasActiveFilter.value) {
            studioStore.recentLogs = logs.value.slice(0, 5);
          }
        }
        if (statsRes && typeof statsRes === 'object') {
          stats.value = Object.assign({}, stats.value, statsRes);
          studioStore.logStats = Object.assign({}, studioStore.logStats, statsRes);
        }
      } catch (e) {
        if (!silent) showError('日志加载失败: ' + (e.message || e));
      } finally {
        if (!silent) loading.value = false;
      }
    }

    function selectTab(tabId) {
      if (activeTab.value === tabId) return;
      activeTab.value = tabId;
      if (tabId !== 'synth' && tabId !== 'all') {
        filterMode.value = '';
        filterSource.value = '';
      }
      loadLogs();
    }

    function filterByUid(uid) {
      if (!uid) return;
      filterUid.value = filterUid.value === uid ? '' : uid;
      loadLogs();
    }

    function clearFilters() {
      filterUid.value = '';
      filterMode.value = '';
      filterSource.value = '';
      searchQuery.value = '';
      loadLogs();
    }

    function onSearchInput() {
      if (searchTimer) clearTimeout(searchTimer);
      searchTimer = setTimeout(() => { loadLogs(); }, 220);
    }

    function isLongText(text) {
      return String(text || '').length > 96;
    }

    function toggleExpand(id) {
      expandedIds[id] = !expandedIds[id];
    }

    function sourceLabel(src) {
      return SOURCE_LABELS[src] || src || '未知来源';
    }

    function modeLabel(mode) {
      return MODE_LABELS[mode] || String(mode || 'DEFAULT').toUpperCase();
    }

    function kindLabel(kind) {
      return KIND_LABELS[kind] || String(kind || 'SYSTEM').toUpperCase();
    }

    async function copyEntry(entry) {
      const lines = [
        `[${entry.ts}] [${entry.level}] ${entry.kind === 'synth' ? (entry.ok ? 'SYNTH OK' : 'SYNTH ERR') : kindLabel(entry.kind)}`
      ];
      if (entry.uid) lines.push(`会话: ${entry.uid}`);
      if (entry.kind === 'synth') {
        lines.push(
          `模式: ${modeLabel(entry.mode)} | 来源: ${sourceLabel(entry.source)} | 档案: ${entry.profile || '-'} | 音色: ${entry.voice || '-'}`
        );
        lines.push(
          `性能: ${formatDuration(entry.duration_ms)} | ${entry.size_kb || 0} KB | ${(entry.format || '-').toUpperCase()}${entry.stream ? ' | STREAM' : ''}`
        );
        if (entry.text) lines.push(`话术: ${entry.text}`);
      } else if (entry.msg) {
        lines.push(`内容: ${entry.msg}`);
      }
      if (entry.error) lines.push(`错误: ${entry.error}`);
      try {
        await copyText(lines.join('\n'));
        showSuccess('已复制排障记录');
      } catch (e) {
        showError(e.message || '复制失败');
      }
    }

    function syncPollTimer() {
      if (pollTimer) {
        clearInterval(pollTimer);
        pollTimer = null;
      }
      if (autoRefresh.value) {
        pollTimer = setInterval(() => { loadLogs({ silent: true }); }, 5000);
      }
    }

    watch(autoRefresh, syncPollTimer);
    watch(
      () => route.query.tab,
      newTab => {
        const t = String(newTab || '');
        if (validTabs.has(t) && t !== activeTab.value) {
          activeTab.value = t;
          loadLogs();
        }
      }
    );

    onMounted(() => { loadLogs(); });
    onBeforeUnmount(() => {
      if (pollTimer) clearInterval(pollTimer);
      if (searchTimer) clearTimeout(searchTimer);
    });

    return {
      LOG_TABS,
      SOURCE_LABELS,
      activeTab,
      currentTabMeta,
      logs,
      counts,
      sessions,
      stats,
      loading,
      filterUid,
      filterMode,
      filterSource,
      searchQuery,
      includeDebug,
      autoRefresh,
      expandedIds,
      hasActiveFilter,
      sourceBadgeText,
      healthBadge,
      icon,
      formatDuration,
      shortUid,
      sourceLabel,
      modeLabel,
      kindLabel,
      isLongText,
      toggleExpand,
      selectTab,
      filterByUid,
      clearFilters,
      onSearchInput,
      copyEntry,
      loadLogs
    };
  },
  template: `
<div class="page-container logs-page">
  <div class="top-rail holo-reveal" style="--d:30ms">
    <div>
      <div class="sys-tag">
        <span>SYS.05 // ASTRBOT NATIVE TELEMETRY</span>
        <span class="sys-status" :class="healthBadge.cls">{{ healthBadge.text }}</span>
        <span class="sys-status">{{ sourceBadgeText }}</span>
      </div>
      <div class="main-title">运行日志 · 声学遥测追踪</div>
    </div>
    <div class="rail-actions">
      <label class="log-toggle-pill" :class="{ active: autoRefresh }">
        <input type="checkbox" v-model="autoRefresh">
        <span>自动刷新 5s</span>
      </label>
      <button type="button" class="cmd-btn sm mono" @click="loadLogs()" :disabled="loading">
        <span v-if="loading" class="spinner"></span>
        <span v-else v-html="icon('refresh')"></span>
        刷新
      </button>
    </div>
  </div>

  <div class="log-tabs-rail holo-reveal" style="--d:60ms" role="tablist">
    <button
      v-for="t in LOG_TABS"
      :key="t.id"
      type="button"
      role="tab"
      class="log-tab"
      :class="{
        active: activeTab === t.id,
        'has-issue': t.id === 'issues' && counts.issues > 0
      }"
      :aria-selected="activeTab === t.id"
      @click="selectTab(t.id)"
    >
      <span class="log-tab-code">{{ t.code }}</span>
      <span class="log-tab-label">{{ t.label }}</span>
      <span
        class="log-tab-count"
        :class="{ 'is-alert': t.id === 'issues' && counts.issues > 0 }"
      >
        {{ counts[t.id] || 0 }}
      </span>
    </button>
  </div>

  <div class="log-filter-bar holo-reveal" style="--d:90ms">
    <div class="log-filter-left">
      <select v-model="filterUid" @change="loadLogs()" class="select-input log-filter-sel">
        <option value="">全部会话</option>
        <option v-for="u in sessions" :key="u" :value="u">{{ shortUid(u) }}</option>
      </select>

      <select
        v-if="activeTab === 'synth' || activeTab === 'all'"
        v-model="filterMode"
        @change="loadLogs()"
        class="select-input log-filter-sel sm"
      >
        <option value="">全部模式</option>
        <option value="default">DEFAULT 默认</option>
        <option value="design">DESIGN 设计</option>
        <option value="clone">CLONE 克隆</option>
        <option value="sing">SING 唱歌</option>
      </select>

      <select
        v-if="activeTab === 'synth' || activeTab === 'all'"
        v-model="filterSource"
        @change="loadLogs()"
        class="select-input log-filter-sel sm"
      >
        <option value="">全部来源</option>
        <option value="auto_tts">自动回复</option>
        <option value="stream_compat">流式补音</option>
        <option value="segment">分段投递</option>
        <option value="tts_cmd">/tts 指令</option>
        <option value="sing_cmd">/sing 指令</option>
        <option value="nl_voice">自然语言朗读</option>
        <option value="nl_sing">自然语言唱歌</option>
        <option value="creative">创作工具</option>
        <option value="webui">合成工作台</option>
        <option value="preview">音色试听</option>
      </select>

      <input
        v-model="searchQuery"
        @input="onSearchInput"
        type="search"
        class="text-input log-search-input"
        placeholder="搜索话术、报错、档案或会话 ID…"
      >
    </div>

    <div class="log-filter-right">
      <label
        v-if="activeTab === 'all' || activeTab === 'system'"
        class="log-toggle-pill subtle"
        :class="{ active: includeDebug }"
      >
        <input type="checkbox" v-model="includeDebug" @change="loadLogs()">
        <span>含 DEBUG</span>
      </label>
      <button v-if="hasActiveFilter" type="button" class="cmd-btn sm" @click="clearFilters">
        清空筛选
      </button>
    </div>
  </div>

  <div v-if="loading && logs.length === 0" class="loading-box">
    <span class="spinner"></span> 正在从 AstrBot 原生日志拉取近 24h 遥测…
  </div>

  <div v-else-if="logs.length === 0" class="hud-panel holo-reveal" style="--d:110ms">
    <div class="empty-hint">
      <template v-if="hasActiveFilter">当前筛选条件下暂无匹配记录，可尝试清空筛选。</template>
      <template v-else-if="activeTab === 'issues'">近 24 小时无任何警告或报错，声学链路运行平稳。</template>
      <template v-else-if="activeTab === 'synth'">近 24 小时暂无语音合成记录，发一条语音或在合成工作台试听一次即可在此追踪。</template>
      <template v-else>近 24 小时暂无匹配的本插件日志记录。</template>
    </div>
  </div>

  <div v-else class="hud-panel holo-reveal" style="--d:110ms">
    <div class="hp-head">
      <div class="hp-title">
        <span v-html="icon('list')"></span>
        [{{ currentTabMeta.code }}] {{ currentTabMeta.label }}
        <span class="log-head-sub">· {{ currentTabMeta.sub }}</span>
      </div>
      <span class="hint-text mono">SHOWING {{ logs.length }} / 24H</span>
    </div>

    <div class="log-card-list">
      <template v-for="entry in logs" :key="entry.id">
        <!-- 核心合成追踪卡片 -->
        <article
          v-if="entry.kind === 'synth'"
          class="synth-card"
          :class="entry.ok === false ? 'is-err' : 'is-ok'"
        >
          <div class="synth-card-head">
            <div class="synth-meta-left">
              <span class="synth-state-dot" :class="entry.ok === false ? 'err' : 'ok'">
                {{ entry.ok === false ? 'ERR' : 'OK' }}
              </span>
              <span class="synth-ts mono" :title="entry.ts">{{ entry.ts ? entry.ts.slice(11, 19) : '—' }}</span>
              <span class="synth-chip chip-mode" :class="'mode-' + (entry.mode || 'default')">
                {{ modeLabel(entry.mode) }}
              </span>
              <span v-if="entry.source" class="synth-chip chip-src">{{ sourceLabel(entry.source) }}</span>
              <span v-if="entry.profile" class="synth-chip chip-profile" :title="'档案: ' + entry.profile">
                {{ entry.profile }}
              </span>
              <span v-else-if="entry.voice" class="synth-chip chip-voice">{{ entry.voice }}</span>
              <span v-if="entry.stream" class="synth-chip chip-stream">STREAM</span>
              <span v-if="entry.director" class="synth-chip chip-dir">导演:{{ entry.director }}</span>
              <button
                v-if="entry.uid"
                type="button"
                class="synth-uid-btn mono"
                :class="{ active: filterUid === entry.uid }"
                :title="'点击按此会话筛选: ' + entry.uid"
                @click="filterByUid(entry.uid)"
              >
                {{ shortUid(entry.uid) }}
              </button>
            </div>

            <div class="synth-meta-right mono">
              <span>{{ formatDuration(entry.duration_ms) }}</span>
              <span v-if="entry.size_kb">· {{ entry.size_kb }} KB</span>
              <span v-if="entry.format">· {{ entry.format.toUpperCase() }}</span>
              <button
                type="button"
                class="log-copy-btn"
                title="复制排障摘要"
                @click="copyEntry(entry)"
              >
                复制
              </button>
            </div>
          </div>

          <div v-if="entry.text" class="synth-text-box">
            <p class="synth-text" :class="{ clamped: isLongText(entry.text) && !expandedIds[entry.id] }">
              {{ entry.text }}
            </p>
            <button
              v-if="isLongText(entry.text)"
              type="button"
              class="synth-expand-btn"
              @click="toggleExpand(entry.id)"
            >
              {{ expandedIds[entry.id] ? '收起' : '展开全文' }}
            </button>
          </div>

          <div v-if="entry.error" class="synth-error-box">
            <span class="synth-error-tag mono">ERROR</span>
            <span class="synth-error-msg">{{ entry.error }}</span>
          </div>
        </article>

        <!-- 润色告警 / 系统事件 / 常规日志行卡片 -->
        <article
          v-else
          class="event-card"
          :class="'lvl-' + (entry.level || 'INFO').toLowerCase()"
        >
          <div class="event-card-head">
            <div class="synth-meta-left">
              <span class="event-lvl mono" :class="'lvl-' + (entry.level || 'INFO').toLowerCase()">
                {{ entry.level }}
              </span>
              <span class="synth-ts mono" :title="entry.ts">{{ entry.ts ? entry.ts.slice(11, 19) : '—' }}</span>
              <span class="synth-chip chip-kind" :class="'kind-' + entry.kind">{{ kindLabel(entry.kind) }}</span>
              <button
                v-if="entry.uid"
                type="button"
                class="synth-uid-btn mono"
                :class="{ active: filterUid === entry.uid }"
                :title="'点击按此会话筛选: ' + entry.uid"
                @click="filterByUid(entry.uid)"
              >
                {{ shortUid(entry.uid) }}
              </button>
              <span v-if="entry.module" class="event-mod mono">{{ entry.module }}</span>
            </div>
            <button type="button" class="log-copy-btn mono" title="复制日志" @click="copyEntry(entry)">
              复制
            </button>
          </div>
          <div class="event-card-body">{{ entry.msg }}</div>
        </article>
      </template>
    </div>
  </div>
</div>
`
};
