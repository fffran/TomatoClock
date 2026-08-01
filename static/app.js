document.addEventListener('DOMContentLoaded', () => {
  // 视图切换
  document.querySelectorAll('.tab').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.tab').forEach(b => b.classList.remove('active'));
      document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
      btn.classList.add('active');
      document.getElementById('view-' + btn.dataset.view).classList.add('active');
      if (btn.dataset.view === 'stats') window.renderStats && renderStats();
      if (btn.dataset.view === 'settings') loadSettingsIntoForm();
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
  // 设置页主题下拉：改动立即生效并持久化（与顶栏按钮保持一致，保存设置时不再覆盖主题）
  document.getElementById('set-theme').addEventListener('change', async () => {
    const v = document.getElementById('set-theme').value;
    await window.pywebview.api.set_theme(v);
    applyTheme(v);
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
    try {
      const st = await window.pywebview.api.timer_state();
      timeText.textContent = fmt(st.remaining_s);
      const frac = st.total_s > 0 ? st.remaining_s / st.total_s : 0;
      ringProgress.style.strokeDashoffset = String(RING_C * (1 - frac));
      document.querySelectorAll('.mode-tab').forEach(b =>
        b.classList.toggle('active', b.dataset.mode === st.mode));
      btnStart.textContent = st.running ? '暂停' : '开始';
      roundText.textContent = `已完成 ${st.completed_focuses} 轮`;
    } catch { /* 出错时保留上次显示值，避免未处理的 Promise 拒绝 */ }
  }

  btnStart.addEventListener('click', async () => {
    const st = await window.pywebview.api.timer_state();
    if (st.running) await window.pywebview.api.timer_pause();
    else await window.pywebview.api.timer_start();
    refreshTimer();
  });
  btnSkip.addEventListener('click', async () => { await window.pywebview.api.timer_skip(); refreshTimer(); });
  btnReset.addEventListener('click', async () => { await window.pywebview.api.timer_reset(); refreshTimer(); });

  // 计时页非激活时停止轮询，减少无谓的 bridge 调用
  setInterval(() => {
    const v = document.getElementById('view-timer');
    if (v && !v.classList.contains('active')) return;
    refreshTimer();
  }, 500);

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

  // 当前任务徽章：跟随 data.currentTaskId（计时页顶部）
  async function updateCurrentTaskBadge() {
    const el = document.getElementById('badge-task');
    if (!el) return;
    const data = await window.pywebview.api.get_data();
    const task = (data.tasks || []).find(t => t.id === data.currentTaskId);
    document.getElementById('badge-task').textContent =
      task ? `当前任务：${task.title}` : '当前任务：无';
  }

  async function renderTasks() {
    const data = await window.pywebview.api.get_data();
    taskList.innerHTML = '';
    data.tasks.forEach(t => {
      const li = document.createElement('li');
      li.className = 'task-item' + (t.done ? ' done' : '') +
        (data.currentTaskId === t.id ? ' selected' : '');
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
        const d = await window.pywebview.api.get_data();
        if (d.currentTaskId === t.id) d.currentTaskId = null;  // 删除当前任务时清空选中
        d.tasks = d.tasks.filter(x => x.id !== t.id);
        await window.pywebview.api.save_data(d);
        renderTasks();
        updateCurrentTaskBadge();
      });
      // 点行选中/取消为当前任务；点勾选/删除按钮时忽略（e.target 判断）
      li.addEventListener('click', async (e) => {
        if (e.target.closest('.task-check') || e.target.closest('.task-del')) return;
        const d = await window.pywebview.api.get_data();
        d.currentTaskId = (d.currentTaskId === t.id) ? null : t.id;
        await window.pywebview.api.save_data(d);
        renderTasks();
        updateCurrentTaskBadge();
      });
      const parts = [check, title, meta];
      if (data.currentTaskId === t.id) {
        const mark = document.createElement('span');
        mark.className = 'task-current';
        mark.textContent = '▶ 当前';
        parts.push(mark);
      }
      parts.push(del);
      li.append(...parts);
      taskList.appendChild(li);
    });
    await updateCurrentTaskBadge();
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

  // ---- 统计页：数据聚合 + SVG 折线图（视图切换时调用）----
  window.renderStats = async () => {
    const data = await window.pywebview.api.get_data();
    const stats = data.stats || {};
    const now = new Date();
    const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
    const today = iso(now);

    // 本周一（周一起算）
    const monday = new Date(now); monday.setDate(now.getDate() - ((now.getDay() + 6) % 7));
    const mondayIso = iso(monday);
    let weekCount = 0;
    for (const [k, v] of Object.entries(stats)) { if (k >= mondayIso && k <= today) weekCount += v; }

    document.getElementById('st-today').textContent = stats[today] || 0;
    document.getElementById('st-week').textContent = weekCount;
    document.getElementById('st-total').textContent = data.totalPomodoros || 0;
    document.getElementById('st-streak').textContent = data.streak || 0;

    // 近 7 天
    const days = [];
    for (let i = 6; i >= 0; i--) {
      const d = new Date(now); d.setDate(now.getDate() - i); days.push(iso(d));
    }
    const values = days.map(k => stats[k] || 0);

    // 完成度与较上周
    const goal = (data.settings && data.settings.weeklyGoal) || 1;
    document.getElementById('st-goal').textContent =
      `本周完成度 ${Math.min(100, Math.round(100 * weekCount / goal))}%（目标 ${goal}）`;
    const lastMonday = new Date(monday); lastMonday.setDate(monday.getDate() - 7);
    const lastMondayIso = iso(lastMonday);
    let lastWeek = 0;
    for (const [k, v] of Object.entries(stats)) { if (k >= lastMondayIso && k < mondayIso) lastWeek += v; }
    const delta = lastWeek > 0 ? Math.round(100 * (weekCount - lastWeek) / lastWeek) : 0;
    document.getElementById('st-wow').textContent =
      lastWeek > 0 ? `较上周 ${delta >= 0 ? '↑' : '↓'} ${Math.abs(delta)}%` : '较上周 —';

    // 折线图（SVG，面积渐变 + 数据点 + 值标签）
    const svg = document.getElementById('line-chart');
    const W = 600, H = 220, PAD = 30;
    const maxV = Math.max(1, ...values);
    const pts = values.map((v, i) => {
      const x = PAD + i * ((W - 2 * PAD) / (values.length - 1));
      const y = H - PAD - (v / maxV) * (H - 2 * PAD);
      return [x, y];
    });
    const line = pts.map(p => p.join(',')).join(' ');
    const area = `M${pts[0][0]},${H - PAD} L` + pts.map(p => p.join(',')).join(' L') + ` L${pts[pts.length - 1][0]},${H - PAD} Z`;
    const color = getComputedStyle(document.documentElement).getPropertyValue('--primary-100').trim();
    const grid = [0.25, 0.5, 0.75, 1].map(f => {
      const y = H - PAD - f * (H - 2 * PAD);
      return `<line x1="${PAD}" y1="${y}" x2="${W - PAD}" y2="${y}" stroke="var(--bg-300)" stroke-width="1" opacity=".5"/>`;
    }).join('');
    const dots = pts.map(([x, y], i) =>
      `<circle cx="${x}" cy="${y}" r="5" fill="var(--card)" stroke="${color}" stroke-width="2.5"/>
       <text x="${x}" y="${y - 10}" text-anchor="middle" font-size="12" fill="var(--text-200)">${values[i]}</text>`).join('');
    const labels = days.map((d, i) => {
      const x = pts[i][0];
      return `<text x="${x}" y="${H - 8}" text-anchor="middle" font-size="11" fill="var(--text-200)" opacity=".7">${d.slice(5)}</text>`;
    }).join('');
    svg.innerHTML = `
      <defs><linearGradient id="lg" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="${color}" stop-opacity=".30"/>
        <stop offset="100%" stop-color="${color}" stop-opacity=".02"/>
      </linearGradient></defs>
      ${grid}
      <path d="${area}" fill="url(#lg)"/>
      <polyline points="${line}" fill="none" stroke="${color}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>
      ${dots}${labels}`;
  };

  // ---- 设置页：加载/保存 + 通知 + 声音播放 ----
  async function loadSettingsIntoForm() {
    const data = await window.pywebview.api.get_data();
    const s = data.settings;
    document.getElementById('set-focus').value = s.focus;
    document.getElementById('set-short').value = s.short;
    document.getElementById('set-long').value = s.long;
    document.getElementById('set-cycles').value = s.cycles;
    document.getElementById('set-goal').value = s.weeklyGoal;
    document.getElementById('set-sound').checked = !!s.sound;
    document.getElementById('set-auto').checked = !!s.autoStartNext;
    document.getElementById('set-theme').value = s.theme || 'auto';
    document.getElementById('sound-name').textContent = s.customSoundPath || '内置 chime.wav';
  }

  document.getElementById('btn-save-settings').addEventListener('click', async () => {
    const data = await window.pywebview.api.get_data();
    const s = data.settings;
    s.focus = Number(document.getElementById('set-focus').value) || 25;
    s.short = Number(document.getElementById('set-short').value) || 5;
    s.long = Number(document.getElementById('set-long').value) || 15;
    s.cycles = Number(document.getElementById('set-cycles').value) || 4;
    s.weeklyGoal = Number(document.getElementById('set-goal').value) || 35;
    s.sound = document.getElementById('set-sound').checked;
    s.autoStartNext = document.getElementById('set-auto').checked;
    // 注意：theme 不在此处保存——由顶栏 ◐ 或设置页主题下拉的 onchange 单独 set_theme 持久化，
    // 避免用陈旧的 select 值把用户已切换的主题回退
    data.settings = s;
    await window.pywebview.api.save_data(data);
    // 通知 Python 使用新设置（重置计时引擎基于新时长的状态）
    await window.pywebview.api.apply_settings();
    applyTheme(s.theme);
  });

  // 声音播放：自定义路径经 read_sound 转成 data: URL（WebView2 会拦截 file://），
  // 读取失败或无法播放时静默回退内置 chime.wav；回退只触发一次
  window.playChime = async () => {
    const data = await window.pywebview.api.get_data();
    if (!data.settings.sound) return;
    let fired = false;
    const builtin = () => {
      if (fired) return;
      fired = true;
      try { new Audio('chime.wav').play().catch(() => {}); } catch { /* 静默 */ }
    };
    const src = data.settings.customSoundPath || 'chime.wav';
    if (data.settings.customSoundPath) {
      const dataUrl = await window.pywebview.api.read_sound(src);
      if (!dataUrl) { builtin(); return; }
      const a = new Audio(dataUrl);
      a.onerror = builtin;
      a.play().catch(builtin);
    } else {
      builtin();
    }
  };
  document.getElementById('btn-play-sound').addEventListener('click', () => playChime());
  document.getElementById('btn-choose-sound').addEventListener('click', async () => {
    const p = await window.pywebview.api.choose_sound();
    if (p) {
      const data = await window.pywebview.api.get_data();
      data.settings.customSoundPath = p;
      await window.pywebview.api.save_data(data);
      document.getElementById('sound-name').textContent = p;
    }
  });

  // 系统通知（best-effort），失败回退应用内弹窗
  window.systemNotify = async (title, body) => {
    try {
      if ('Notification' in window && Notification.permission === 'granted') {
        new Notification(title, { body });
        return;
      }
    } catch { /* fall through */ }
    const box = document.createElement('div');
    box.className = 'toast';
    box.innerHTML = `<strong>${title}</strong> ${body}`;
    document.body.appendChild(box);
    setTimeout(() => box.remove(), 4000);
  };

  window.onTimerCompleted = async (evt) => {
    if (evt.type === 'focus_completed') {
      await systemNotify('🍅 专注完成', `已完成 ${evt.completed_focuses} 轮，休息一下吧`);
      await playChime();
      const data = await window.pywebview.api.get_data();
      const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
      const today = iso(new Date());
      document.getElementById('badge-today').textContent = `今日 ${data.stats[today] || 0} 🍅`;
    } else {
      await systemNotify('🌿 休息结束', '开始下一轮专注吧');
      await playChime();
    }
    await refreshTimer();
    const data = await window.pywebview.api.get_data();
    if (data.settings.autoStartNext) await window.pywebview.api.timer_start();
    refreshTimer();
  };
  loadSettingsIntoForm();

  // 置顶按钮（Task 8 接线）
  const btnPin = document.getElementById('btn-pin');
  btnPin.addEventListener('click', async () => {
    const pinned = await window.pywebview.api.toggle_on_top();
    btnPin.style.opacity = pinned ? '1' : '0.5';
  });
});
