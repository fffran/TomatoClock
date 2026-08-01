// static/mini.js
const mTime = document.getElementById('m-time');
const mMode = document.getElementById('m-mode');
const mProg = document.getElementById('m-progress');
const mToggle = document.getElementById('m-toggle');
const RING_C = 2 * Math.PI * 52;

function fmt(s) {
  const m = String(Math.floor(s / 60)).padStart(2, '0');
  const sec = String(s % 60).padStart(2, '0');
  return `${m}:${sec}`;
}
const MODE_CN = { focus: '专注', short: '短休', long: '长休' };

async function refresh() {
  const st = await window.pywebview.api.timer_state();
  mTime.textContent = fmt(st.remaining_s);
  mMode.textContent = MODE_CN[st.mode];
  const frac = st.total_s > 0 ? st.remaining_s / st.total_s : 0;
  mProg.style.strokeDashoffset = String(RING_C * (1 - frac));
  mToggle.textContent = st.running ? '暂停' : '开始';
  const theme = st.theme || 'auto';
  const dark = theme === 'dark' || (theme === 'auto' && window.matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light');
}
mToggle.addEventListener('click', async () => {
  const st = await window.pywebview.api.timer_state();
  if (st.running) await window.pywebview.api.timer_pause();
  else await window.pywebview.api.timer_start();
  refresh();
});
document.getElementById('m-restore').addEventListener('click', () => window.pywebview.api.show_main_window());
setInterval(refresh, 300);
// 完成事件由 Python 推送
window.onTimerCompleted = () => { refresh(); };
refresh();
