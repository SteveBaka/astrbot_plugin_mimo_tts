import { apiGet } from './bridge.js';

const { reactive } = window.Vue;

export const studioStore = reactive({
  pluginVersion: '',
  bridgeOnline: false,
  syncing: false,
  config: {},
  profiles: [],
  sessions: {},
  logStats: {
    health: 'healthy',
    window_hours: 24,
    total_records: 0,
    total_synth: 0,
    ok_synth: 0,
    err_synth: 0,
    success_rate: null,
    avg_ms: 0,
    warn_count: 0,
    error_count: 0,
    polish_warn_count: 0,
    last_synth: null,
    last_error: null,
    last_warn: null,
    sources: { broker_ok: false, file_ok: false }
  },
  recentLogs: [],
  directorMeta: {
    enabled: false,
    characters_enabled: false,
    scenes: [],
    characters: []
  }
});

export async function refreshCoreTelemetry(onStageProgress) {
  studioStore.syncing = true;
  try {
    const [healthRes, cfgRes] = await Promise.all([
      apiGet('health'),
      apiGet('config')
    ]);
    if (healthRes && healthRes.status === 'ok') {
      studioStore.bridgeOnline = true;
      if (healthRes.version) studioStore.pluginVersion = String(healthRes.version);
    }
    if (cfgRes && cfgRes.config) {
      studioStore.config = cfgRes.config;
    }
    if (typeof onStageProgress === 'function') onStageProgress(0.55);

    const [profRes, sessRes, logStatsRes, logsRes, dirRes] = await Promise.all([
      apiGet('profiles'),
      apiGet('sessions'),
      apiGet('logs/stats', { window_hours: 24 }),
      apiGet('logs', { tab: 'all', limit: 6, window_hours: 24 }),
      apiGet('director/scenes')
    ]);

    if (profRes && Array.isArray(profRes.profiles)) {
      studioStore.profiles = profRes.profiles;
    }
    if (sessRes && sessRes.sessions) {
      studioStore.sessions = sessRes.sessions;
    }
    if (logStatsRes && typeof logStatsRes === 'object') {
      studioStore.logStats = Object.assign({}, studioStore.logStats, logStatsRes);
    }
    if (logsRes && Array.isArray(logsRes.logs)) {
      studioStore.recentLogs = logsRes.logs.slice(0, 5);
    }
    if (dirRes && typeof dirRes === 'object') {
      studioStore.directorMeta = {
        enabled: !!dirRes.enabled,
        characters_enabled: !!dirRes.characters_enabled,
        scenes: dirRes.scenes || [],
        characters: dirRes.characters || []
      };
    }
    if (typeof onStageProgress === 'function') onStageProgress(0.92);
  } finally {
    studioStore.syncing = false;
  }
}
