export function getBridge() {
  return window.AstrBotPluginView || window.AstrBotPluginPage || null;
}

export function plainClone(value) {
  if (value === undefined || value === null) return value;
  if (typeof value !== 'object') return value;
  return JSON.parse(JSON.stringify(value));
}

export function applyTheme(isDark) {
  const dark = isDark !== false;
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  return dark;
}

export async function waitForBridge(maxRetries = 30, intervalMs = 50) {
  let retries = 0;
  while (!getBridge() && retries < maxRetries) {
    await new Promise(resolve => setTimeout(resolve, intervalMs));
    retries += 1;
  }
  const br = getBridge();
  if (br && typeof br.ready === 'function') {
    await br.ready();
  }
  return br;
}

export async function apiGet(endpoint, params) {
  const br = getBridge();
  if (!br) return null;
  try {
    return await br.apiGet(endpoint, params ? plainClone(params) : undefined);
  } catch (e) {
    console.error('[Studio] GET ' + endpoint, e);
    return null;
  }
}

export async function apiPost(endpoint, body) {
  const br = getBridge();
  if (!br) return null;
  try {
    // 宿主桥通过 postMessage 克隆参数，需剥离 Vue reactive Proxy
    return await br.apiPost(endpoint, body ? plainClone(body) : {});
  } catch (e) {
    console.error('[Studio] POST ' + endpoint, e);
    return null;
  }
}

export async function apiUpload(endpoint, file) {
  const br = getBridge();
  if (!br) return null;
  try {
    return await br.upload(endpoint, file);
  } catch (e) {
    console.error('[Studio] UPLOAD ' + endpoint, e);
    return null;
  }
}
