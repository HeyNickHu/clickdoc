'use strict';
// Loaded only in the bundled app. Keep the project editor and undo history alive.
(() => {
  const library = document.body.classList.contains('library');
  const paths = {
    close: 'M6 6l12 12M6 18L18 6',
    general: 'M4 6h16M4 12h16M4 18h16M8 4v4m8 2v4m-6 2v4',
    capture:
      'M9 3H5a2 2 0 0 0-2 2v4m12-6h4a2 2 0 0 1 2 2v4M3 15v4a2 2 0 0 0 2 2h4m6 0h4a2 2 0 0 0 2-2v-4M7 12a5 5 0 1 0 10 0a5 5 0 1 0-10 0',
    marks: 'M4 16 16 4a3 3 0 0 1 4 4L8 20l-5 1ZM14 6l4 4M4 16l4 4',
    export: 'M12 15V3m-5 5 5-5 5 5M4 12v7a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7',
    keys: 'M4 5h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2M6 9h.1M10 9h.1M14 9h.1M18 9h.1M6 12h.1M10 12h.1M14 12h.1M18 12h.1M8 15h8',
    about: 'M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0M12 11v5M12 8v.1',
    guide: 'M12 6C9 4 5 4 2 5v14c3-1 7-1 10 1 3-2 7-2 10-1V5c-3-1-7-1-10 1v14',
    history: 'M4 11a8 8 0 1 1 2 7M4 5v6h6m2-3v5l3 2',
  };
  const glyph = (name) =>
    '<svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="' +
    paths[name] +
    '"/></svg>';
  const groups = {
    general: '通用',
    capture: '录制',
    marks: '标注',
    export: '导出',
    keys: '快捷键',
    about: '关于',
  };
  const actions = { record: '开始 / 结束录制', pause: '暂停 / 继续录制', undo: '撤销录制步骤' };
  const image = '<img class="appGlyph" alt="" src="app.png">';
  const logo = document.querySelector('.brand > svg');
  if (logo) logo.outerHTML = image;
  const panel = document.createElement('dialog');
  panel.id = 'preferences';
  panel.setAttribute('aria-label', 'ClickDoc 设置');
  const find = (s) => panel.querySelector(s);
  const all = (s) => [...panel.querySelectorAll(s)];

  // The desktop host mirrors the page title. A dialog can open on top of
  // another dialog, so restore the underlying context in opening order.
  // A menu-bar launch with #record can open the picker before this script runs.
  const dialogs = [...document.querySelectorAll('dialog[open]')];
  const section = document.querySelector('#sectionName');
  const titleField = document.querySelector('#title');
  const proof = document.querySelector('#proof');
  function syncWindowTitle() {
    const top = dialogs.at(-1);
    let label;
    if (top === panel) {
      const tab = find('[data-page][aria-pressed=true]')?.dataset.page;
      label = tab === 'about' ? '关于 ClickDoc' : '设置 · ' + groups[tab];
    } else if (top) {
      label = top.querySelector('h2')?.textContent;
    }
    if (!label && library) label = section.textContent;
    if (!label && titleField) {
      const name = titleField.value.trim() || titleField.placeholder;
      label = proof.hidden ? name : '预览 · ' + name;
    }
    const title = 'ClickDoc — ' + (label || '指南编辑器');
    if (document.title !== title) document.title = title;
  }
  const titleObserver = new MutationObserver((changes) => {
    for (const { target, attributeName } of changes) {
      if (attributeName !== 'open' || target.tagName !== 'DIALOG') continue;
      const index = dialogs.indexOf(target);
      if (index >= 0) dialogs.splice(index, 1);
      if (target.open && target.isConnected) dialogs.push(target);
    }
    syncWindowTitle();
  });
  titleObserver.observe(document.body, { subtree: true, attributeFilter: ['open'] });
  if (library) {
    titleObserver.observe(section, { childList: true });
  } else {
    titleObserver.observe(document.querySelector('.guide i'), { attributeFilter: ['data-title'] });
    titleObserver.observe(proof, { attributeFilter: ['hidden'] });
  }
  syncWindowTitle();

  const row = (label, control, hint = '') =>
    '<div class="prefRow"><div>' +
    label +
    (hint ? '<small>' + hint + '</small>' : '') +
    '</div>' +
    control +
    '</div>';
  const toggle = (label, name, hint) =>
    row(
      label,
      '<input aria-label="' + label + '" type="checkbox" role="switch" name="' + name + '">',
      hint,
    );
  const choice = (name, label, values, unit = '') =>
    '<select name="' +
    name +
    '" aria-label="' +
    label +
    '">' +
    values
      .map((entry) => {
        const [v, text] = Array.isArray(entry) ? entry : [entry, entry + unit];
        return '<option value="' + v + '">' + text + '</option>';
      })
      .join('') +
    '</select>';
  const pick = (label, ...args) => row(label, choice(args[0], label, ...args.slice(1)));
  const seconds = [3, 5, 8, 10];
  const colors = ['#ed2436', '#2563eb', '#09854f', '#ffce19', '#171c1b', '#ffffff'];
  const heading = (name) => '<h2>' + groups[name] + '</h2>';
  const links = [
    ['github', 'GitHub 仓库'],
    ['issues', '反馈问题'],
    ['license', 'MIT 许可证'],
  ];
  let saving = false;
  const dataRequest = () => projectRequest('settings');
  function showTab(id) {
    for (const tab of all('[data-page]'))
      tab.setAttribute('aria-pressed', String(tab.dataset.page === id));
    for (const view of all('[data-pref-view]')) view.hidden = view.dataset.prefView !== id;
    find('.prefReset').hidden = id === 'about';
    if (panel.open) syncWindowTitle();
  }
  function fill(values) {
    for (const el of all('[name]')) {
      const key = el.name;
      if (key === 'formats') el.checked = values.formats.includes(el.value);
      else if (el.type === 'radio') el.checked = values[key] === el.value;
      else if (el.type === 'checkbox') el.checked = values[key];
      else if (el.dataset.key) {
        const combo = values.keys[el.dataset.key];
        el.value = el.dataset.part === 'key' ? combo.slice(-1) : combo.slice(0, -1);
      } else el.value = values[key];
    }
    updatePreview();
  }
  function updatePreview() {
    const target = find('.prefTarget');
    target.style.setProperty('--ring', find('[name=color]:checked').value);
    target.style.setProperty('--diameter', find('[name=ring]').value * 0.52 + 'px');
    target.querySelector('i').style.height = find('[name=stroke]').value + 'px';
    for (const el of all('[data-key]')) el.disabled = !find('[name=enabled]').checked;
  }
  function read(defaults) {
    const values = { ...defaults, keys: {} };
    for (const key of Object.keys(values)) {
      const el = find('[name="' + key + '"]');
      if (key === 'keys') {
        for (const action of Object.keys(actions)) {
          values.keys[action] = all('[data-key="' + action + '"]')
            .map((e) => e.value)
            .join('');
        }
      } else if (key === 'formats')
        values.formats = all('[name=formats]:checked').map((el) => el.value);
      else if (el.type === 'checkbox') values[key] = el.checked;
      else if (el.type === 'radio') values[key] = find('[name="' + key + '"]:checked').value;
      else values[key] = typeof defaults[key] === 'number' ? Number(el.value) : el.value;
    }
    return values;
  }
  async function checkUpdates() {
    const status = find('#updateResult'),
      btn = find('#checkVersion'),
      download = find('[data-site=releases]');
    btn.disabled = true;
    download.hidden = true;
    status.textContent = '正在连接 GitHub…';
    try {
      const result = await projectRequest('updates');
      status.textContent = (result.newer ? '发现新版本 ' : '无需更新。最新正式版为 ') + result.tag;
      download.hidden = !result.newer;
    } catch (err) {
      status.textContent = err.message;
    } finally {
      btn.disabled = false;
    }
  }
  async function open(page) {
    if (panel.open) {
      showTab(page);
      return;
    }
    const { values, defaults, modifiers, version } = await dataRequest();
    if (panel.open) return;
    const keys = Object.entries(actions)
      .map(([key, label]) =>
        row(
          label,
          '<span class="prefKeys">' +
            choice(key + 'mod', label + '组合键', modifiers).replace(
              '<select',
              '<select data-key="' + key + '" data-part="modifier"',
            ) +
            choice(
              key + 'letter',
              label + '字母',
              Array.from('ABCDEFGHIJKLMNOPQRSTUVWXYZ'),
            ).replace('<select', '<select data-key="' + key + '" data-part="key"') +
            '</span>',
        ),
      )
      .join('');
    panel.innerHTML = `<div class="prefLayout"><div class="prefNav" role="navigation" aria-label="设置分类"><strong>设置</strong>${Object.entries(
      groups,
    )
      .map(([key, label]) => '<button data-page="' + key + '">' + glyph(key) + label + '</button>')
      .join('')}</div>
    <div class="prefContent">
    <div data-pref-view="general">${heading('general')}<h3>外观</h3>
    <div class="prefThemes">${[
      ['system', '跟随系统'],
      ['light', '浅色'],
      ['dark', '深色'],
    ]
      .map(
        ([mode, label]) => '<button data-tone-choice="' + mode + '"><i></i>' + label + '</button>',
      )
      .join('')}</div>
    <h3>本机项目</h3><div class="prefBox">${row('自动保存', '<b>已开启</b>', '每次有效点击后保存截图，编辑时持续保存草稿。')}
    ${row('异常退出恢复', '<b>已开启</b>', '重新打开应用后可从项目库继续。')}</div>
    <p>外观会立即生效。录制和编辑均在本机完成。</p></div>
    <div data-pref-view="capture" hidden>${heading('capture')}<h3>开始录制</h3><div class="prefBox">
    ${pick('新建与补录倒计时', 'countdown', seconds, ' 秒')}${pick('菜单栏与快捷键倒计时', 'quick', seconds, ' 秒')}
    ${pick('连续点击最小间隔', 'debounce', [[0, '不过滤'], 0.3, 0.5, 0.8, 1, 1.5, 2], ' 秒')}</div>
    <h3>录制期间</h3><div class="prefBox">${toggle('显示悬浮控制条', 'floating')}${toggle('自动生成步骤标题', 'autoTitle', '尝试读取控件名称，无法识别时使用 Step 编号。')}</div></div>
    <div data-pref-view="marks" hidden>${heading('marks')}<div class="prefTarget" aria-hidden="true"><span>继续</span><em>1</em><i></i></div><div class="prefBox">
    ${row('标注颜色', '<div class="prefColors">' + colors.map((c, i) => '<input type="radio" style="--color:' + c + '" name="color" value="' + c + '" aria-label="' + ['红', '蓝', '绿', '黄', '黑', '白'][i] + '色">').join('') + '</div>')}
    ${pick('点击圈大小', 'ring', [50, 75, 100, 125, 150, 200], '%')}${pick('绘图线宽', 'stroke', [2, 3, 4, 6, 9], ' px')}</div><p>应用于新录制、补录和新绘制的标注，已有标注保持原样。</p></div>
    <div data-pref-view="export" hidden>${heading('export')}<h3>新项目默认格式</h3><div class="prefBox">
    ${[
      ['markdown', 'Markdown', 'README.md 与图片文件夹'],
      ['html', 'HTML', '单文件，图片内嵌'],
      ['pdf', 'PDF', 'A4 分页文档'],
    ]
      .map(([v, k, h]) =>
        row(
          k,
          '<input type="checkbox" role="switch" name="formats" value="' +
            v +
            '" aria-label="' +
            k +
            '">',
          h,
        ),
      )
      .join('')}</div>
    <h3>文档样式</h3><div class="prefBox">${pick('模板', 'template', [
      ['minimal', '简约'],
      ['professional', '专业'],
      ['dark', '深色'],
    ])}${pick('图片质量', 'quality', [
      [100, '无损 PNG'],
      [95, 'JPEG 95%'],
      [85, 'JPEG 85%'],
      [75, 'JPEG 75%'],
    ])}</div></div>
    <div data-pref-view="keys" hidden>${heading('keys')}<div class="prefBox">${toggle('全局快捷键', 'enabled', '仅注册指定组合键。暂停和撤销只在录制期间启用。')}</div><h3>录制控制</h3><div class="prefBox">${keys}</div><p>⌃ Control　⌥ Option　⇧ Shift　⌘ Command</p><p>保存时检查重复和系统占用，如果发生冲突会沿用原来的快捷键。</p></div>
    <div data-pref-view="about" class="prefAbout" hidden>${image}<h2>ClickDoc</h2><p id="appVersion"></p><p>记录点击，整理步骤，分享操作指南。</p>
    <div class="prefLinks">${links.map(([id, label]) => '<button data-site="' + id + '">' + label + ' ↗</button>').join('')}</div>
    <button class="outline" id="checkVersion">检查更新</button><p id="updateResult" role="status">仅在点击时连接 GitHub，不发送项目内容。</p>
    <button class="primary" hidden data-site="releases">查看新版本 ↗</button></div>
    </div>
    <div class="prefFoot"><button class="prefReset">恢复默认值</button><span role="alert"></span><button class="outline prefCancel">取消</button><button class="primary prefSave">完成</button></div></div>`;
    find('#appVersion').textContent = '版本 ' + version.replace('rc', ' RC');
    find('#checkVersion').onclick = checkUpdates;
    const error = find('[role=alert]');
    for (const btn of all('[data-page]')) btn.onclick = () => showTab(btn.dataset.page);
    for (const btn of all('[data-site]'))
      btn.onclick = () =>
        projectRequest('external', { link: btn.dataset.site }).catch(
          (e) => (error.textContent = e.message),
        );
    function refreshTheme() {
      for (const b of all('[data-tone-choice]'))
        b.setAttribute(
          'aria-pressed',
          String(b.dataset.toneChoice === document.documentElement.dataset.appearance),
        );
    }
    for (const btn of all('[data-tone-choice]'))
      btn.onclick = async () => {
        const option = document.querySelector(
          '#appearancePanel [data-mode="' + btn.dataset.toneChoice + '"]',
        );
        await option.onclick();
        refreshTheme();
        if (document.documentElement.dataset.appearance !== btn.dataset.toneChoice)
          error.textContent = '无法保存外观';
      };
    panel.onchange = () => {
      error.textContent = '';
      updatePreview();
    };
    panel.oncancel = (e) => {
      if (saving) e.preventDefault();
    };
    find('.prefCancel').onclick = () => panel.close();
    find('.prefReset').onclick = () => {
      fill(defaults);
      error.textContent = '点击完成以恢复录制、标注、导出与快捷键默认值';
    };
    find('.prefSave').onclick = async () => {
      if (saving) return;
      const draft = read(defaults);
      if (!draft.formats.length) {
        showTab('export');
        error.textContent = '请至少选择一种导出格式';
        return;
      }
      saving = true;
      const buttons = all('button,input,select').filter((b) => !b.disabled);
      buttons.forEach((b) => (b.disabled = true));
      try {
        if (JSON.stringify(values) !== JSON.stringify(draft))
          await projectRequest('configure', draft);
        if (!library && (values.color !== draft.color || values.stroke !== draft.stroke))
          defaultsForDrawing(draft);
        panel.close();
        if (library) desktopStatus().catch(fail);
      } catch (e) {
        error.textContent = e.message;
        if (/快捷键|占用|重复/.test(e.message)) showTab('keys');
      } finally {
        saving = false;
        buttons.forEach((b) => (b.disabled = false));
      }
    };
    fill(values);
    refreshTheme();
    showTab(page);
    panel.showModal();
    find('[aria-pressed=true][data-page]').focus();
  }
  document.body.append(panel);
  window.showPreferences = (section = 'settings') => {
    const page = section === 'settings' ? 'general' : section === 'updates' ? 'about' : section;
    open(page)
      .then(() => {
        if (section === 'updates' && !find('#checkVersion').disabled) checkUpdates();
      })
      .catch((err) => {
        if (library) fail(err);
        else message(err.message, true);
      });
  };
  if (!library) return;
  const shelf = document.querySelector('#shelf');
  const tools = document.createElement('div');
  tools.className = 'shelfGroup prefTools';
  tools.innerHTML =
    '<button id="showGuide" aria-haspopup="dialog" aria-controls="usageGuide">' +
    glyph('guide') +
    '使用指南</button><button id="showPrefs">' +
    glyph('general') +
    '设置<kbd>⌘ ,</kbd></button>';
  shelf.append(tools);
  document.querySelector('#showPrefs').onclick = () => window.showPreferences();
  const welcome = document.createElement('section');
  welcome.id = 'firstRun';
  welcome.hidden = true;
  welcome.innerHTML = `${image}<div><h2>用三步制作第一份指南</h2><p>选择窗口开始录制，按平时的方式操作。每次点击会生成一张带编号的截图。</p>
    <ol><li>录制点击</li><li>编辑、标注与打码</li><li>导出分享</li></ol></div>
    <button class="primary">试试录制</button><button class="hideIntro roundClose" aria-label="关闭欢迎提示">${glyph('close')}</button>`;
  const desktopPanel = document.querySelector('#desktopPanel');
  desktopPanel.before(welcome);
  const guide = document.createElement('dialog');
  guide.id = 'usageGuide';
  guide.setAttribute('aria-labelledby', 'usageTitle');
  guide.innerHTML = `
    <div class="guideHeading">${glyph('guide')}<h2 id="usageTitle">使用指南</h2>
      <button class="roundClose" aria-label="关闭使用指南">${glyph('close')}</button>
    </div>
    <ol>
      <li><h3>录制操作</h3>
        <p>点「新建录制」，选择窗口、整个屏幕或自定义区域。倒计时结束后，每次有效点击都会生成一步。</p>
      </li>
      <li><h3>整理步骤</h3>
        <p>从悬浮条或菜单栏结束录制。拖动左侧步骤调整顺序，在图上添加标注或打码。漏了一步？选中前一步，点「补录」。</p>
      </li>
      <li><h3>导出与分享</h3>
        <p>点「保存并导出」，选择格式和文件夹。分享 HTML 或 PDF 只需发送单个文件，分享 Markdown 时请带上 assets 文件夹。</p>
      </li>
    </ol>
    <div class="buttons"><button>录制设置</button><button class="primary">新建录制</button></div>`;
  document.body.append(guide);
  document.querySelector('#showGuide').onclick = () => guide.showModal();
  guide.querySelector('.guideHeading button').onclick = () => guide.close();
  guide.querySelector('.buttons button').onclick = () => {
    guide.close();
    window.showPreferences('capture');
  };
  function hideIntro() {
    if (welcome.hidden) return;
    welcome.hidden = true;
    projectRequest('welcomed').catch(fail);
  }
  welcome.querySelector('.hideIntro').onclick = hideIntro;
  guide.querySelector('.primary').onclick = welcome.querySelector('.primary').onclick = () => {
    if (guide.open) guide.close();
    document.querySelector('#record').click();
  };
  for (const id of ['record', 'first', 'new'])
    document.getElementById(id).addEventListener('click', hideIntro);
  const resume = document.createElement('section');
  resume.id = 'resumeWork';
  resume.hidden = true;
  desktopPanel.after(resume);
  let list = [];
  let interrupted;
  const dismissed = new Set();
  function offerResume() {
    const found =
      list.find((item) => item.id === interrupted) ||
      list.find((item) => item.recovered && !dismissed.has(item.id));
    resume.hidden = !found;
    if (!found) return;
    resume.innerHTML =
      glyph('history') +
      `<div><strong></strong><small></small></div><a>继续编辑</a><button class="roundClose" aria-label="关闭恢复提示">${glyph('close')}</button>`;
    resume.querySelector('strong').textContent =
      found.id === interrupted ? '上次编辑意外中断' : '已恢复未完成的录制';
    resume.querySelector('small').textContent = found.title + ' · ' + found.count + ' 步';
    resume.querySelector('a').href = 'p/' + found.id + '/';
    resume.querySelector('button').onclick = () => {
      if (found.id === interrupted) interrupted = null;
      projectRequest('dismiss', { id: found.id }).catch(fail);
      dismissed.add(found.id);
      offerResume();
    };
  }
  window.addEventListener('projectlist', (e) => {
    list = e.detail;
    offerResume();
  });
  dataRequest()
    .then((info) => {
      welcome.hidden = !info.welcome;
      interrupted = info.resume;
      for (const id of info.dismissed) dismissed.add(id);
      offerResume();
    })
    .catch(fail);
})();
