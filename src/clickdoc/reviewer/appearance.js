// Runs before first paint, including in a nonpersistent desktop web view.
(() => {
  'use strict';
  const root = document.documentElement;
  const persistent = root.hasAttribute('data-appearance');
  const media = matchMedia('(prefers-color-scheme: dark)');
  const key = 'clickdoc-appearance';
  const names = { light: '浅色', dark: '深色', system: '跟随系统' };
  let mode = root.dataset.appearance || 'system';
  try {
    const cached = sessionStorage.getItem(key);
    if (!persistent && Object.hasOwn(names, cached)) mode = cached;
  } catch {
    /* Storage can be disabled in a private browser. */
  }

  function apply() {
    root.dataset.tone = mode === 'system' ? (media.matches ? 'dark' : 'light') : mode;
    root.dataset.appearance = mode;
  }
  apply();
  media.addEventListener('change', apply);
  document.addEventListener('DOMContentLoaded', () => {
    const host = document.querySelector('.appearance');
    host.innerHTML = `<button id="appearanceToggle" aria-label="切换外观" aria-expanded="false" aria-controls="appearancePanel">
      <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path fill="currentColor" stroke="none" d="M12 3a9 9 0 0 1 0 18Z"/></svg>
      <span>外观</span></button>
      <div id="appearancePanel" role="group" aria-label="应用外观" hidden>
        <strong>外观</strong>
        <div class="choices"></div><small role="alert" hidden>未能保存外观，请重试。</small>
      </div>`;
    const toggle = host.firstElementChild;
    const panel = host.lastElementChild;
    const error = panel.querySelector('small');
    const buttons = Object.entries(names).map(([value, label]) => {
      const button = document.createElement('button');
      button.dataset.mode = value;
      button.innerHTML = '<i aria-hidden="true"></i>' + label;
      panel.querySelector('.choices').append(button);
      button.onclick = async () => {
        if (mode === value) return close(true);
        const previous = mode;
        mode = value;
        sync();
        if (persistent) {
          for (const b of buttons) b.disabled = true;
          try {
            const response = await fetch('appearance', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ mode }),
              keepalive: true,
            });
            if (!response.ok) throw Error();
          } catch {
            mode = previous;
            sync();
            error.hidden = false;
            return;
          } finally {
            for (const b of buttons) b.disabled = false;
          }
        }
        try {
          sessionStorage.setItem(key, mode);
        } catch {
          /* Session only. */
        }
        close(true);
      };
      return button;
    });
    function sync() {
      apply();
      toggle.title = '外观 · ' + names[mode];
      for (const b of buttons) b.setAttribute('aria-pressed', b.dataset.mode === mode);
    }
    function close(restore = false) {
      if (panel.hidden) return;
      panel.hidden = true;
      toggle.setAttribute('aria-expanded', 'false');
      if (restore) toggle.focus({ preventScroll: true });
    }
    toggle.onclick = () => {
      if (!panel.hidden) return close();
      panel.hidden = false;
      error.hidden = true;
      toggle.setAttribute('aria-expanded', 'true');
      const anchor = toggle.getBoundingClientRect();
      panel.style.left =
        Math.max(
          8,
          Math.min(innerWidth - panel.offsetWidth - 10, anchor.right - panel.offsetWidth),
        ) + 'px';
      panel.style.top = anchor.bottom + 7 + 'px';
      buttons.find((b) => b.dataset.mode === mode).focus({ preventScroll: true });
    };
    host.addEventListener('keydown', (e) => {
      if (panel.hidden) return;
      e.stopPropagation();
      if (e.key === 'Escape') close(true);
      if (['ArrowLeft', 'ArrowRight'].includes(e.key)) {
        e.preventDefault();
        const index = buttons.indexOf(document.activeElement);
        buttons[(index + (e.key === 'ArrowLeft' ? 2 : 1)) % 3].focus();
      }
    });
    document.addEventListener('pointerdown', (e) => {
      if (!host.contains(e.target)) close();
    });
    document.addEventListener('focusin', (e) => {
      if (!host.contains(e.target)) close();
    });
    window.addEventListener('resize', () => close());
    window.addEventListener('scroll', () => close(), { passive: true });
    window.addEventListener('pageshow', (e) => {
      if (!e.persisted) return;
      try {
        const cached = sessionStorage.getItem(key);
        if (Object.hasOwn(names, cached)) {
          mode = cached;
          sync();
        }
      } catch {
        /* Respect the initial server preference. */
      }
    });
    sync();
  });
})();
