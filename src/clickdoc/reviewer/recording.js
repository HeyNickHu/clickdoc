'use strict';
// Shared by the project list and editor. Recording itself runs in Python.
async function projectRequest(route, data = {}, signal) {
  const response = await fetch(route, {
    signal,
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  const result = await response.json();
  if (!response.ok) throw Error(result.error || '本地服务请求失败');
  return result;
}

async function recordWindow(params) {
  const settings = await recordingOptions(params.position !== undefined);
  if (!settings) return;
  Object.assign(params, settings);
  const dialog = document.createElement('dialog');
  dialog.innerHTML =
    '<h2>录制中</h2><strong></strong><p role="status"></p><div class="buttons"><button hidden>暂停</button><button hidden>撤销上一步</button><button class="primary">停止录制</button></div>';
  dialog.oncancel = (e) => e.preventDefault();
  document.body.append(dialog);
  const [pause, undo, stop] = dialog.querySelectorAll('button');
  let next = 'status';
  for (const [button, action] of [
    [pause, 'pause'],
    [undo, 'undo'],
  ]) {
    button.onclick = () => {
      next = action;
      pause.disabled = undo.disabled = true;
    };
  }
  const info = dialog.querySelector('p');
  let stopping = false;
  function finishing(message) {
    if (dialog.classList.contains('counting')) {
      dialog.classList.remove('counting');
      dialog.querySelector('strong').textContent = '';
    }
    stop.disabled = pause.disabled = undo.disabled = true;
    dialog.querySelector('h2').textContent = '正在结束录制';
    info.textContent = message;
  }
  stop.onclick = () => {
    stopping = true;
    finishing('正在停止录制…');
  };
  const oldTitle = document.title;
  dialog.className = 'recordProgress';
  let job;
  const leave = () => {
    if (job)
      navigator.sendBeacon(
        'stop',
        new Blob([JSON.stringify({ job })], { type: 'application/json' }),
      );
  };
  window.addEventListener('pagehide', leave);
  dialog.showModal();
  try {
    let state = await projectRequest('record', params);
    job = state.job;
    document.title = 'clickdoc · ' + job + ' · 录制中';
    while (!state.done) {
      if (!stopping && !state.finishing) {
        dialog.classList.toggle('paused', !!state.paused);
        dialog.classList.toggle('counting', !!state.countdown);
        stop.textContent = state.countdown ? '取消倒计时' : '停止录制';
        if (!state.elapsed) dialog.querySelector('strong').textContent = state.countdown || '';
        dialog.querySelector('h2').textContent = state.paused
          ? '已暂停'
          : state.elapsed
            ? '录制中'
            : '准备录制';
      }
      if (state.elapsed) {
        pause.hidden = undo.hidden = false;
        pause.disabled = stopping;
        undo.disabled = stopping || !state.count;
        pause.textContent = state.paused ? '继续' : '暂停';
        dialog.querySelector('strong').textContent =
          state.elapsed + ' · ' + state.count + ' 步' + (state.paused ? ' · 已暂停' : '');
      }
      if (state.finishing) finishing(state.message);
      else if (!stopping) info.textContent = state.message;
      await new Promise((resolve) => setTimeout(resolve, stopping || state.finishing ? 120 : 350));
      const action = state.finishing ? 'status' : stopping ? 'stop' : next;
      next = 'status';
      try {
        state = await projectRequest(action, { job });
      } catch (err) {
        if (!(err instanceof TypeError)) throw err;
        info.textContent = '连接中断，正在重新连接本机录制…';
        await new Promise((resolve) => setTimeout(resolve, 500));
        // A lost response might already have paused or undone a step.
        state = await projectRequest(stopping ? 'stop' : 'status', { job });
      }
    }
    if (state.error) throw Error(state.error);
    return state.id;
  } finally {
    window.removeEventListener('pagehide', leave);
    document.title = oldTitle;
    dialog.close();
    dialog.remove();
  }
}

async function recordingStatus() {
  const check = new AbortController();
  const timer = setTimeout(() => check.abort(), 5000);
  try {
    const response = await fetch('desktop', { signal: check.signal });
    if (!response.ok) throw Error();
    return await response.json();
  } catch {
    throw Error('无法读取录制权限，请重新检查或重启 clickdoc。');
  } finally {
    clearTimeout(timer);
  }
}

// Keep the dialog open and the project name intact while the user visits Settings.
function checkRecordingAccess(panel, onReady) {
  const gate = panel.querySelector('.recordAccess');
  const message = gate.querySelector('[role=status]');
  const retry = panel.querySelector('.checkAccess');
  const start = panel.querySelector('[type=submit]');
  const options = panel.querySelector('.recordSetup');
  const actions = gate.querySelectorAll('[data-kind]');
  let checking = false;

  async function refresh(manual = false) {
    if (checking || !panel.open) return;
    checking = retry.disabled = true;
    message.textContent = '正在检查录制权限…';
    try {
      const [{ permissions }, {values}] = await Promise.all([recordingStatus(), projectRequest('settings')]);
      if (!panel.open) return;
      if (permissions.accessibility && permissions.screen) {
        cleanup();
        gate.hidden = retry.hidden = true;
        options.hidden = start.hidden = false;
        onReady(values);
        return;
      }
      for (const button of actions) {
        const granted = permissions[button.dataset.kind];
        button.disabled = granted;
        button.textContent = granted ? '✓ 已允许' : '前往设置';
      }
      gate.querySelector('.accessList').hidden = false;
      const missing = [];
      if (!permissions.accessibility) missing.push('辅助功能');
      if (!permissions.screen) missing.push('屏幕录制');
      message.textContent =
        manual === true
          ? '仍缺少「' + missing.join('」和「') + '」权限，请检查系统设置。'
          : '请在「隐私与安全性」中为 clickdoc 开启以下权限。';
    } catch (err) {
      message.textContent = err.message;
    } finally {
      checking = retry.disabled = false;
    }
  }

  function cleanup() {
    window.removeEventListener('focus', refresh);
  }
  for (const button of actions) {
    button.onclick = async () => {
      try {
        await projectRequest('permission', { kind: button.dataset.kind });
      } catch {
        message.textContent = '无法打开设置，请从系统设置进入「隐私与安全性」。';
      }
    };
  }
  options.hidden = start.hidden = start.disabled = true;
  gate.hidden = retry.hidden = false;
  retry.onclick = () => refresh(true);
  window.addEventListener('focus', refresh);
  panel.addEventListener('close', cleanup, { once: true });
  refresh();
}

function recordingOptions(extra) {
  const panel = document.createElement('dialog');
  panel.id = 'sourcePicker';
  let countdown = 5;
  panel.innerHTML = `<form><h2></h2>
 <input class="recordName" aria-label="项目名称" placeholder="操作指南" maxlength="240" autocomplete="off">
 <section class="recordAccess" hidden>
   <p role="status"></p>
   <div class="accessList" hidden>
     <div><span>辅助功能<small>识别鼠标点击，生成步骤标题</small></span>
       <button type="button" class="outline" data-kind="accessibility">前往设置</button></div>
     <div><span>屏幕录制<small>预览和截取目标窗口</small></span>
       <button type="button" class="outline" data-kind="screen">前往设置</button></div>
     <small>授权后返回此窗口即可继续。若权限未生效，请从菜单栏重新启动 clickdoc。</small>
   </div>
 </section>
 <div class="recordSetup">
 <div class="sources"><button type="button" data-mode="auto"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M12 6a8 8 0 1 0 .01 0M10 2h4M12 2v4m0 8 3-4M18 7l2-2"/></svg>倒计时切换</button><button type="button" data-mode="window"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M5 4h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V6q0-2 2-2M3 9h18M6 6.5h.1M9 6.5h.1"/></svg>指定窗口</button><button type="button" data-mode="screen"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M4 4h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V6q0-2 2-2M12 18v3M8 21h8"/></svg>整个屏幕</button><button type="button" data-mode="region"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M8 4H4v4m12-4h4v4M4 16v4h4m8 0h4v-4M7 12h10M12 7v10"/></svg>自定义区域</button></div>
 <div class="row sourceHint"><span role="status"></span><button type="button" class="link">刷新</button></div>
 <div class="targets"></div>
 <div class="areaBox" hidden><img alt="拖动框选录制区域" draggable="false"><div hidden></div></div>
 <div class="captureOptions row"><label><input type="checkbox" id="floating" checked>悬浮控制条</label><label><input type="checkbox" id="autoTitle">使用控件名称生成标题</label></div>
 <small>本机项目会保留未打码原图。临时录制请使用 clickdoc record --temporary。</small>
 </div>
 <div class="buttons"><button type="button">取消</button><button type="button" class="primary checkAccess" hidden>重新检查</button><button class="primary" type="submit">开始倒计时</button></div></form>`;
  document.body.append(panel);
  const get = (s) => panel.querySelector(s);
  const title = get('.recordName'),
    list = get('.targets'),
    hint = get('.sourceHint [role=status]'),
    submit = get('[type=submit]'),
    reload = get('.sourceHint button'),
    area = get('.areaBox'),
    rect = get('.areaBox div');
  get('h2').textContent = extra ? '补录步骤' : '新建录制';
  title.hidden = extra;
  get('#autoTitle').title = '仅 macOS 可用，无法识别控件时保留 Step 编号';
  let mode,
    chosen,
    box,
    origin,
    attempt = 0,
    settings;
  function point(e) {
    const r = area.getBoundingClientRect();
    const norm = (n) => Math.min(1, Math.max(0, n));
    return [
      Math.round(norm((e.clientX - r.x) / r.width) * chosen.width),
      Math.round(norm((e.clientY - r.y) / r.height) * chosen.height),
    ];
  }
  function update(e) {
    if (!origin || !chosen) return;
    const [x, y] = origin,
      [a, b] = point(e),
      w = Math.abs(a - x),
      h = Math.abs(b - y);
    box = [Math.min(x, a), Math.min(y, b), Math.max(x, a), Math.max(y, b)];
    rect.hidden = false;
    Object.assign(rect.style, {
      left: (100 * box[0]) / chosen.width + '%',
      top: (100 * box[1]) / chosen.height + '%',
      width: (100 * w) / chosen.width + '%',
      height: (100 * h) / chosen.height + '%',
    });
    submit.disabled = w < 32 || h < 32;
    hint.textContent = submit.disabled
      ? '区域至少 32 × 32，请扩大选区'
      : w + ' × ' + h + ' · 区域内跨应用录制';
  }
  area.onpointerdown = (e) => {
    if (!e.isPrimary || e.button !== 0 || !chosen) return;
    e.preventDefault();
    area.setPointerCapture(e.pointerId);
    origin = point(e);
    update(e);
  };
  area.onpointermove = update;
  area.onpointerup = (e) => {
    update(e);
    origin = null;
  };
  area.onpointercancel = () => {
    origin = null;
    box = null;
    rect.hidden = submit.disabled = true;
  };
  function select(target, button) {
    chosen = target;
    box = origin = null;
    rect.hidden = true;
    for (const b of list.children) b.setAttribute('aria-pressed', String(b === button));
    area.hidden = mode !== 'region';
    if (!area.hidden) {
      const img = get('.areaBox img');
      img.onerror = () => {
        if (chosen !== target) return;
        submit.disabled = area.hidden = true;
        hint.textContent = '无法载入屏幕预览，请检查屏幕录制权限后刷新。';
      };
      img.src = target.image;
      hint.textContent = '在屏幕预览上拖动框选。将录制区域内所有可见内容。';
    }
    submit.disabled = !area.hidden;
  }
  let pending;
  async function sources(mode, signal) {
    for (let i = 0; i < 2; i++) {
      try {
        return await projectRequest('sources', { mode }, signal);
      } catch (err) {
        if (signal.aborted) throw Error('读取录制来源超时，请刷新或切换到倒计时录制。');
        if (!(err instanceof TypeError)) throw err;
        if (i)
          throw Error(
            '无法连接本地服务。请确认 clickdoc 仍在运行，并从菜单栏或终端重新打开项目库。',
          );
        await new Promise((resolve) => setTimeout(resolve, 250));
      }
    }
  }
  async function show(value) {
    pending?.abort();
    const token = ++attempt;
    mode = value;
    panel.dataset.mode = mode;
    chosen = box = origin = null;
    for (const b of panel.querySelectorAll('[data-mode]'))
      b.setAttribute('aria-pressed', String(b.dataset.mode === mode));
    area.hidden = true;
    get('.areaBox img').removeAttribute('src');
    list.replaceChildren();
    reload.hidden = mode === 'auto';
    submit.disabled = mode !== 'auto';
    if (mode === 'auto') {
      hint.textContent = '开始后请在 ' + countdown + ' 秒内切到要录制的窗口。';
      return;
    }
    hint.textContent = '正在读取本机预览…';
    try {
      pending = new AbortController();
      const request = pending;
      const timer = setTimeout(() => request.abort(), 10000);
      const targets = await sources(mode, request.signal).finally(() => clearTimeout(timer));
      if (attempt !== token || !panel.open) return;
      if (!targets.length) {
        hint.textContent = '没有可用的录制来源，请检查权限后刷新。';
        return;
      }
      hint.textContent =
        mode === 'window'
          ? '选中窗口后，请在 ' + countdown + ' 秒倒计时内切到该窗口。'
          : '将跨应用录制所选屏幕上所有可见内容。';
      for (const target of targets) {
        const b = document.createElement('button'),
          image = new Image(),
          label = document.createElement('span'),
          meta = document.createElement('small');
        b.type = 'button';
        image.loading = 'lazy';
        image.onerror = () => {
          if (token !== attempt) return;
          image.hidden = true;
          meta.textContent = '缩略图不可用 · ' + target.width + ' × ' + target.height;
        };
        if (mode !== 'region') image.src = target.image;
        image.alt = '';
        label.textContent = target.label;
        meta.textContent =
          (target.label === target.app ? '' : target.app + ' · ') +
          target.width +
          ' × ' +
          target.height;
        b.title = target.label;
        b.append(image, label, meta);
        list.append(b);
        b.onclick = () => select(target, b);
      }
      if (targets.length === 1 || mode === 'region') select(targets[0], list.firstChild);
    } catch (err) {
      if (token === attempt) hint.textContent = err.message;
    }
  }
  for (const b of panel.querySelectorAll('[data-mode]')) b.onclick = () => show(b.dataset.mode);
  reload.onclick = () => show(mode);
  get('.buttons [type=button]').onclick = () => panel.close();
  get('form').onsubmit = (e) => {
    e.preventDefault();
    if (submit.disabled || origin) return;
    settings = {
      title: title.value.trim(),
      source: chosen?.key,
      box,
      floating: get('#floating').checked,
      autoTitle: get('#autoTitle').checked,
    };
    panel.close();
  };
  return new Promise((resolve) => {
    panel.onclose = () => {
      pending?.abort();
      attempt++;
      panel.remove();
      resolve(settings);
    };
    panel.dataset.mode = 'auto';
    panel.showModal();
    if (document.body.hasAttribute('data-desktop')) {
      get('.recordSetup > small').textContent = '本机项目会保留未打码原图。';
      checkRecordingAccess(panel, (values) => {
        countdown = values.countdown;
        get('#floating').checked = values.floating;
        get('#autoTitle').checked = values.autoTitle;
        show('auto');
      });
    } else {
      show('auto');
    }
  });
}
