'use strict';

const palette = { minimal: '#11614c', professional: '#2058ad', dark: '#68dcb9' };
const folded = new Set();
let designing = false;
const publication = () => ({
  template: 'minimal',
  formats: ['markdown', 'html'],
  width: 0,
  quality: 100,
  ...doc.publication,
});
const imageOptions = () => ({ width: publication().width, quality: publication().quality });

function renderChapters() {
  $$('.chapterBar').forEach((b) => b.remove());
  let collapsed = false;
  const rows = $$('#list .item');
  doc.steps.forEach((s, i) => {
    const name = s.chapter?.trim();
    if (name) {
      collapsed = folded.has(s.id) && !batch;
      const button = document.createElement('button');
      button.className = 'chapterBar';
      button.innerHTML = icon('up') + '<span></span>';
      button.querySelector('span').textContent = name;
      button.title = name;
      button.setAttribute('aria-expanded', String(!collapsed));
      button.disabled = batch;
      button.onclick = () => {
        if (!folded.delete(s.id)) folded.add(s.id);
        renderChapters();
      };
      rows[i].before(button);
    }
    rows[i].hidden = collapsed;
  });
}
function expandChapter() {
  for (let i = index(); i >= 0; i--) {
    const s = doc.steps[i];
    if (s.chapter?.trim()) {
      folded.delete(s.id);
      return;
    }
  }
}
function syncExtras() {
  const s = step();
  $('#chapter').value = s.chapter || '';
  $('#chapterBox').hidden = !s.chapter;
  $('#addChapter').hidden = !!s.chapter;
  $('#addNotice').hidden = !!s.notice;
  $('#noticeBox').hidden = !s.notice;
  $('#noticeType').value = s.notice || 'tip';
  $('#noticeText').value = s.noticeText || '';
  $('#noticeBox').dataset.type = s.notice || 'tip';
}
function chapterInput() {
  $('#addChapter').hidden = true;
  $('#chapterBox').hidden = false;
  $('#chapter').focus();
}
function setupExtras() {
  $('#addChapter').onclick = chapterInput;
  $('#chapterBox button').onclick = () => change(() => delete step().chapter);
  $('#addNotice').onclick = () => {
    change(() => (step().notice = 'tip'));
    $('#noticeText').focus();
  };
  $('#noticeBox button').onclick = () =>
    change(() => {
      delete step().notice;
      delete step().noticeText;
    });
  $('#noticeType').onchange = (e) => change(() => (step().notice = e.target.value));
  for (const [selector, key] of [
    ['#chapter', 'chapter'],
    ['#noticeText', 'noticeText'],
  ]) {
    const field = $(selector);
    field.oninput = () => {
      remember(key);
      step()[key] = field.value;
      if (key === 'chapter') renderChapters();
      if (preview) scheduleDocument();
    };
    field.onblur = () => (group = null);
  }
}
function showDesign(on) {
  designing = on;
  $('#design').hidden = !on;
  $('#details').hidden = on;
  $('#detailsTitle').setAttribute('aria-pressed', String(!on));
  $('#designToggle').setAttribute('aria-pressed', String(on));
  $('#properties .foot').hidden = on;
  if (on) syncDesign();
}
function syncDesign() {
  const settings = publication();
  for (const b of $$('[data-template]'))
    b.setAttribute('aria-pressed', b.dataset.template === settings.template);
  for (const input of $$('[data-doc]')) {
    input.value =
      settings[input.dataset.doc] ||
      {
        accent: palette[settings.template],
        align: 'left',
        background:
          settings.template === 'dark'
            ? '#101a1d'
            : settings.template === 'professional'
              ? '#f0f4f9'
              : '#fcfcf9',
      }[input.dataset.doc] ||
      '';
  }
  for (const item of $$('.artFile')) {
    const has = !!settings[item.dataset.art];
    item.querySelector('.link').textContent = has ? '更换图片' : '选择图片';
    item.lastElementChild.hidden = !has;
  }
  fillImageSettings($('#design'));
}
function updateDesign(patch, key = null) {
  remember(key);
  doc.publication = { ...publication(), ...patch };
  if (!key) syncDesign();
  if (preview) scheduleDocument(!key, false);
}
async function artworkData(file, kind) {
  if (
    !['image/png', 'image/jpeg', 'image/webp'].includes(file.type) ||
    file.size > 32 * 1024 * 1024
  )
    throw Error('请选择 32 MiB 以内的 PNG、JPEG 或 WebP 图片');
  const source = await createImageBitmap(file);
  try {
    const logo = kind === 'logo';
    const scale = Math.min(1, (logo ? 480 : 1800) / Math.max(source.width, source.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(source.width * scale));
    canvas.height = Math.max(1, Math.round(source.height * scale));
    const ctx = canvas.getContext('2d');
    if (!logo) {
      ctx.fillStyle = 'white';
      ctx.fillRect(0, 0, canvas.width, canvas.height);
    }
    ctx.drawImage(source, 0, 0, canvas.width, canvas.height);
    const raw = canvas.toDataURL(logo ? 'image/png' : 'image/jpeg', 0.87).split(',')[1];
    if (!raw || raw.length > 2000000) throw Error('图片过大，请缩小后重试');
    return raw;
  } finally {
    source.close();
  }
}
function setupDesign() {
  $('#detailsTitle').onclick = () => showDesign(false);
  $('#designToggle').onclick = () => showDesign(true);
  for (const b of $$('[data-template]')) {
    b.onclick = () => updateDesign({ template: b.dataset.template });
  }
  $('#resetCover').onclick = () => updateDesign({ background: '' });
  $('#autoColor').onclick = () => updateDesign({ accent: '' });
  for (const input of $$('[data-doc]')) {
    const key = input.dataset.doc;
    input.oninput = () => updateDesign({ [key]: input.value }, 'doc-' + key);
    input.onblur = () => (group = null);
  }
  for (const item of $$('.artFile')) {
    const field = item.querySelector('input'),
      kind = item.dataset.art;
    item.querySelector('.link').onclick = () => field.click();
    item.lastElementChild.onclick = () => updateDesign({ [kind]: '' });
    field.onchange = async () => {
      const file = field.files[0];
      if (!file) return;
      field.value = '';
      try {
        const encoded = await artworkData(file, kind);
        if (doc && !busy) updateDesign({ [kind]: encoded });
      } catch (e) {
        message(e.message, true);
      }
    };
  }
  $('#design .imageSettings').onchange = () => updateDesign(readImageSettings($('#design')));
}
function fillImageSettings(container) {
  for (const input of container.querySelectorAll('.imageSettings select')) {
    const value = publication()[input.name];
    input.value = value;
    if (!input.value) {
      input.add(new Option(input.name === 'width' ? value + ' px' : 'JPEG ' + value + '%', value));
      input.value = value;
    }
  }
}
function readImageSettings(container) {
  return Object.fromEntries(
    Array.from(container.querySelectorAll('.imageSettings select'), (input) => [
      input.name,
      Number(input.value),
    ]),
  );
}
function bytes(value) {
  return value < 1024
    ? value + ' B'
    : value < 1048576
      ? (value / 1024).toFixed(1) + ' KB'
      : (value / 1048576).toFixed(2) + ' MB';
}
async function runExport(payload) {
  const job = crypto.randomUUID();
  const panel = $('#exportProgress');
  const meter = panel.querySelector('progress');
  const label = panel.querySelector('p');
  meter.removeAttribute('value');
  label.textContent = '正在准备文档…';
  panel.showModal();
  let timer;
  let finished = false;
  async function poll() {
    try {
      const status = await projectRequest('progress', { job });
      if (status.total && !finished) {
        meter.max = status.total;
        meter.value = status.done;
        label.textContent = status.label;
      }
    } catch {
      /* The temporary service exits after its last response. */
    }
    if (!finished) timer = setTimeout(poll, 300);
  }
  timer = setTimeout(poll, 150);
  try {
    const response = await post('export', { ...payload, job });
    return await response.json();
  } finally {
    finished = true;
    clearTimeout(timer);
    panel.close();
  }
}
function setDestination(path) {
  const button = $('#chooseFolder');
  const end = path.replace(/[\\/]+$/, '');
  const split = Math.max(end.lastIndexOf('/'), end.lastIndexOf('\\'));
  button.title = $('#destination').value = path;
  button.querySelector('strong').textContent = end.slice(split + 1) || path;
  button.querySelector('small bdi').textContent = end.slice(0, split + 1);
  $('#folderError').hidden = true;
}
function exportResult(result) {
  const dialog = $('#exported');
  setDestination(result.output);
  dialog.querySelector('p').textContent = result.output;
  const list = $('#fileList');
  list.replaceChildren();
  async function launch(key, action) {
    try {
      await projectRequest('launch', { key, action });
    } catch (err) {
      dialog.querySelector('p').textContent = result.output + ' · ' + err.message;
    }
  }
  for (const file of result.files) {
    const line = document.createElement('div');
    line.className = 'row';
    const size = document.createElement('small');
    size.textContent = bytes(file.size);
    const button = document.createElement('button');
    button.className = 'link';
    button.textContent = '打开';
    button.setAttribute('aria-label', '打开 ' + file.name);
    button.onclick = () => launch(file.key, 'open');
    line.append(file.name, size, button);
    list.append(line);
  }
  if (result.assetsSize) {
    const info = document.createElement('small');
    info.textContent = 'assets/ 图片目录 · ' + bytes(result.assetsSize);
    list.append(info);
  }
  $('#reveal').textContent = navigator.platform.includes('Mac')
    ? '在 Finder 中显示'
    : '打开所在文件夹';
  $('#reveal').onclick = () => launch(result.files[0].key, 'reveal');
  dialog.showModal();
}
function setupPublishing(output) {
  for (const target of $$('.imageSettings'))
    target.append($('#imageSettings').content.cloneNode(true));
  setupExtras();
  setupDesign();
  const dialog = $('#exportDialog');
  const selectedFormats = () => $$('#formats :checked').map((el) => el.value);
  $('#exportProgress').oncancel = (e) => e.preventDefault();
  const folderButton = $('#chooseFolder');
  const edit = $('#editPath');
  const path = $('#destination');
  const cancel = $('#cancelExport');
  const error = $('#folderError');
  setDestination(output);
  edit.hidden = !projectId;
  if (projectId)
    $('#exportHint').textContent = '记住本项目的保存位置。重复导出时可另存或确认覆盖。';
  $('#revealLabel').hidden = !!projectId;
  cancel.onclick = () => dialog.close();
  dialog.oncancel = (e) => {
    if (folderButton.disabled) e.preventDefault();
  };
  let checking = false,
    blocked = false,
    attempt = 0;
  const checks = $('#checks');
  async function inspect() {
    const key = ++attempt;
    checking = true;
    const summary = checks.querySelector('summary'),
      list = checks.querySelector('div');
    summary.textContent = '正在检查文档…';
    list.replaceChildren();
    checks.open = false;
    $('#formats').onchange();
    try {
      const issues = await (await post('check', doc)).json();
      if (key !== attempt) return;
      blocked = issues.some((i) => i.block);
      checks.classList.toggle('blocked', blocked);
      summary.textContent = issues.length
        ? '导出检查 · ' + issues.length + ' 项' + (blocked ? '需修复或确认' : '提醒，可继续导出')
        : '导出检查通过';
      for (const issue of issues) {
        const b = document.createElement('button');
        b.type = 'button';
        b.classList.toggle('danger', !!issue.block);
        b.textContent = (issue.step ? '第 ' + issue.step + ' 步' : '指南') + ' · ' + issue.message;
        b.onclick = () => {
          dialog.close();
          if (preview) togglePreview();
          if (issue.step && designing) showDesign(false);
          if (issue.step) choose(doc.steps[issue.step - 1].id);
          if (!issue.step || issue.message.startsWith('标题'))
            $(issue.step ? '#name' : '#title').focus();
        };
        list.append(b);
      }
      checks.open = blocked;
    } catch (err) {
      if (key !== attempt) return;
      blocked = true;
      summary.textContent = '检查失败，请重新打开导出窗口。' + err.message;
    } finally {
      if (key === attempt) {
        checking = false;
        $('#formats').onchange();
      }
    }
  }
  $('#formats').onchange = () =>
    (dialog.querySelector('[type=submit]').disabled =
      checking ||
      blocked ||
      folderButton.disabled ||
      !selectedFormats().length ||
      !path.value.trim());
  function manual(enabled) {
    path.hidden = !enabled;
    folderButton.hidden = enabled;
    edit.textContent = enabled ? '使用文件夹选择器' : '手动输入';
    edit.setAttribute('aria-expanded', String(enabled));
    $('#destLabel label').htmlFor = enabled ? 'destination' : 'chooseFolder';
    error.hidden = true;
    if (enabled) path.select();
    else if (path.value !== folderButton.title)
      setDestination(path.value.trim() || folderButton.title);
    $('#formats').onchange();
  }
  edit.onclick = () => manual(path.hidden);
  path.oninput = () => $('#formats').onchange();
  folderButton.onclick = async () => {
    folderButton.disabled = edit.disabled = cancel.disabled = true;
    folderButton.lastElementChild.textContent = '选择中…';
    error.hidden = true;
    $('#formats').onchange();
    try {
      const selection = await projectRequest('folder', { output: path.value });
      if (selection.output) setDestination(selection.output);
    } catch (err) {
      error.textContent = err.message;
      error.hidden = false;
    } finally {
      folderButton.disabled = edit.disabled = cancel.disabled = false;
      folderButton.lastElementChild.textContent = '选择文件夹…';
      $('#formats').onchange();
      folderButton.focus();
    }
  };
  $('#save').onclick = () => {
    if (crop || gesture) return message('请先完成或取消当前操作');
    const settings = publication();
    for (const input of $$('#formats input'))
      input.checked = settings.formats.includes(input.value);
    manual(false);
    fillImageSettings(dialog);
    inspect();
    dialog.showModal();
  };
  dialog.querySelector('form').onsubmit = (e) => {
    e.preventDefault();
    const formats = selectedFormats();
    if (checking || blocked || !formats.length || folderButton.disabled || !path.value.trim())
      return;
    const next = { ...publication(), formats, ...readImageSettings(dialog) };
    dialog.close();
    if (JSON.stringify(next) !== JSON.stringify(publication())) updateDesign(next);
    if (!projectId) return exportTemporary();
    projectAction(async () => {
      let output = path.hidden ? path.value : path.value.trim();
      const plan = await projectRequest('destination', { output });
      let overwrite = false;
      if (plan.copy) {
        const confirm = $('#replaceExport');
        confirm.querySelector('p').textContent = plan.replace
          ? '只替换本次勾选的格式。选择 Markdown 时将同时替换图片目录，其他文件保留。'
          : plan.reason;
        confirm.querySelector('[value=replace]').hidden = !plan.replace;
        const labels = confirm.querySelectorAll('strong');
        labels[0].textContent = output;
        labels[1].textContent = plan.copy;
        confirm.returnValue = 'cancel';
        const choice = await new Promise((resolve) => {
          confirm.onclose = () => resolve(confirm.returnValue);
          confirm.showModal();
        });
        if (choice === 'copy') output = plan.copy;
        else if (choice === 'replace' && plan.replace) overwrite = true;
        else {
          dialog.showModal();
          return;
        }
      }
      const result = await runExport({ revision: savedRevision, output, overwrite });
      exportResult(result);
    });
  };
}
