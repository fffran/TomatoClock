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

  // ---- 任务页：CRUD + 持久化 ----
  const taskList = document.getElementById('task-list');
  const taskTitle = document.getElementById('task-title');
  const taskEst = document.getElementById('task-est');

  function uid() { return Date.now().toString(36) + Math.random().toString(36).slice(2, 7); }

  async function saveTasks(tasks) {
    const data = await window.pywebview.api.get_data();
    data.tasks = tasks;
    await window.pywebview.api.save_data(data);
    renderTasks();
  }

  async function renderTasks() {
    const data = await window.pywebview.api.get_data();
    taskList.innerHTML = '';
    data.tasks.forEach(t => {
      const li = document.createElement('li');
      li.className = 'task-item' + (t.done ? ' done' : '');
      const check = document.createElement('div');
      check.className = 'task-check';
      check.addEventListener('click', async () => {
        t.done = !t.done;
        await saveTasks(data.tasks);
      });
      const title = document.createElement('span');
      title.className = 'task-title';
      title.textContent = t.title;
      const meta = document.createElement('span');
      meta.className = 'task-meta';
      meta.textContent = `🍅 ${t.pomodoros}/${t.estimated || '∞'}`;
      const del = document.createElement('button');
      del.className = 'task-del';
      del.textContent = '✕';
      del.addEventListener('click', async () => {
        await saveTasks(data.tasks.filter(x => x.id !== t.id));
      });
      li.append(check, title, meta, del);
      taskList.appendChild(li);
    });
  }

  document.getElementById('btn-add-task').addEventListener('click', async () => {
    const title = taskTitle.value.trim();
    if (!title) return;
    const data = await window.pywebview.api.get_data();
    data.tasks.unshift({
      id: uid(), title, estimated: Number(taskEst.value) || 1,
      done: false, pomodoros: 0, createdAt: new Date().toISOString().slice(0, 10),
    });
    await window.pywebview.api.save_data(data);
    taskTitle.value = '';
    renderTasks();
  });
  renderTasks();
});
