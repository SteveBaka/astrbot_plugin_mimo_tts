import { icon, planetSvg } from '../core/icons.js';
import { studioStore, refreshCoreTelemetry } from '../core/store.js';
import {
  profileCardBadges,
  profileSummaryText,
  profileSourceChip
} from '../core/constants.js';
import { audioPlayer, playProfilePreview, showSuccess } from '../core/utils.js';

const { computed } = window.Vue;
const { useRouter } = window.VueRouter;

const MODE_SHORT_LABEL = {
  default: 'DEFAULT',
  design: 'DESIGN',
  clone: 'CLONE',
  sing: 'SING'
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
  if (s.length <= 18) return s;
  const parts = s.split(':');
  const tail = parts[parts.length - 1] || s;
  return tail.length > 16 ? `${tail.slice(0, 14)}…` : tail;
}

export const OverviewPage = {
  setup() {
    const router = useRouter();
    const cfg = computed(() => studioStore.config || {});
    const profiles = computed(() => studioStore.profiles || []);
    const sessionsMap = computed(() => studioStore.sessions || {});
    const sessionEntries = computed(() => Object.entries(sessionsMap.value));
    const logStats = computed(() => studioStore.logStats || {});

    const boundSessionCount = computed(() =>
      sessionEntries.value.filter(([, s]) => s && s.settings && s.settings.profile_id).length
    );

    const boundRatio = computed(() => {
      const total = sessionEntries.value.length;
      if (!total) return 0;
      return Math.round((boundSessionCount.value / total) * 100);
    });

    const modeBreakdown = computed(() => {
      let clone = 0;
      let design = 0;
      let sing = 0;
      for (const p of profiles.value) {
        const badges = profileCardBadges(p);
        if (badges.includes('clone')) clone += 1;
        if (badges.includes('design')) design += 1;
        if (badges.includes('sing')) sing += 1;
      }
      return { clone, design, sing };
    });

    const activeProfiles = computed(() =>
      profiles.value
        .slice()
        .sort((a, b) => (Number(b.usage) || 0) - (Number(a.usage) || 0))
        .slice(0, 4)
    );

    const streamState = computed(() => {
      const c = cfg.value;
      if (c.tts_stream_synthesis) {
        return {
          title: 'ACTIVE',
          badge: 'API 流式',
          desc: `流式超时 ${c.stream_tts_timeout || 30}s · 首音提前`,
          pct: 92
        };
      }
      if (c.stream_llm_tts_compat) {
        return {
          title: 'COMPAT',
          badge: '流式补音',
          desc: '平台流式直播 · 插件全文补音',
          pct: 74
        };
      }
      if (c.enable_segmentation) {
        return {
          title: 'SEGMENT',
          badge: '分段投递',
          desc: `规则 ${c.segment_pattern || 'sentence'} · 逐段语音`,
          pct: 64
        };
      }
      return {
        title: 'STANDARD',
        badge: '标准链路',
        desc: `超时 ${c.timeout || 60}s · 重试 ${c.max_retries ?? 2} 次`,
        pct: 48
      };
    });

    const healthState = computed(() => {
      const st = logStats.value;
      const health = st.health || 'healthy';
      const errCount = Number(st.error_count) || 0;
      const warnCount = Number(st.warn_count) || 0;
      const polishWarns = Number(st.polish_warn_count) || 0;
      const totalSynth = Number(st.total_synth) || 0;

      if (health === 'error') {
        const latest = st.last_error;
        return {
          key: 'error',
          badge: `ALERT · ${errCount} ERR`,
          deckTitle: '声学合成链路检测到异常，建议立即核查日志',
          radarLabel: 'ALERT',
          radarPct: 28,
          noticeText: latest
            ? `${latest.ts ? latest.ts.slice(11, 19) + ' ' : ''}${latest.error || latest.msg}`
            : `近 24h 记录到 ${errCount} 条合成错误`
        };
      }
      if (health === 'degraded') {
        const latest = st.last_warn || st.last_error;
        const reason = polishWarns > 0
          ? `含 ${polishWarns} 条润色超时/异常告警`
          : `近 24h 含 ${warnCount} 条告警 / ${errCount} 条错误`;
        return {
          key: 'degraded',
          badge: `WARN · ${warnCount + errCount}`,
          deckTitle: '主链路在线，近期存在告警信号待关注',
          radarLabel: 'WARN',
          radarPct: 68,
          noticeText: latest
            ? `${reason} · 最近：${latest.error || latest.msg}`
            : reason
        };
      }
      return {
        key: 'healthy',
        badge: totalSynth > 0 ? `NOMINAL · ${totalSynth} 次` : 'NOMINAL',
        deckTitle: '声学合成主链路稳定，双通道档案路由待命中',
        radarLabel: studioStore.bridgeOnline ? 'ONLINE' : 'OFFLINE',
        radarPct: studioStore.bridgeOnline ? 100 : 15,
        noticeText: ''
      };
    });

    const telemetryKpi = computed(() => {
      const st = logStats.value;
      const total = Number(st.total_synth) || 0;
      const ok = Number(st.ok_synth) || 0;
      const err = Number(st.err_synth) || 0;
      const polishWarn = Number(st.polish_warn_count) || 0;
      const avgMs = Number(st.avg_ms) || 0;
      const rate = st.success_rate;

      if (total > 0) {
        return {
          num: `${rate ?? 100}%`,
          unit: `${total} 次 · 均 ${formatDuration(avgMs)}`,
          desc: `成功 ${ok} · 失败 ${err} · 润色告警 ${polishWarn}`,
          pct: Math.max(8, Math.min(100, Number(rate ?? 100))),
          tone: err > 0 ? (healthState.value.key === 'error' ? 'error' : 'warn') : (polishWarn > 0 ? 'warn' : 'ok')
        };
      }
      const errs = Number(st.error_count) || 0;
      const warns = Number(st.warn_count) || 0;
      return {
        num: errs > 0 ? `${errs}` : 'READY',
        unit: errs > 0 ? '条异常' : '24h 待命',
        desc: errs > 0 || warns > 0
          ? `近 24h 含 ${errs} ERROR · ${warns} WARN`
          : 'AstrBot 原生日志已直连 · 暂无合成记录',
        pct: errs > 0 ? 30 : 42,
        tone: errs > 0 ? 'error' : (warns > 0 ? 'warn' : 'ok')
      };
    });

    const subsystems = computed(() => {
      const c = cfg.value;
      return [
        { name: '自动语音 TTS', on: !!c.auto_tts, onLabel: 'ONLINE', offLabel: 'STANDBY' },
        { name: '创作工具 story_tts', on: !!c.creative_enabled, onLabel: 'ONLINE', offLabel: 'STANDBY' },
        { name: 'LLM 音色润色', on: !!c.enable_voice_polish, onLabel: 'ONLINE', offLabel: 'STANDBY' },
        { name: '导演模式 /direct', on: !!studioStore.directorMeta.enabled, onLabel: 'ONLINE', offLabel: 'STANDBY' }
      ];
    });

    function pad2(n) {
      return String(Math.max(0, Number(n) || 0)).padStart(2, '0');
    }

    function profileMetaLine(p) {
      const badges = profileCardBadges(p).map(m => m.toUpperCase()).join(' · ');
      const usage = Number(p.usage) || 0;
      return `${badges} · ${usage > 0 ? usage + ' 会话' : '未绑定'}`;
    }

    function isPlaying(p) {
      return audioPlayer.playingKey === p.id;
    }

    function isLoading(p) {
      return audioPlayer.loadingKey === p.id;
    }

    function signalBadge(entry) {
      if (entry.kind === 'synth') {
        const mode = MODE_SHORT_LABEL[entry.mode] || String(entry.mode || 'TTS').toUpperCase();
        return entry.ok === false ? `ERR·${mode}` : mode;
      }
      if (entry.kind === 'polish') return 'POLISH';
      if (entry.kind === 'persona') return 'PERSONA';
      if (entry.kind === 'director') return 'DIRECTOR';
      return String(entry.level || 'INFO').slice(0, 6);
    }

    function signalSummary(entry) {
      if (entry.kind === 'synth') {
        const who = entry.profile || entry.voice || shortUid(entry.uid);
        const dur = formatDuration(entry.duration_ms);
        if (entry.ok === false) {
          return `${who} · ${dur} · 失败: ${entry.error || '未知错误'}`;
        }
        const quote = entry.text ? `「${entry.text}」` : '';
        return `${who} · ${dur} ${quote}`.trim();
      }
      return entry.error || entry.msg || '';
    }

    function openLogsTab(tab) {
      router.push({ path: '/logs', query: tab ? { tab } : {} });
    }

    async function syncAll() {
      await refreshCoreTelemetry();
      showSuccess('星港遥测状态已同步');
    }

    return {
      studioStore,
      cfg,
      profiles,
      sessionEntries,
      boundSessionCount,
      boundRatio,
      modeBreakdown,
      activeProfiles,
      streamState,
      healthState,
      telemetryKpi,
      subsystems,
      audioPlayer,
      icon,
      planetSvg,
      pad2,
      profileMetaLine,
      profileSummaryText,
      profileSourceChip,
      isPlaying,
      isLoading,
      playProfilePreview,
      signalBadge,
      signalSummary,
      openLogsTab,
      syncAll
    };
  },
  template: `
<div class="page-container overview-page">
  <div class="top-rail holo-reveal" style="--d:40ms">
    <div>
      <div class="sys-tag">
        <span>SYS.00 // MIMO TTS VOICE STUDIO</span>
        <span class="sys-status" :class="{ warn: !studioStore.bridgeOnline }">
          {{ studioStore.bridgeOnline ? 'BRIDGE READY' : 'LINK STANDBY' }}
        </span>
        <span
          class="sys-status"
          :class="{ warn: healthState.key === 'degraded', danger: healthState.key === 'error' }"
        >
          {{ healthState.badge }}
        </span>
      </div>
      <div class="main-title">星港总览 · 声学星系控制中枢</div>
    </div>
    <div class="rail-actions">
      <button class="cmd-btn mono" @click="syncAll" :disabled="studioStore.syncing">
        <span v-if="studioStore.syncing" class="spinner"></span>
        <span v-else v-html="icon('refresh')"></span>
        SYNC
      </button>
      <router-link to="/synthesis" class="cmd-btn primary mono">OPEN SYNTHESIS →</router-link>
    </div>
  </div>

  <section class="command-deck holo-reveal" :class="'deck-' + healthState.key" style="--d:100ms">
    <div>
      <div class="deck-kicker">CORE ENGINE // {{ (cfg.model || 'mimo-v2.5-tts').toUpperCase() }}</div>
      <div class="deck-title">{{ healthState.deckTitle }}</div>
      <div class="deck-sub">
        当前共加载 {{ profiles.length }} 颗风格档案星球，其中 {{ boundSessionCount }} 个会话已接管独立档案路由，其余会话按全局 {{ cfg.tts_output_mode || 'default' }} 模式输出。
      </div>
      <div class="spec-strip">
        <span class="spec-cell">MODEL<b>{{ cfg.model || 'mimo-v2.5-tts' }}</b></span>
        <span class="spec-cell">MODE<b>{{ cfg.tts_output_mode || 'default' }}</b></span>
        <span class="spec-cell">FORMAT<b>{{ (cfg.audio_format || 'wav').toUpperCase() }}</b></span>
        <span class="spec-cell">AUTO_TTS<b>{{ cfg.auto_tts ? 'ON' : 'OFF' }}</b></span>
      </div>
      <button
        v-if="healthState.noticeText"
        type="button"
        class="deck-alert-bar"
        :class="'is-' + healthState.key"
        @click="openLogsTab('issues')"
      >
        <span class="deck-alert-dot"></span>
        <span class="deck-alert-text">{{ healthState.noticeText }}</span>
        <span class="deck-alert-link">查看排查 →</span>
      </button>
    </div>

    <div class="radar-cluster">
      <svg width="114" height="114" viewBox="0 0 120 120" aria-hidden="true">
        <circle cx="60" cy="60" r="52" stroke="rgba(120,185,255,0.22)" stroke-width="1" stroke-dasharray="2 4" fill="none"/>
        <ellipse cx="60" cy="60" rx="48" ry="20" transform="rotate(-24 60 60)" stroke="rgba(92,225,230,0.36)" stroke-width="1" fill="none"/>
        <ellipse cx="60" cy="60" rx="38" ry="15" transform="rotate(30 60 60)" stroke="rgba(56,189,248,0.28)" stroke-width="1" fill="none"/>
        <path d="M60 60 L104 32 A52 52 0 0 1 112 60 Z" fill="rgba(92,225,230,0.13)">
          <animateTransform attributeName="transform" type="rotate" from="0 60 60" to="360 60 60" dur="7s" repeatCount="indefinite"/>
        </path>
        <circle cx="60" cy="60" r="7" fill="var(--cyan)"/>
        <circle cx="60" cy="60" r="13" stroke="var(--line-hi)" fill="none"/>
        <circle cx="99" cy="41" r="3" fill="var(--ice)"/>
        <circle cx="24" cy="79" r="3" fill="var(--mint)"/>
      </svg>
      <div class="radar-stats">
        <div class="r-row">
          <span>HEALTH</span>
          <span class="v" :class="{ 'v-warn': healthState.key === 'degraded', 'v-err': healthState.key === 'error' }">
            {{ healthState.radarLabel }}
          </span>
          <span class="r-bar"><i :style="{ width: healthState.radarPct + '%' }"></i></span>
        </div>
        <div class="r-row">
          <span>PROFILES</span>
          <span class="v">{{ pad2(profiles.length) }}</span>
          <span class="r-bar"><i :style="{ width: Math.min(100, profiles.length * 14) + '%' }"></i></span>
        </div>
        <div class="r-row">
          <span>SESSIONS</span>
          <span class="v">{{ boundSessionCount }}/{{ sessionEntries.length }}</span>
          <span class="r-bar"><i :style="{ width: boundRatio + '%' }"></i></span>
        </div>
        <div class="r-row">
          <span>DIRECTOR</span>
          <span class="v">{{ studioStore.directorMeta.enabled ? 'ACTIVE' : 'IDLE' }}</span>
          <span class="r-bar"><i :style="{ width: studioStore.directorMeta.enabled ? '85%' : '18%' }"></i></span>
        </div>
      </div>
    </div>
  </section>

  <section class="kpi-grid">
    <div class="kpi-box holo-reveal" style="--d:160ms">
      <div class="kpi-head"><span>ARCHIVE PLANETS</span><span>01</span></div>
      <div class="kpi-num">{{ pad2(profiles.length) }}<small>颗档案</small></div>
      <div class="kpi-desc">{{ modeBreakdown.clone }} clone · {{ modeBreakdown.design }} design · {{ modeBreakdown.sing }} sing</div>
      <div class="kpi-rule"><i :style="{ width: Math.min(100, Math.max(12, profiles.length * 14)) + '%' }"></i></div>
    </div>

    <div class="kpi-box holo-reveal" style="--d:210ms">
      <div class="kpi-head"><span>SESSION ROUTING</span><span>02</span></div>
      <div class="kpi-num">{{ pad2(boundSessionCount) }}<small>/ {{ pad2(sessionEntries.length) }} 会话</small></div>
      <div class="kpi-desc">{{ sessionEntries.length ? boundRatio + '% 会话已绑定独立档案' : '暂无活跃会话记录' }}</div>
      <div class="kpi-rule"><i :style="{ width: Math.max(8, boundRatio) + '%' }"></i></div>
    </div>

    <div class="kpi-box holo-reveal" style="--d:260ms">
      <div class="kpi-head"><span>STREAM PIPELINE</span><span>03</span></div>
      <div class="kpi-num">{{ streamState.title }}<small>{{ streamState.badge }}</small></div>
      <div class="kpi-desc">{{ streamState.desc }}</div>
      <div class="kpi-rule"><i :style="{ width: streamState.pct + '%' }"></i></div>
    </div>

    <div
      class="kpi-box kpi-clickable holo-reveal"
      :class="'kpi-tone-' + telemetryKpi.tone"
      style="--d:310ms"
      role="button"
      tabindex="0"
      @click="openLogsTab(telemetryKpi.tone === 'error' || telemetryKpi.tone === 'warn' ? 'issues' : 'synth')"
      @keydown.enter="openLogsTab(telemetryKpi.tone === 'error' || telemetryKpi.tone === 'warn' ? 'issues' : 'synth')"
    >
      <div class="kpi-head"><span>SYNTH TELEMETRY (24H)</span><span>04</span></div>
      <div class="kpi-num">{{ telemetryKpi.num }}<small>{{ telemetryKpi.unit }}</small></div>
      <div class="kpi-desc">{{ telemetryKpi.desc }}</div>
      <div class="kpi-rule"><i :style="{ width: telemetryKpi.pct + '%' }"></i></div>
    </div>
  </section>

  <section class="lower-grid">
    <div class="hud-panel holo-reveal" style="--d:360ms">
      <div class="hp-head">
        <div class="hp-title">
          <span v-html="icon('planet')"></span>
          活跃风格档案星球（快速试听）
        </div>
        <router-link to="/voices" class="hp-more">ALL PLANETS →</router-link>
      </div>

      <div v-if="activeProfiles.length === 0" class="empty-hint">
        <span>尚未创建风格档案，前往</span>
        <router-link to="/voices" class="btn-link">音色与风格档案 →</router-link>
        <span>创建第一个声线星球</span>
      </div>

      <div v-else class="planet-grid">
        <div
          v-for="p in activeProfiles"
          :key="p.id"
          class="p-slot"
          :class="{ active: isPlaying(p) }"
        >
          <div class="p-head">
            <div v-if="p.avatar_b64" class="p-avatar">
              <img :src="p.avatar_b64" alt="">
            </div>
            <div v-else v-html="planetSvg(p, 'ov')"></div>
            <div class="p-head-info">
              <div class="p-name" :title="p.name || p.id">{{ p.name || p.id }}</div>
              <div class="p-meta">{{ profileMetaLine(p) }}</div>
            </div>
            <span v-if="isPlaying(p)" class="p-playing">PLAYING</span>
          </div>

          <div class="p-desc">{{ profileSummaryText(p) }}</div>

          <div class="p-foot">
            <span class="p-chip" :title="profileSourceChip(p)">{{ profileSourceChip(p) }}</span>
            <button
              type="button"
              class="p-play"
              :class="{ 'is-stop': isPlaying(p) }"
              :disabled="isLoading(p)"
              @click="playProfilePreview(p, 'speak', { globalMode: cfg.tts_output_mode || 'default' })"
            >
              <template v-if="isLoading(p)">合成中…</template>
              <template v-else-if="isPlaying(p)">■ 停止</template>
              <template v-else>▶ 试听</template>
            </button>
          </div>

          <div v-if="isPlaying(p)" class="p-progress">
            <b :style="{ width: audioPlayer.progress + '%' }"></b>
          </div>
        </div>
      </div>
    </div>

    <div class="hud-panel holo-reveal" style="--d:420ms">
      <div class="hp-head">
        <div class="hp-title">
          <span v-html="icon('list')"></span>
          子系统矩阵与信号流
        </div>
        <router-link to="/logs" class="hp-more">LOGS →</router-link>
      </div>

      <div class="matrix-grid">
        <div v-for="item in subsystems" :key="item.name" class="m-cell">
          <span>{{ item.name }}</span>
          <span class="m-badge" :class="item.on ? 'm-on' : 'm-off'">
            {{ item.on ? item.onLabel : item.offLabel }}
          </span>
        </div>
      </div>

      <div v-if="studioStore.recentLogs.length" class="sig-feed">
        <div
          v-for="(entry, i) in studioStore.recentLogs.slice(0, 4)"
          :key="entry.id || i"
          class="sig-row sig-clickable"
          :class="{
            'is-error': entry.level === 'ERROR' || entry.ok === false,
            'is-warn': entry.level === 'WARNING' || entry.level === 'WARN'
          }"
          @click="openLogsTab(entry.ok === false || entry.level === 'ERROR' || entry.level === 'WARNING' ? 'issues' : (entry.kind === 'synth' ? 'synth' : 'all'))"
        >
          <b>{{ signalBadge(entry) }}</b>
          <span :title="signalSummary(entry)">{{ signalSummary(entry) }}</span>
          <em v-if="entry.ts" class="sig-ts">{{ entry.ts.slice(11, 19) }}</em>
        </div>
      </div>
      <div v-else class="sig-feed">
        <div class="sig-row">
          <b>READY</b>
          <span>已直连 AstrBot 原生插件日志，触发一次语音合成后此处将实时呈现信号流</span>
        </div>
      </div>
    </div>
  </section>
</div>
`
};
