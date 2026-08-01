document.addEventListener('DOMContentLoaded', () => {
  // 视图切换
  document.querySelectorAll('.tab').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.tab').forEach(b => b.classList.remove('active'));
      document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
      btn.classList.add('active');
      document.getElementById('view-' + btn.dataset.view).classList.add('active');
      if (btn.dataset.view === 'stats') window.renderStats && renderStats();
    });
  });

  // 主题切换（auto/light/dark 三态循环），持久化到 data.json settings.theme
  async function applyTheme(t) {
    const dark = t === 'dark' || (t === 'auto' && window.matchMedia('(prefers-color-scheme: dark)').matches);
    document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light');
    return t;
  }
  document.getElementById('btn-theme').addEventListener('click', async () => {
    const data = await window.pywebview.api.get_data();
    const cur = data.settings.theme || 'auto';
    const next = { auto: 'light', light: 'dark', dark: 'auto' }[cur];
    await window.pywebview.api.set_theme(next);
    applyTheme(next);
  });
  (async () => {
    try {
      const data = await window.pywebview.api.get_data();
      applyTheme(data.settings.theme || 'auto');
    } catch { applyTheme('auto'); }
  })();
});
