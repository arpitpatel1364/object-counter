/* ── OBT Counter — Core JS ─────────────────────────────────────────────── */

// Clock
(function () {
  const el = document.getElementById('current-time');
  if (!el) return;
  const update = () => {
    const now = new Date();
    el.textContent = now.toLocaleTimeString('en-US', { hour12: false });
  };
  update();
  setInterval(update, 1000);
})();

// Health check
(function () {
  const pill = document.getElementById('system-status');
  const txt = document.getElementById('status-text');
  if (!pill) return;
  const check = async () => {
    try {
      const r = await fetch('/health');
      const d = await r.json();
      txt.textContent = `Online · ${d.active_cameras} cam${d.active_cameras !== 1 ? 's' : ''}`;
      pill.style.borderColor = '';
    } catch {
      txt.textContent = 'Offline';
      pill.style.borderColor = 'var(--red)';
      pill.querySelector('.pulse').style.background = 'var(--red)';
    }
  };
  check();
  setInterval(check, 8000);
})();

// ── Helpers ──────────────────────────────────────────────────────────────────

const API = {
  async get(url) {
    const r = await fetch(url);
    if (!r.ok) throw new Error(await r.text());
    return r.json();
  },
  async post(url, data) {
    const r = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    if (!r.ok) throw new Error(await r.text());
    return r.json();
  },
  async put(url, data) {
    const r = await fetch(url, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    if (!r.ok) throw new Error(await r.text());
    return r.json();
  },
  async del(url) {
    const r = await fetch(url, { method: 'DELETE' });
    if (!r.ok) throw new Error(await r.text());
    return r.json();
  },
};

function showAlert(container, type, msg) {
  if (!container) return;
  const el = document.createElement('div');
  el.className = `alert alert-${type}`;
  const icon = type === 'success'
    ? '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>'
    : '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>';
  el.innerHTML = `${icon}<span>${msg}</span>`;
  container.prepend(el);
  setTimeout(() => el.remove(), 4000);
}

function openModal(id) {
  const m = document.getElementById(id);
  if (m) m.classList.add('open');
}
function closeModal(id) {
  const m = document.getElementById(id);
  if (m) m.classList.remove('open');
}

// Close modal on overlay click or Escape key
document.querySelectorAll('.modal-overlay').forEach(overlay => {
  overlay.addEventListener('click', e => {
    if (e.target === overlay) overlay.classList.remove('open');
  });
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') {
    document.querySelectorAll('.modal-overlay.open').forEach(m => m.classList.remove('open'));
  }
});

// Chart defaults
if (window.Chart) {
  Chart.defaults.color = '#a0a0a0';
  Chart.defaults.borderColor = 'rgba(255,255,255,0.08)';
  Chart.defaults.font.family = '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif';
}

// ── Number formatting ─────────────────────────────────────────────────────────
function fmt(n) {
  if (n === undefined || n === null) return '0';
  if (n >= 1000000) return (n / 1000000).toFixed(1) + 'M';
  if (n >= 1000) return (n / 1000).toFixed(1) + 'K';
  return String(n);
}

window.OBT = { API, showAlert, openModal, closeModal, fmt };

