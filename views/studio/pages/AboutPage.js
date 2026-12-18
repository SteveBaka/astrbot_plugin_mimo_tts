import { apiGet } from '../core/bridge.js';
import { icon } from '../core/icons.js';
import { studioStore } from '../core/store.js';

const { computed, onMounted } = window.Vue;

const FEATURES = [
  '统一风格档案（单轨多模式）',
  '人格助手一键编译音色档案',
  '20 种情感精细控制',
  '9 种内置音色（中英双语）',
  '声音克隆（参考音频管理）',
  '声音设计（文字描述捏声线）',
  '唱歌模式（风格库 / 画面感润色）',
  '自然语言触发唱歌',
  '导演模式（双层常驻 / 一次性）',
  '角色库与进入前快照恢复',
  'API 流式合成 / 平台流式兼容',
  '文本分段 TTS / LLM 语音润色',
  '呼吸声 / 重音 / 笑声 / 停顿',
  '方言口音 / 音量控制',
  '多格式输出（WAV / MP3 / OGG）',
  'Per-chat 独立配置与档案引用同步'
];

export const AboutPage = {
  setup() {
    const version = computed(() => studioStore.pluginVersion || 'unknown');

    onMounted(async () => {
      if (!studioStore.pluginVersion) {
        const res = await apiGet('health');
        if (res && res.version) {
          studioStore.pluginVersion = String(res.version);
          studioStore.bridgeOnline = res.status === 'ok';
        }
      }
    });

    return { version, features: FEATURES, icon };
  },
  template: `
<div class="page-container about-page">
  <div class="top-rail holo-reveal" style="--d:30ms">
    <div>
      <div class="sys-tag">
        <span>SYS.06 // SYSTEM MANIFEST</span>
        <span class="sys-status">{{ version }}</span>
      </div>
      <div class="main-title">关于系统</div>
    </div>
  </div>

  <div class="hud-panel holo-reveal" style="--d:80ms">
    <div class="about-hero">
      <div class="about-logo">
        <img src="./logo.png" alt="MiMO TTS Voice Studio">
      </div>
      <div>
        <div class="deck-kicker">ASTRBOT PLUGIN VIEW // VOICE STUDIO</div>
        <div class="deck-title" style="font-size:18px;">MiMO TTS Voice Studio</div>
        <div class="deck-sub" style="margin-top:4px;">
          astrbot_plugin_mimo_tts · 插件版本 <strong style="color:var(--cyan);font-family:var(--mono);">{{ version }}</strong>
        </div>
        <div class="hint-text" style="margin-top:6px;">
          调用 MiMO-V2.5-TTS 系列模型，为 AstrBot 提供风格档案、人格驱动、导演调度与多模式语音合成能力。
        </div>
      </div>
    </div>
  </div>

  <div class="hud-panel holo-reveal" style="--d:140ms">
    <div class="hp-head">
      <div class="hp-title"><span v-html="icon('sparkles')"></span> 核心能力矩阵</div>
    </div>
    <div class="feature-chips">
      <span v-for="f in features" :key="f" class="feature-chip">{{ f }}</span>
    </div>
  </div>

  <div class="hud-panel holo-reveal" style="--d:200ms">
    <div class="hp-head">
      <div class="hp-title"><span v-html="icon('link')"></span> 项目链接</div>
    </div>
    <div class="inline-row" style="justify-content:space-between;">
      <a
        href="https://github.com/SteveBaka/astrbot_plugin_mimo_tts"
        target="_blank"
        rel="noopener noreferrer"
        class="cmd-btn primary"
      >
        <span v-html="icon('github')"></span> GitHub 仓库
      </a>
      <span class="hint-text" style="font-family:var(--mono);">MiMO TTS Voice Studio · Crafted by unsuited_</span>
    </div>
  </div>
</div>
`
};
