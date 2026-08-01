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

  // ---- 计时页：轮询 + 命令 + 圆环 + 完成回调 ----
  const RING_C = 2 * Math.PI * 124;  // 779.1
  const ringProgress = document.getElementById('ring-progress');
  const timeText = document.getElementById('time-text');
  const roundText = document.getElementById('round-text');
  const btnStart = document.getElementById('btn-start');
  const btnSkip = document.getElementById('btn-skip');
  const btnReset = document.getElementById('btn-reset');

  function fmt(s) {
    const m = String(Math.floor(s / 60)).padStart(2, '0');
    const sec = String(s % 60).padStart(2, '0');
    return `${m}:${sec}`;
  }

  async function refreshTimer() {
    const st = await window.pywebview.api.timer_state();
    timeText.textContent = fmt(st.remaining_s);
    const frac = st.total_s > 0 ? st.remaining_s / st.total_s : 0;
    ringProgress.style.strokeDashoffset = String(RING_C * (1 - frac));
    document.querySelectorAll('.mode-tab').forEach(b =>
      b.classList.toggle('active', b.dataset.mode === st.mode));
    btnStart.textContent = st.running ? '暂停' : '开始';
    roundText.textContent = `已完成 ${st.completed_focuses} 轮`;
  }

  btnStart.addEventListener('click', async () => {
    const st = await window.pywebview.api.timer_state();
    if (st.running) await window.pywebview.api.timer_pause();
    else await window.pywebview.api.timer_start();
    refreshTimer();
  });
  btnSkip.addEventListener('click', async () => { await window.pywebview.api.timer_skip(); refreshTimer(); });
  btnReset.addEventListener('click', async () => { await window.pywebview.api.timer_reset(); refreshTimer(); });

  // 完成回调（Task 7 由 Python 触发）
  window.onTimerCompleted = async (evt) => {
    if (evt.type === 'focus_completed') {
      const data = await window.pywebview.api.get_data();
      document.getElementById('badge-today').textContent = `今日 ${(data.stats[new Date().toISOString().slice(0,10)] || 0)} 🍅`;
    }
    await refreshTimer();
    // 自动开始下一段（设置项，Task 7 接入）
    const data = await window.pywebview.api.get_data();
    if (data.settings.autoStartNext) await window.pywebview.api.timer_start();
    refreshTimer();
  };

  setInterval(refreshTimer, 500);
});
