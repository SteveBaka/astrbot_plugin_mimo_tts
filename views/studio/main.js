import { applyTheme, getBridge, waitForBridge } from './core/bridge.js';
import { createCosmosController } from './core/cosmos.js';
import { icon } from './core/icons.js';
import { refreshCoreTelemetry, studioStore } from './core/store.js';
import { stopPreviewAudio, toastState } from './core/utils.js';

import { OverviewPage } from './pages/OverviewPage.js';
import { SynthesisPage } from './pages/SynthesisPage.js';
import { VoicesPage } from './pages/VoicesPage.js';
import { ConfigPage } from './pages/ConfigPage.js';
import { SessionsPage } from './pages/SessionsPage.js';
import { LogsPage } from './pages/LogsPage.js';
import { AboutPage } from './pages/AboutPage.js';

const { createApp, ref, computed, onMounted, onBeforeUnmount } = window.Vue;
const { createRouter, createWebHashHistory } = window.VueRouter;

const NAV_ITEMS = [
  { path: '/', label: '星港总览', shortLabel: '总览', code: '00', ic: 'overview' },
  { path: '/synthesis', label: '合成工作台', shortLabel: '合成', code: '01', ic: 'microphone' },
  { path: '/voices', label: '音色与风格档案', shortLabel: '音色', code: '02', ic: 'planet' },
  { path: '/config', label: '引擎配置', shortLabel: '配置', code: '03', ic: 'settings' },
  { path: '/sessions', label: '会话绑定', shortLabel: '会话', code: '04', ic: 'messages' },
  { path: '/logs', label: '运行日志', shortLabel: '日志', code: '05', ic: 'list' },
  { path: '/about', label: '关于系统', shortLabel: '关于', code: '06', ic: 'info-circle' }
];

const NAV_ORDER = Object.fromEntries(NAV_ITEMS.map((item, idx) => [item.path, idx]));

const App = {
  setup() {
    const isDark = ref(true);
    const isMobile = ref(window.innerWidth < 768);
    const mainContentRef = ref(null);
    const transitionName = ref('warp-forward');
    const warpSeq = ref(0);
    const warpDir = ref(1);
    let unsubContext = null;
    let removeAfterEach = null;

    const versionLabel = computed(() => studioStore.pluginVersion || 'unknown');

    function syncTheme(darkFlag) {
      if (typeof darkFlag !== 'boolean') return;
      isDark.value = darkFlag;
      applyTheme(darkFlag);
    }

    function checkMobile() {
      isMobile.value = window.innerWidth < 768;
    }

    function onPageBeforeEnter() {
      if (mainContentRef.value) {
        mainContentRef.value.scrollTop = 0;
      }
    }

    onMounted(() => {
      checkMobile();
      window.addEventListener('resize', checkMobile);
      removeAfterEach = router.afterEach((to, from) => {
        if (!from || !from.matched || from.matched.length === 0) return;
        if (to.path === from.path) return;
        const fromIdx = NAV_ORDER[from.path] ?? 0;
        const toIdx = NAV_ORDER[to.path] ?? 0;
        const dir = toIdx >= fromIdx ? 1 : -1;
        transitionName.value = dir > 0 ? 'warp-forward' : 'warp-backward';
        warpDir.value = dir;
        warpSeq.value += 1;
        window.dispatchEvent(new CustomEvent('studio:warp', { detail: { dir } }));
      });
      const br = getBridge();
      if (br) {
        if (typeof br.getContext === 'function') {
          const ctx = br.getContext();
          if (ctx && typeof ctx.isDark === 'boolean') syncTheme(ctx.isDark);
        }
        if (typeof br.onContext === 'function') {
          unsubContext = br.onContext(nextCtx => {
            if (nextCtx && typeof nextCtx.isDark === 'boolean') syncTheme(nextCtx.isDark);
          });
        }
      }
    });

    onBeforeUnmount(() => {
      window.removeEventListener('resize', checkMobile);
      if (typeof removeAfterEach === 'function') removeAfterEach();
      if (typeof unsubContext === 'function') unsubContext();
      stopPreviewAudio();
    });

    return {
      isDark,
      isMobile,
      mainContentRef,
      transitionName,
      warpSeq,
      warpDir,
      onPageBeforeEnter,
      navItems: NAV_ITEMS,
      studioStore,
      versionLabel,
      toast: toastState,
      icon
    };
  },
  template: `
<div id="studio-root" class="bridge-shell">
  <aside class="sidebar" v-show="!isMobile">
    <div class="chamfer-box">
      <div class="brand-row">
        <div class="sb-logo-frame"><img src="./logo.png" alt="MiMO TTS"></div>
        <div>
          <div class="brand-name">MiMO TTS</div>
          <div class="brand-sub">VOICE STUDIO</div>
        </div>
      </div>
    </div>

    <div class="chamfer-box nav-list">
      <router-link v-for="item in navItems" :key="item.path" :to="item.path" class="nav-item">
        <span class="nav-icon" v-html="icon(item.ic)"></span>
        <span>{{ item.label }}</span>
        <span class="nav-code">{{ item.code }}</span>
      </router-link>
    </div>

    <div class="sb-telemetry">
      <span class="sb-link-state">
        <i class="live-dot" :class="{ warn: !studioStore.bridgeOnline }"></i>
        {{ studioStore.bridgeOnline ? 'LINK ONLINE' : 'LINK STANDBY' }}
      </span>
      <span :title="'插件版本 ' + versionLabel">{{ versionLabel }}</span>
    </div>
  </aside>

  <main class="main-content" ref="mainContentRef">
    <router-view v-slot="{ Component, route }">
      <transition :name="transitionName" mode="out-in" @before-enter="onPageBeforeEnter">
        <component :is="Component" :key="route.path" />
      </transition>
    </router-view>
  </main>

  <div
    v-if="warpSeq > 0"
    :key="warpSeq"
    class="warp-hud-fx"
    :class="warpDir > 0 ? 'is-forward' : 'is-backward'"
    aria-hidden="true"
  >
    <div class="warp-beam"></div>
    <div class="warp-sweep"></div>
  </div>

  <teleport to="body">
    <transition name="toast">
      <div v-if="toast.visible" class="toast" :class="'toast-' + toast.type">
        <span v-html="icon(toast.type === 'error' ? 'alert-circle' : 'circle-check')"></span>
        <span>{{ toast.message }}</span>
      </div>
    </transition>
  </teleport>

  <nav class="mobile-bar" v-show="isMobile">
    <router-link v-for="item in navItems" :key="item.path" :to="item.path" class="mobile-link">
      <span v-html="icon(item.ic)"></span>
      <span>{{ item.shortLabel }}</span>
    </router-link>
  </nav>
</div>
`
};

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', component: OverviewPage },
    { path: '/synthesis', component: SynthesisPage },
    { path: '/voices', component: VoicesPage },
    { path: '/config', component: ConfigPage },
    { path: '/sessions', component: SessionsPage },
    { path: '/logs', component: LogsPage },
    { path: '/about', component: AboutPage },
    { path: '/:pathMatch(.*)*', redirect: '/' }
  ]
});

async function bootstrap() {
  const cosmos = createCosmosController();

  const br = await waitForBridge();
  if (br && typeof br.getContext === 'function') {
    const ctx = br.getContext();
    if (ctx && typeof ctx.isDark === 'boolean') {
      applyTheme(ctx.isDark);
    }
  }
  cosmos.setProgress(0.32);

  await refreshCoreTelemetry(p => cosmos.setProgress(p));

  const app = createApp(App);
  app.use(router);
  app.config.globalProperties.icon = icon;
  app.mount('#app');

  cosmos.complete();
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', bootstrap);
} else {
  bootstrap();
}
