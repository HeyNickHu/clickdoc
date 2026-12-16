'use strict';
const $ = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));
const icons = {
  move: 'M4 3l16 9-7 1 4 7-3 2-4-7-5 5z',
  ellipse: 'M22 12a10 8 0 1 1-20 0 10 8 0 1 1 20 0',
  brush: 'M9 14 18 3q2-2 3 1L12 16M9 14q-4-1-4 3 0 2-3 3 10 3 10-4z',
  pen: 'M4 16 17 3l4 4L8 20l-5 1z M14 6l4 4',
  undo: 'M8 4 3 9l5 5M3 9h11a6 6 0 0 1 0 12h-3',
  redo: 'M16 4l5 5-5 5m5-5H10a6 6 0 0 0 0 12h3',
  eye: 'M2 12Q12-4 22 12Q12 28 2 12M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  export: 'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  up: 'M5 11l7-7 7 7M12 4v16',
  down: 'M5 13l7 7 7-7M12 20V4',
  target: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  crop: 'M6 2v16h16M2 6h16v16',
  mask: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7zM5 5l3 3m8 8 3 3',
  arrow: 'M4 20 20 4M8 4h12v12',
  rect: 'M3 5h18v14H3z',
  text: 'M4 8V4h16v4M12 4v16M8 20h8',
  expand: 'M14 4h6v6m0-6-7 7M10 20H4v-6m0 6 7-7',
  collapse: 'M20 4l-7 7m0-6v6h6M4 20l7-7m0 6v-6H5',
  fit: 'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6',
  minus: 'M5 12h14',
  plus: 'M5 12h14M12 5v14',
  close: 'M6 6l12 12M6 18 18 6',
  trash: 'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15m-8 4v7m4-7v7',
  grip: 'M9 5h.1M15 5h.1M9 12h.1M15 12h.1M9 19h.1M15 19h.1',
  check: 'M4 12l6 6L21 6',
};
const icon = (name) =>
  '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' +
  icons[name] +
  '" ' +
  (name === 'grip' ? 'style="stroke-width:3.5"' : '') +
  '/></svg>';
$$('[data-icon]').forEach((i) => (i.innerHTML = icon(i.dataset.icon)));
const tools = {
  move: '拖动标注移位，拖右下角缩放',
  ellipse: '拖出圆形或椭圆，按住 Shift 画正圆',
  brush: '按住自由绘图，松开完成一笔',
  crop: '拖出需要保留的区域',
  mask: '拖出实心遮挡区域',
  arrow: '从箭尾拖到箭头位置',
  rect: '拖出矩形边框',
  text: '连续点击添加文字，拖动已有文字移位',
};
const labels = {
  ellipse: '圆形',
  brush: '画笔',
  mask: '打码',
  arrow: '箭头',
  rect: '矩形',
  text: '文字',
};
const overKey = navigator.platform.includes('Mac') ? 'Option' : 'Alt';
const drawingTool = () => tool !== 'move' && tool !== 'crop';
const toolTip = () => tools[tool] + (drawingTool() ? ' · 按住 ' + overKey + ' 叠画' : '');
const list = $('#list'),
  surface = $('#surface'),
  picture = $('#picture'),
  artwork = $('#artwork'),
  overlay = $('#overlay');
const proof = $('#html').attachShadow({ mode: 'open' });
const fields = { title: $('#name'), description: $('#desc'), window: $('#window') };
let doc,
  geometry,
  active,
  tool = 'move',
  preview = false,
  format = 'html',
  batch = false,
  busy = false,
  zoom = null;
const checked = new Set(),
  past = [],
  future = [];
let group = null,
  gesture = null,
  crop = null,
  timer,
  previewTimer,
  previewToken = 0;
const step = () => doc.steps.find((s) => s.id === active);
const index = () => doc.steps.indexOf(step());
const plainTitle = (s, i) => s.title.trim() || 'Step ' + (i + 1);
const pad = (n) => String(n).padStart(2, '0');
const bounds = (s) => s.edits.crop || [0, 0, geometry[s.id].width, geometry[s.id].height];
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

function message(text, error = false) {
  const el = $('#notice');
  el.textContent = text;
  el.classList.toggle('error', error);
  el.hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => (el.hidden = true), error ? 6000 : 2600);
}
async function post(route, body, signal) {
  const r = await fetch(route, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body, (key, value) => (key === 'listNo' ? undefined : value)),
    signal,
  });
  if (!r.ok) throw Error((await r.json()).error || '请求失败');
  return r;
}

// Keep the current frame visible until its replacement has decoded. Never
// reuse pixels across steps or crops, or let a late response win a race.
const requests = new Map();
function release(img) {
  const req = requests.get(img);
  if (!req) return;
  req.controller.abort();
  if (req.url) URL.revokeObjectURL(req.url);
  req.cover?.remove();
  requests.delete(img);
  img.removeAttribute('src');
  img.removeAttribute('aria-busy');
}

// Cover new masks immediately, including in the thumbnail, until the PNG is ready.
function pendingLayer(img, s, masks, displayed) {
  if (masks.every((m) => displayed.has(JSON.stringify(m)))) return null;
  const [l, t, r, b] = bounds(s);
  const svg = document.createElementNS(overlay.namespaceURI, 'svg');
  svg.setAttribute('viewBox', [l, t, r - l, b - t].join(' '));
  svg.setAttribute('aria-hidden', 'true');
  svg.classList.add('pending-marks');
  for (const mark of masks) drawMark(svg, mark, geometry[s.id].scale);
  img.after(svg);
  return svg;
}

function paint(img, s, number, mode) {
  const editor = mode === 'editor';
  // Keep the bitmap stable while editing. Only redactions need to be baked
  // into it. Thumbnails, document previews and exports still use Pillow.
  const masks = s.edits.marks.filter((m) => m.kind === 'mask');
  if (editor) s = { ...s, edits: { ...s.edits, marks: masks } };
  const edits = editor ? [s.edits.crop, masks] : s.edits;
  const key = JSON.stringify([s.id, mode, editor ? null : [number, s.point], edits]);
  const previous = requests.get(img);
  if (previous?.key === key) return;
  const canCover = editor || mode === 'thumb';
  const frameKey = JSON.stringify([s.id, mode, s.edits.crop, canCover ? null : masks]);
  const reuse = previous?.url && previous.frameKey === frameKey;
  if (reuse) {
    previous.controller.abort();
    previous.cover?.remove();
  } else release(img);
  const req = {
    key,
    frameKey,
    controller: new AbortController(),
    url: reuse ? previous.url : null,
    displayed: reuse ? previous.displayed : new Set(),
    cover: reuse && canCover ? pendingLayer(img, s, masks, previous.displayed) : null,
  };
  const rendered = masks.map((m) => JSON.stringify(m));
  requests.set(img, req);
  img.setAttribute('aria-busy', 'true');
  if (editor && !reuse) {
    labelBoxes.clear();
    picture.style.visibility = 'hidden';
    $('#loading').hidden = false;
    $('#loading').textContent = '正在载入截图…';
  }
  async function load() {
    const r = await post('render', { step: s, number, mode }, req.controller.signal);
    const blob = await r.blob();
    if (requests.get(img) !== req) return;
    const next = new Image();
    const url = URL.createObjectURL(blob);
    try {
      next.src = url;
      await next.decode();
      if (requests.get(img) !== req) return;
      const old = req.url;
      img.src = url;
      req.url = url;
      req.displayed = new Set(rendered);
      if (old) URL.revokeObjectURL(old);
      await img.decode();
      if (requests.get(img) !== req) return;
      req.cover?.remove();
      req.cover = null;
      img.removeAttribute('aria-busy');
      if (editor) {
        $('#loading').hidden = true;
        picture.hidden = false;
        picture.style.visibility = 'visible';
        layout();
      }
    } finally {
      if (req.url !== url) URL.revokeObjectURL(url);
    }
  }
  load().catch((err) => {
    if (requests.get(img) !== req) return;
    if (reuse && canCover) {
      // Keep the last usable frame and pending masks. Allow retry on refresh.
      req.key = null;
      img.removeAttribute('aria-busy');
      if (mode === 'thumb') delete img.dataset.version;
      message('标注预览更新失败，可撤销后重试。' + err.message, true);
      return;
    }
    release(img);
    if (editor) {
      $('#loading').textContent = '截图加载失败，请重新选择此步骤';
      $('#loading').hidden = false;
    }
    message(err.message, true);
  });
}
const lazy = new IntersectionObserver(
  (entries) => {
    for (const e of entries) {
      if (!e.isIntersecting) continue;
      const img = e.target;
      lazy.unobserve(img);
      if (!img.isConnected) continue;
      const n = Number(img.dataset.number);
      if (doc.steps[n - 1]) paint(img, doc.steps[n - 1], n, img.dataset.view);
    }
  },
  { rootMargin: '360px' },
);
function discard(root) {
  root.querySelectorAll('img').forEach((img) => {
    lazy.unobserve(img);
    release(img);
  });
}
// Drafts belong to the running recorder. No screenshots or text go into browser storage.
let draftRevision = 0,
  draftTimer;
const draftStatus = $('#draftStatus');
function draftState(text, error = '') {
  draftStatus.classList.toggle('error', !!error);
  draftStatus.disabled = !error;
  draftStatus.title = error ? error + '，点击重试' : '草稿仅在本机审核期间可用，请保持终端运行';
  draftStatus.querySelector('i').innerHTML = icon(error ? 'redo' : 'check');
  draftStatus.querySelector('span').textContent = text;
}
function scheduleDraft() {
  if (!doc || draftStatus.hidden) return;
  ++draftRevision;
  draftState('保存中…');
  // Throttle instead of waiting indefinitely for a pause in typing.
  draftTimer ??= setTimeout(saveDraft, 300);
}
function draftDocument() {
  if (!writing || !input.value.trim()) return doc;
  // Include in-progress text without committing it or changing undo history.
  const { id, color, points } = writing;
  const current = step();
  const marks = current.edits.marks.slice();
  const text = input.value;
  if (id !== null) marks[id] = { ...marks[id], text, color };
  else if (marks.length < 100)
    marks.push({
      kind: 'text',
      points,
      text,
      color,
      listNo: (lastMarkNumber.get(active + '/text') || 0) + 1,
    });
  return {
    ...doc,
    steps: doc.steps.map((s) => (s === current ? { ...s, edits: { ...s.edits, marks } } : s)),
  };
}
async function saveDraft() {
  clearTimeout(draftTimer);
  draftTimer = null;
  if (!doc) return;
  const revision = draftRevision;
  const body = JSON.stringify({ revision, active, doc: draftDocument() });
  try {
    const response = await fetch('draft', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body,
      keepalive: new Blob([body]).size < 64000,
    });
    if (!response.ok) throw Error((await response.json()).error);
    if (revision === draftRevision && doc) draftState('草稿已保存');
  } catch (err) {
    if (revision === draftRevision && doc) draftState('保存失败', err.message);
  }
}
draftStatus.onclick = () => {
  scheduleDraft();
  saveDraft();
};
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) return;
  interruptGesture();
  if (draftTimer) saveDraft();
});
window.addEventListener('pagehide', () => {
  if (draftTimer) saveDraft();
});
function initDraft(data) {
  if (!('draft' in data)) return;
  draftStatus.hidden = false;
  const saved = data.draft;
  if (!saved) return draftState('自动保存');
  doc = saved.doc;
  active = saved.active;
  draftRevision = saved.revision;
  for (const step of doc.steps) {
    for (const mark of step.edits.marks) {
      const key = step.id + '/' + mark.kind;
      lastMarkNumber.set(key, Math.max(lastMarkNumber.get(key) || 0, mark.listNo));
    }
  }
  draftState('草稿已恢复');
}

function snapshot() {
  return JSON.stringify({ doc, active });
}
function remember(key = null) {
  scheduleDraft();
  if (!key || group !== key) {
    past.push(snapshot());
    if (past.length > 80) past.shift();
  }
  group = key;
  future.length = 0;
  historyButtons();
}
function historyButtons() {
  $('#undo').disabled = !past.length || busy;
  $('#redo').disabled = !future.length || busy;
}
function historyChange(from, to) {
  if (!from.length || busy) return;
  to.push(snapshot());
  ({ doc, active } = JSON.parse(from.pop()));
  scheduleDraft();
  group = null;
  checked.clear();
  batch = false;
  zoom = null;
  refresh();
}
$('#undo').onclick = () => historyChange(past, future);
$('#redo').onclick = () => historyChange(future, past);
function change(fn, fit = false) {
  remember();
  fn();
  if (fit) zoom = null;
  refresh();
}
function choose(id) {
  if (!doc.steps.some((s) => s.id === id)) return;
  group = null;
  active = id;
  zoom = null;
  scheduleDraft();
  refresh();
}
function orderButtons() {
  $('#order').hidden = batch;
  $('#bulk').hidden = !batch;
  $('#batch').textContent = batch ? '完成' : '多选';
  $('#up').disabled = index() === 0;
  $('#down').disabled = index() === doc.steps.length - 1;
  $('#delete').disabled = doc.steps.length === 1;
  $('#deleteMany').disabled = !checked.size || checked.size === doc.steps.length;
  $('#deleteMany').textContent = checked.size ? '删除所选 (' + checked.size + ')' : '删除所选';
  $('#all').textContent = checked.size === doc.steps.length ? '取消全选' : '全选';
  $('#deleteMany').title = checked.size === doc.steps.length ? '请至少保留一步' : '';
}
function remove(ids) {
  if (!ids.size || ids.size >= doc.steps.length) return;
  const i = index(),
    n = ids.size;
  change(() => {
    doc.steps = doc.steps.filter((s) => !ids.has(s.id));
    if (!step()) active = doc.steps[Math.min(i, doc.steps.length - 1)].id;
    batch = false;
    checked.clear();
  }, true);
  message('已删除 ' + n + ' 步，可撤销');
}
$('#delete').onclick = () => remove(new Set([active]));
$('#deleteMany').onclick = () => remove(checked);
$('#batch').onclick = () => {
  batch = !batch;
  checked.clear();
  renderList();
};
$('#all').onclick = () => {
  if (checked.size === doc.steps.length) checked.clear();
  else doc.steps.forEach((s) => checked.add(s.id));
  renderList();
};
function move(id, destination) {
  const from = doc.steps.findIndex((s) => s.id === id);
  if (destination < 0 || destination >= doc.steps.length || from === destination) return;
  change(() => {
    doc.steps.splice(destination, 0, doc.steps.splice(from, 1)[0]);
    active = id;
  }, true);
}
$('#up').onclick = () => move(active, index() - 1);
$('#down').onclick = () => move(active, index() + 1);
function dragStep(event, id) {
  if (event.button !== 0 || batch) return;
  event.preventDefault();
  const handle = event.currentTarget;
  handle.setPointerCapture(event.pointerId);
  const horizontal = matchMedia('(max-width:800px)').matches;
  let at = null,
    frame = 0,
    point = event,
    started = false;
  function locate() {
    const rect = list.getBoundingClientRect();
    const pos = horizontal ? point.clientX : point.clientY;
    const delta =
      pos < (horizontal ? rect.left : rect.top) + 25
        ? -9
        : pos > (horizontal ? rect.right : rect.bottom) - 25
          ? 9
          : 0;
    list.scrollBy(horizontal ? delta : 0, horizontal ? 0 : delta);
    const rows = Array.from(list.children);
    at = rows.findIndex((row) => {
      const r = row.getBoundingClientRect();
      return pos < (horizontal ? r.left + r.width / 2 : r.top + r.height / 2);
    });
    if (at === -1) at = rows.length;
    rows.forEach((row, i) => {
      row.classList.toggle('before', i === at);
      row.classList.toggle('after', i === at - 1 && at === rows.length);
    });
    frame = requestAnimationFrame(locate);
  }
  handle.onpointermove = (e) => {
    point = e;
    if (started || Math.hypot(e.clientX - event.clientX, e.clientY - event.clientY) < 4) return;
    started = true;
    document.body.classList.add('dragging');
    locate();
  };
  handle.onlostpointercapture = (e) => {
    cancelAnimationFrame(frame);
    document.body.classList.remove('dragging');
    handle.onpointermove = handle.onlostpointercapture = null;
    $$('.item').forEach((r) => r.classList.remove('before', 'after'));
    if (!started || at === null) return;
    const i = doc.steps.findIndex((s) => s.id === id);
    move(id, at > i ? at - 1 : at);
  };
  handle.onpointercancel = () => {
    started = false;
  };
}
function renderList() {
  const existing = new Map(Array.from(list.children, (r) => [Number(r.dataset.id), r]));
  $('#count').textContent = doc.steps.length;
  doc.steps.forEach((s, i) => {
    let row = existing.get(s.id);
    if (!row) {
      row = document.createElement('div');
      row.dataset.id = s.id;
      row.innerHTML =
        '<span class="ordinal"></span><div class="thumb"><div class="miniature"><img alt="" draggable="false"></div><span></span></div><button class="grip" title="拖动排序">' +
        icon('grip') +
        '</button><input type="checkbox">';
      const check = row.querySelector('input');
      row.onpointerdown = (e) => {
        if (e.pointerType === 'mouse' || e.target.closest('.grip')) dragStep(e, s.id);
      };
      row.tabIndex = 0;
      row.onkeydown = (e) => {
        if (e.target === row && (e.key === 'Enter' || e.key === ' ')) {
          e.preventDefault();
          row.click();
        }
      };
      row.onclick = (e) => {
        if (e.target.closest('.grip')) return;
        if (batch) {
          if (e.target !== check) check.checked = !check.checked;
          if (check.checked) checked.add(s.id);
          else checked.delete(s.id);
          orderButtons();
        } else choose(s.id);
      };
    }
    existing.delete(s.id);
    row.className = 'item' + (s.id === active ? ' active' : '');
    row.querySelector('.ordinal').textContent = pad(i + 1);
    row.setAttribute('aria-current', s.id === active ? 'step' : 'false');
    const name = plainTitle(s, i);
    row.querySelector('.thumb span').textContent = name;
    row.querySelector('.thumb').title = name;
    const check = row.querySelector('input');
    check.hidden = !batch;
    check.checked = checked.has(s.id);
    check.setAttribute('aria-label', '选择第 ' + (i + 1) + ' 步');
    row.querySelector('.grip').hidden = batch;
    row.querySelector('.grip').setAttribute('aria-label', '拖动第 ' + (i + 1) + ' 步排序');
    if (list.children[i] !== row) list.insertBefore(row, list.children[i] || null);
    const img = row.querySelector('img');
    img.dataset.number = i + 1;
    img.dataset.view = 'thumb';
    const version = JSON.stringify([i, s.point, s.edits]);
    if (img.dataset.version !== version) {
      img.dataset.version = version;
      if (requests.has(img)) paint(img, s, i + 1, 'thumb');
      else lazy.observe(img);
    }
  });
  existing.forEach((row) => {
    discard(row);
    row.remove();
  });
  orderButtons();
}
function showSelection() {
  const row = $('.item.active');
  if (!row || batch) return;
  revealRow(list, row);
}
function revealRow(list, row) {
  const a = list.getBoundingClientRect(),
    b = row.getBoundingClientRect();
  if (b.bottom > a.bottom) list.scrollTop += b.bottom - a.bottom;
  if (b.top < a.top) list.scrollTop -= a.top - b.top;
  if (b.right > a.right) list.scrollLeft += b.right - a.right;
  if (b.left < a.left) list.scrollLeft -= a.left - b.left;
}
function editField(input, key, isGuide = false) {
  input.oninput = () => {
    remember(input.id);
    if (isGuide) doc.title = input.value;
    else step()[key] = input.value;
    if (!isGuide && key === 'title') {
      const title = plainTitle(step(), index());
      $('.item.active .thumb span').textContent = title;
      $('.item.active .thumb').title = title;
    }
    if (preview) scheduleDocument();
  };
  input.onblur = () => {
    group = null;
  };
}
editField($('#title'), 'title', true);
Object.entries(fields).forEach(([key, input]) => editField(input, key));
$$('[data-view]').forEach(
  (el) =>
    (el.onclick = () => {
      if (step().view !== el.dataset.view) change(() => (step().view = el.dataset.view));
    }),
);
// The screenshot owns all exported pixels. The selection, resize handle and
// inline input are separate DOM controls, positioned in original image pixels.
const selection = $('#selection');
const input = $('#labelText');
const slider = $('#ringSize');
const RING = -1;
const markList = $('#marks');
const ringRow = $('#ringRow');
const markName = (m) => labels[m.kind] + ' ' + pad(m.listNo);
const markRow = (id) => (id === RING ? ringRow : markList.children[id]);
let highlightedRow = null;
let selected = null,
  hovered = null,
  ringBounds,
  labelBoxes = new Map(),
  writing = null;

// A selection edits one existing mark. With no selection these are drawing defaults.
const red = '#ed2436';
let lightColors = [];
const defaults = { color: red };
const hasStroke = (kind) => ['brush', 'rect', 'ellipse', 'arrow'].includes(kind);
const strokeOf = (m) => m.stroke ?? (m.kind === 'brush' ? 4 : 3);
function drawingStyle(kind) {
  if (kind === 'mask' || kind === 'crop') return {};
  return hasStroke(kind) ? { ...defaults } : { color: defaults.color };
}
function initStyles(data) {
  if (!data.palette) return;
  lightColors = data.lightColors;
  function option(group, key, value, title) {
    const button = document.createElement('button');
    button.title = title;
    button.setAttribute('aria-label', title);
    button.dataset[key] = value;
    button.style.setProperty(
      key === 'color' ? '--swatch' : '--stroke',
      key === 'color' ? value : value + 'px',
    );
    button.onclick = () => setStyle(key, value);
    $(group).append(button);
  }
  const names = ['红色', '蓝色', '绿色', '黄色', '黑色', '白色'];
  data.palette.forEach((color, i) => option('#colors', 'color', color, names[i]));
  data.strokes.forEach((width) => option('#strokes', 'stroke', width, '线宽 ' + width));
  $('#styles').hidden = false;
  $('#styles').onpointerdown = (e) => {
    if (writing) e.preventDefault();
  };
}
function syncStyles() {
  if (!doc || $('#styles').hidden) return;
  const mark = writing || step().edits.marks[selected];
  const kind = writing ? 'text' : selected === RING ? 'ring' : mark?.kind || tool;
  const color =
    kind === 'ring' ? step().edits.ringColor || red : mark ? mark.color || red : defaults.color;
  const width = strokeOf(mark || { ...defaults, kind });
  for (const b of $$('#colors button')) {
    b.disabled = ['mask', 'crop'].includes(kind);
    b.setAttribute('aria-pressed', !b.disabled && b.dataset.color === color);
  }
  for (const b of $$('#strokes button')) {
    b.disabled = !hasStroke(kind) && kind !== 'move';
    b.setAttribute('aria-pressed', !b.disabled && Number(b.dataset.stroke) === width);
  }
}
function setStyle(key, value) {
  if (gesture || crop || busy) return;
  if (writing) {
    writing.color = value;
    if (writing.id === null) defaults.color = value;
    positionInput();
    scheduleDraft();
  } else if (selected === null) {
    defaults[key] = value;
  } else {
    const id = selected;
    const target = id === RING ? step().edits : step().edits.marks[id];
    const prop = id === RING ? 'ringColor' : key;
    if ((key === 'stroke' ? strokeOf(target) : target[prop] || red) === value) return;
    change(() => {
      target[prop] = value;
    });
    selectMark(id);
  }
  syncStyles();
}

// Every gesture starts from a fixed snapshot in original screenshot pixels.
// A drag updates only the overlay. One history entry is recorded on release.
function pathBounds(points) {
  let l = Infinity,
    t = Infinity,
    r = -Infinity,
    b = -Infinity;
  for (let i = 0; i < points.length; i += 2) {
    l = Math.min(l, points[i]);
    t = Math.min(t, points[i + 1]);
    r = Math.max(r, points[i]);
    b = Math.max(b, points[i + 1]);
  }
  return [l, t, r + 1, b + 1];
}
function markBox(id) {
  if (id === RING) return ringBounds;
  if (gesture?.draft && gesture.id === id) return gesture.box;
  const mark = step().edits.marks[id];
  if (mark.kind === 'text') return labelBoxes.get(id);
  return ['arrow', 'brush'].includes(mark.kind) ? pathBounds(mark.points) : mark.points;
}
function nearPath([x, y], points, distance) {
  let a = points[0],
    b = points[1];
  if (Math.hypot(x - a, y - b) <= distance) return true;
  for (let i = 2; i < points.length; i += 2) {
    const dx = points[i] - a,
      dy = points[i + 1] - b;
    const ratio = clamp(((x - a) * dx + (y - b) * dy) / (dx * dx + dy * dy || 1), 0, 1);
    if (Math.hypot(x - a - ratio * dx, y - b - ratio * dy) <= distance) return true;
    a = points[i];
    b = points[i + 1];
  }
  return false;
}
function hitMark(p) {
  const [x, y] = p;
  const tolerance = 5 / factor();
  if (ringBounds) {
    const [cx, cy] = step().point,
      [bx, by, badge] = badgePosition;
    if (
      Math.hypot(x - cx, y - cy) <= ringRadius() + tolerance ||
      Math.hypot(x - bx, y - by) <= badge + tolerance
    )
      return RING;
  }
  const marks = step().edits.marks;
  for (let i = marks.length - 1; i >= 0; i--) {
    if (marks[i].kind === 'mask' && contains(marks[i].points, p)) return i;
  }
  let interior = null;
  for (let i = marks.length - 1; i >= 0; i--) {
    const m = marks[i];
    if (m.kind === 'arrow' || m.kind === 'brush') {
      if (
        nearPath(p, m.points, tolerance + (strokeOf(m) * geometry[active].scale * (m.size || 100)) / 200)
      )
        return i;
      continue;
    }
    const box = markBox(i);
    if (!box) continue;
    const [l, t, r, b] = box;
    if (m.kind === 'text') {
      if (contains(box, p)) return i;
    } else if (m.kind === 'ellipse') {
      const distance = Math.hypot((2 * x - l - r) / (r - l), (2 * y - t - b) / (b - t));
      if ((Math.abs(distance - 1) * Math.min(r - l, b - t)) / 2 <= tolerance) return i;
      if (distance <= 1) interior ??= i;
    } else if (x >= l - tolerance && x <= r + tolerance && y >= t - tolerance && y <= b + tolerance) {
      if (Math.min(x - l, r - x, y - t, b - y) <= tolerance) return i;
      interior ??= i;
    }
  }
  return interior;
}

function transformMark(g, dx, dy) {
  const {
    original: m,
    startBox: [x, y, r, b],
  } = g;
  const w = r - x,
    h = b - y;
  const [left, top, right, bottom] = bounds(step());
  // Don't silently discard the part of a mark outside an existing crop.
  const { width, height } = geometry[active];
  const l = Math.max(0, Math.min(left, x)),
    t = Math.max(0, Math.min(top, y));
  const u = Math.min(width, Math.max(right, r)),
    v = Math.min(height, Math.max(bottom, b));
  let box, draft;
  if (g.kind === 'move') {
    dx = clamp(dx, l - x, Math.max(l - x, u - r));
    dy = clamp(dy, t - y, Math.max(t - y, v - b));
    const points =
      m.kind === 'text'
        ? [Math.round(x + dx), Math.round(y + dy)]
        : m.points.map((n, i) => n + (i % 2 ? dy : dx));
    draft = { ...m, points };
    box = [x + dx, y + dy, r + dx, b + dy];
  } else if (m.kind === 'text') {
    const ratio = 1 + (dx * w + dy * h) / (w * w + h * h);
    const size = clamp(Math.round((m.size || 100) * ratio), 50, 400);
    const change = size / (m.size || 100);
    const nx = Math.max(l, Math.min(x, Math.floor(u - w * change)));
    const ny = Math.max(t, Math.min(y, Math.floor(v - h * change)));
    draft = { ...m, points: [Math.round(nx), Math.round(ny)], size };
    box = [nx, ny, nx + w * change, ny + h * change];
  } else if (m.kind === 'arrow' || m.kind === 'brush') {
    // Resize the path about the top-left corner, retaining its direction.
    const sx = clamp(w + dx, Math.min(w, 6), u - x),
      sy = clamp(h + dy, Math.min(h, 6), v - y);
    const points = m.points.map((n, i) =>
      i % 2
        ? y + Math.round(((n - y) * (sy - 1)) / Math.max(1, h - 1))
        : x + Math.round(((n - x) * (sx - 1)) / Math.max(1, w - 1)),
    );
    draft = { ...m, points };
    if (m.kind === 'brush') {
      const ratio =
        w === 1 && h === 1
          ? 1 + (dx + dy) / (24 * geometry[active].scale)
          : Math.hypot(sx, sy) / Math.hypot(w, h);
      draft.size = clamp(Math.round((m.size || 100) * ratio), 50, 400);
    }
    box = pathBounds(points);
  } else {
    box = [x, y, clamp(r + dx, x + Math.min(6, w), u), clamp(b + dy, y + Math.min(6, h), v)];
    draft = { ...m, points: box };
  }
  g.draft = draft;
  g.box = box;
}
function capturePointer(e) {
  e.preventDefault();
  try {
    overlay.setPointerCapture(e.pointerId);
  } catch (err) {
    // A very quick release can already be queued. Window listeners still
    // receive the last position even if this pointer is no longer active.
    if (err.name !== 'NotFoundError') throw err;
  }
}
function startTransform(e, id, kind) {
  const original = step().edits.marks[id],
    startBox = markBox(id);
  if (!startBox) return;
  capturePointer(e);
  const editOnClick = kind === 'move' && tool === 'text' && original?.kind === 'text' && selected === id;
  selectMark(id);
  gesture = {
    kind,
    id,
    original,
    startBox,
    editOnClick,
    pointer: e.pointerId,
    x: e.clientX,
    y: e.clientY,
  };
  if (id === RING && kind === 'resize') gesture.size = step().edits.ring;
}
function paintWithoutMask(id) {
  const s = step();
  const edits = { ...s.edits, marks: s.edits.marks.filter((_, i) => i !== id) };
  paint($('#base'), { ...s, edits }, index() + 1, 'editor');
}
function frame() {
  const id = writing ? writing.id : (hovered ?? selected);
  const row = id === null ? null : markRow(id);
  if (row !== highlightedRow) {
    highlightedRow?.classList.remove('highlighted');
    row?.classList.add('highlighted');
    highlightedRow = row;
  }
  const box = writing ? writing.box : id === null ? null : markBox(id);
  overlay.querySelector('.path-highlight')?.remove();
  selection.hidden = true;
  if (!box || crop || tool === 'crop' || (gesture && !['move', 'resize'].includes(gesture.kind))) return;
  const [l, t, r, b] = bounds(step()),
    f = factor();
  const [x, y, u, v] = box;
  if (!f || x >= r || y >= b || u <= l || v <= t) return;
  const left = Math.max(0, (x - l) * f - 5),
    top = Math.max(0, (y - t) * f - 5);
  const right = Math.min((r - l) * f, (u - l) * f + 5),
    bottom = Math.min((b - t) * f, (v - t) * f + 5);
  Object.assign(selection.style, {
    left: left + 'px',
    top: top + 'px',
    width: right - left + 'px',
    height: Math.max(28, bottom - top) + 'px',
  });
  selection.hidden = false;
  if (writing || id === RING) delete selection.dataset.label;
  else {
    const mark = step().edits.marks[id];
    selection.dataset.label = markName(mark);
    selection.classList.toggle('align-right', (r - l) * f - left < 68);
    // Crossing strokes can share a bounding box. Trace the actual path on list hover.
    if (hovered === id && (mark.kind === 'brush' || mark.kind === 'arrow') && row.matches(':hover')) {
      const trace = shape('g', { class: 'path-highlight', 'pointer-events': 'none' });
      drawMark(trace, mark, geometry[active].scale, '#168467');
    }
  }
  $('#resizeMark').hidden = !!writing;
  const label = writing ? '文字' : id === RING ? '点击圈' : labels[step().edits.marks[id].kind];
  $('#removeMark').setAttribute('aria-label', '删除' + label);
  $('#resizeMark').setAttribute('aria-label', '缩放' + label);
  $('#resizeMark').title = '拖动缩放' + label;
}
function selectMark(id) {
  hovered = null;
  selected = id;
  if (!writing) {
    const copy = navigator.platform.includes('Mac') ? '⌘D' : 'Ctrl+D';
    $('#tip').textContent =
      id === null ? toolTip() : '方向键微调 · ' + (id === RING ? '' : copy + ' 复制 · ') + 'Delete 删除';
  }
  syncStyles();
  frame();
  if (highlightedRow && !$('#properties').matches(':hover'))
    revealRow($('#properties .fields'), highlightedRow);
}
function deleteMark(id) {
  if (id === RING) {
    change(() => (step().edits.ring = 0));
    message('已移除点击圈和编号，可在右侧恢复');
  } else if (id !== null) change(() => step().edits.marks.splice(id, 1));
}
const removeButton = $('#removeMark');
removeButton.onpointerdown = (e) => e.preventDefault();
removeButton.onclick = () => {
  if (!writing) return deleteMark(hovered ?? selected);
  const { id } = writing;
  finishText(true);
  if (id !== null) deleteMark(id);
};
function showSize(percent) {
  slider.value = percent;
  $('#ringValue').value = percent + '%';
}
$('#toggleRing').onclick = () => {
  if (step().edits.ring) deleteMark(RING);
  else {
    change(() => (step().edits.ring = 100));
    if (tool === 'crop') selectTool('move');
    selectMark(RING);
  }
};
slider.oninput = () => {
  remember('ringSize');
  step().edits.ring = slider.valueAsNumber;
  showSize(step().edits.ring);
  if (preview) scheduleDocument();
  else {
    if (tool === 'crop') selectTool('move');
    draw();
    selectMark(RING);
  }
};
slider.onchange = () => {
  group = null;
  renderList();
};
$('#resizeMark').onpointerdown = (e) => {
  if (e.button !== 0 || busy || gesture || !e.isPrimary) return;
  startTransform(e, hovered ?? selected, 'resize');
};

// Display, editing and dragging share the same transparent textarea style
// and origin. A server response must never change a label's geometry.
const textLayer = $('#textLayer');
const measure = document.createElement('canvas').getContext('2d');
function labelGeometry(mark, text) {
  const { width, height, scale } = geometry[active];
  const ratio = (mark.size || 100) / 100;
  const font = Math.max(6, Math.round(Math.max(12, 18 * scale) * ratio));
  const pad = Math.max(1, Math.round(6 * scale * ratio));
  const lines = text.split('\n');
  measure.font = font + 'px ' + getComputedStyle(input).fontFamily;
  const w = Math.min(
    width,
    Math.ceil(Math.max(...lines.map((line) => measure.measureText(line).width))) + 2 * pad + 3,
  );
  const h = Math.min(height, Math.ceil(font * 1.25 * lines.length) + 2 * pad + 1);
  const x = clamp(mark.points[0], 0, width - w);
  const y = clamp(mark.points[1], 0, height - h);
  return { font, pad, box: [x, y, x + w, y + h] };
}
function placeLabel(el, mark) {
  const [l, t] = bounds(step());
  const f = factor();
  const { font, pad, box } = labelGeometry(mark, el.value || el.placeholder);
  const [x, y, right, bottom] = box;
  Object.assign(el.style, {
    color: mark.color || red,
    '--halo': lightColors.includes(mark.color) ? '#171c1b' : 'white',
    fontSize: font * f + 'px',
    padding: pad * f + 'px',
    width: (right - x) * f + 'px',
    height: (bottom - y) * f + 'px',
    left: (x - l) * f + 'px',
    top: (y - t) * f + 'px',
  });
  return box;
}
function renderLabels() {
  labelBoxes.clear();
  textLayer.replaceChildren();
  step().edits.marks.forEach((m, i) => {
    if (m.kind !== 'text' || writing?.id === i) return;
    const label = document.createElement('textarea');
    label.className = 'canvas-text';
    label.readOnly = true;
    label.tabIndex = -1;
    label.wrap = 'off';
    label.value = m.text;
    label.dataset.index = i;
    textLayer.append(label);
    labelBoxes.set(i, placeLabel(label, m));
  });
  positionInput();
}
function positionInput() {
  if (!writing) return;
  writing.box = placeLabel(input, writing);
  frame();
}
function beginText(point, id = null) {
  if (preview) togglePreview();
  if (tool === 'crop') selectTool('text');
  else clearGesture();
  const mark = step().edits.marks[id];
  writing = {
    points: point,
    id,
    size: mark?.size || 100,
    color: mark ? mark.color || red : defaults.color,
  };
  syncStyles();
  input.value = mark?.text || '';
  input.hidden = false;
  renderLabels();
  input.focus({ preventScroll: true });
  input.setSelectionRange(input.value.length, input.value.length);
  $('#tip').textContent = '回车完成 · Shift + 回车换行 · Esc 取消';
}
function finishText(cancel = false) {
  if (!writing) return;
  const { points, id, color } = writing;
  const text = input.value;
  writing = null;
  scheduleDraft();
  input.hidden = true;
  $('#tip').textContent = toolTip();
  if (
    cancel ||
    !text.trim() ||
    (id !== null &&
      step().edits.marks[id].text === text &&
      (step().edits.marks[id].color || red) === color)
  ) {
    renderLabels();
    selectMark(id);
    return;
  }
  if (id === null) {
    selectMark(null);
    addMark({ kind: 'text', points, text, color });
  } else {
    change(() => Object.assign(step().edits.marks[id], { text, color }));
    selectMark(id);
  }
}
input.oninput = () => {
  positionInput();
  scheduleDraft();
};
input.onblur = (e) => {
  if (e.relatedTarget !== removeButton) finishText();
};
input.onkeydown = (e) => {
  e.stopPropagation();
  if (e.isComposing || e.keyCode === 229) return;
  if (e.key === 'Escape' || (e.key === 'Enter' && !e.shiftKey)) {
    e.preventDefault();
    finishText(e.key === 'Escape');
  }
};
// Some browsers don't focus buttons on click. Commit before a save, navigation
// or a tool change, even there.
document.addEventListener(
  'pointerdown',
  (e) => {
    // Let this pointerdown continue so it can start the next label.
    if (
      writing &&
      e.target !== input &&
      !e.target.closest('#styles') &&
      !removeButton.contains(e.target)
    )
      finishText();
  },
  true,
);

const regions = ['左上', '上方', '右上', '左侧', '居中', '右侧', '左下', '下方', '右下'];
function showLocation(el, [x, y, u, v], [l, t, r, b]) {
  const outside = x >= r || y >= b || u <= l || v <= t;
  el.classList.toggle('outside', outside);
  if (outside) {
    el.textContent = '裁剪外';
    return;
  }
  // Position the dot at the centre of the visible part of the annotation.
  const cx = ((Math.max(x, l) + Math.min(u, r)) / 2 - l) / (r - l);
  const cy = ((Math.max(y, t) + Math.min(v, b)) / 2 - t) / (b - t);
  el.style.setProperty('--x', cx * 100 + '%');
  el.style.setProperty('--y', cy * 100 + '%');
  el.textContent = regions[Math.floor(cy * 3) * 3 + Math.floor(cx * 3)];
}
function locateMark(id) {
  if (crop) return message('请先应用或取消裁剪');
  if (preview) togglePreview();
  if (tool === 'crop') selectTool('move');
  selectMark(id);
  if (selection.hidden) return message('标注在裁剪范围外，可先还原裁剪');
  const view = surface.getBoundingClientRect();
  const box = selection.getBoundingClientRect();
  surface.scrollBy({
    left: box.left + box.width / 2 - view.left - view.width / 2,
    top: box.top + box.height / 2 - view.top - view.height / 2,
  });
}
function linkMark(row, id) {
  const locate = row.querySelector('.locate');
  locate.onclick = () => locateMark(id);
  row.onpointerenter = (e) => {
    if (e.pointerType === 'touch' || preview || writing || gesture || tool === 'crop' || locate.disabled)
      return;
    hovered = id;
    frame();
  };
  row.onpointerleave = () => {
    if (hovered !== id) return;
    hovered = null;
    frame();
  };
}
linkMark(ringRow, RING);
function renderMarks() {
  const s = step(),
    box = bounds(s);
  $('#restore').hidden = !s.edits.crop;
  $('#dimensions').textContent = box[2] - box[0] + ' × ' + (box[3] - box[1]) + ' px';
  const visible = !!s.edits.ring;
  ringRow.querySelector('.locate').disabled = !visible;
  $('#toggleRing').innerHTML = visible ? icon('close') : '恢复点击圈';
  $('#toggleRing').setAttribute('aria-label', visible ? '移除点击圈' : '恢复点击圈');
  $('#ringControl').hidden = !visible;
  if (visible) showSize(s.edits.ring);
  const dot = ringRow.querySelector('.dot');
  dot.style.color = s.edits.ringColor || red;
  dot.style.filter = lightColors.includes(s.edits.ringColor) ? 'drop-shadow(0 0 1px #171c1b)' : '';
  const original = geometry[s.id].point;
  const inside = contains(box, original);
  $('#resetPoint').disabled = !inside || original.every((v, i) => v === s.point[i]);
  $('#resetPoint').title = inside ? '恢复录制时的位置' : '原位置在裁剪范围外，请先还原裁剪';
  $('#resetPoint').onclick = () => change(() => (s.point = original.slice()));
  // Keep the pointer target alive when clicking a row commits an inline text edit.
  while (markList.childElementCount > s.edits.marks.length) markList.lastElementChild.remove();
  s.edits.marks.forEach((m, i) => {
    const row = markRow(i) || markList.appendChild(document.createElement('div'));
    if (row.dataset.kind !== m.kind) {
      row.dataset.kind = m.kind;
      row.className = 'mark';
      row.innerHTML =
        '<button class="locate">' +
        icon(m.kind) +
        '<span></span><small></small></button>' +
        (m.kind === 'text' ? '<button aria-label="修改标注文字">' + icon('pen') + '</button>' : '') +
        '<button>' +
        icon('close') +
        '</button>';
      linkMark(row, i);
      row.lastElementChild.onclick = () => deleteMark(i);
    }
    const name = markName(m);
    const locate = row.querySelector('.locate');
    const text = m.text ? name + ' · ' + m.text : name;
    const symbol = locate.querySelector('svg');
    symbol.style.color = m.kind === 'mask' ? '' : m.color || red;
    symbol.style.filter = lightColors.includes(m.color) ? 'drop-shadow(0 0 1px #171c1b)' : '';
    locate.querySelector('span').textContent = text;
    locate.title = '定位' + text;
    locate.setAttribute('aria-label', '定位' + name);
    row.lastElementChild.setAttribute('aria-label', '移除' + name);
    const area = m.kind === 'text' ? labelGeometry(m, m.text).box : markBox(i);
    showLocation(locate.querySelector('small'), area, box);
    if (m.kind === 'text') locate.nextElementSibling.onclick = () => beginText(m.points, i);
  });
}
$('#restore').onclick = () => change(() => (step().edits.crop = null), true);
function refresh() {
  clearGesture();
  historyButtons();
  renderList();
  showSelection();
  $('#title').value = doc.title;
  $('#position').textContent = pad(index() + 1) + ' / ' + pad(doc.steps.length);
  fields.title.placeholder = 'Step ' + (index() + 1);
  for (const [key, input] of Object.entries(fields)) input.value = step()[key];
  $$('[data-view]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.view === step().view));
  renderMarks();
  if (preview) scheduleDocument(true);
  else {
    paint($('#base'), step(), index() + 1, 'editor');
    renderArtwork();
    layout();
  }
}

// Image coordinates always refer to the original PNG. Cropping shifts only
// the viewport; zoom and device pixel ratio never change stored annotations.
function layout() {
  if (!doc || preview || picture.hidden) return;
  const [l, t, r, b] = bounds(step()),
    w = r - l,
    h = b - t;
  const padding = 2 * parseFloat(getComputedStyle(surface).paddingLeft);
  const fit = Math.min((surface.clientWidth - padding) / w, (surface.clientHeight - padding) / h, 1);
  const factor = zoom || Math.max(0.001, fit);
  picture.style.width = w * factor + 'px';
  picture.style.height = h * factor + 'px';
  overlay.setAttribute('viewBox', [l, t, w, h].join(' '));
  artwork.setAttribute('viewBox', overlay.getAttribute('viewBox'));
  $('#percent').textContent = Math.round(factor * 100) + '%';
  $('#minus').disabled = factor <= 0.025;
  $('#plus').disabled = factor >= 4;
  renderLabels();
  draw();
}
function magnify(value) {
  const before = picture.getBoundingClientRect(),
    screen = surface.getBoundingClientRect();
  const x = (screen.left + screen.width / 2 - before.left) / before.width;
  const y = (screen.top + screen.height / 2 - before.top) / before.height;
  zoom = value === null ? null : clamp(value, 0.025, 4);
  layout();
  const after = picture.getBoundingClientRect();
  surface.scrollBy(
    after.left + after.width * x - screen.left - screen.width / 2,
    after.top + after.height * y - screen.top - screen.height / 2,
  );
}
function factor() {
  const b = bounds(step());
  return picture.getBoundingClientRect().width / (b[2] - b[0]);
}
$('#minus').onclick = () => magnify(factor() / 1.3);
$('#plus').onclick = () => magnify(factor() * 1.3);
$('#percent').onclick = () => magnify(1);
$('#fit').onclick = () => magnify(null);
new ResizeObserver(layout).observe(surface);
function contains(box, [x, y]) {
  return x >= box[0] && y >= box[1] && x < box[2] && y < box[3];
}
function locationOf(event) {
  const r = overlay.getBoundingClientRect(),
    [x, y, u, v] = bounds(step());
  return [
    clamp(Math.floor(((event.clientX - r.left) / r.width) * (u - x)) + x, x, u - 1),
    clamp(Math.floor(((event.clientY - r.top) / r.height) * (v - y)) + y, y, v - 1),
  ];
}
function boxOf(a, b) {
  return [
    Math.min(a[0], b[0]),
    Math.min(a[1], b[1]),
    Math.max(a[0], b[0]) + 1,
    Math.max(a[1], b[1]) + 1,
  ];
}
function shape(tag, attrs, text, parent = overlay) {
  const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  if (text !== undefined) el.textContent = text;
  parent.append(el);
  return el;
}
let badgePosition;
function ringRadius() {
  const percent = gesture?.kind === 'resize' ? gesture.size : step().edits.ring;
  return (20 * geometry[active].scale * percent) / 100;
}
function drawRing() {
  ringBounds = null;
  const s = step(),
    scale = geometry[active].scale,
    n = index() + 1;
  if (!s.edits.ring) return;
  const [l, t, r, b] = bounds(s);
  const [x, y] = gesture?.point || s.point;
  if (gesture?.point) {
    // Anchor the drag to its start; these guides never go into the PNG.
    const [cx, cy] = s.point;
    shape('line', {
      x1: cx,
      y1: cy,
      x2: x,
      y2: y,
      stroke: '#115843',
      'stroke-width': 1.5,
      'stroke-dasharray': '4 4',
      'vector-effect': 'non-scaling-stroke',
    });
    shape('circle', {
      cx,
      cy,
      r: 4 / factor(),
      fill: '#115843',
      stroke: 'white',
      'stroke-width': 1.5,
      'vector-effect': 'non-scaling-stroke',
    });
  }
  const radius = ringRadius(),
    badge = (14 + Math.max(0, String(n).length - 2) * 4) * scale;
  const offset = (radius + badge) * 0.7,
    margin = badge + 3 * scale;
  function place(c, a, z, sign) {
    if (z - a < 2 * margin) return (a + z) / 2;
    let p = c + sign * offset;
    if (p < a + margin || p > z - margin) p = c - sign * offset;
    return clamp(p, a + margin, z - margin);
  }
  const bx = place(x, l, r, 1),
    by = place(y, t, b, -1);
  badgePosition = [bx, by, badge];
  ringBounds = [
    Math.min(x - radius, bx - badge),
    Math.min(y - radius, by - badge),
    Math.max(x + radius, bx + badge),
    Math.max(y + radius, by + badge),
  ];
  const ink = s.edits.ringColor || red;
  const contrast = lightColors.includes(ink) ? '#171c1b' : 'white';
  for (const [color, width] of [
    [contrast, 5],
    [ink, 3],
  ]) {
    shape('circle', {
      cx: x,
      cy: y,
      r: radius - 1.5 * scale,
      stroke: color,
      'stroke-width': width * scale,
      fill: 'none',
    });
  }
  shape('circle', {
    cx: bx,
    cy: by,
    r: badge - scale,
    fill: ink,
    stroke: contrast,
    'stroke-width': 2 * scale,
  });
  shape(
    'text',
    {
      x: bx,
      y: by + 5.6 * scale,
      fill: contrast,
      'text-anchor': 'middle',
      'font-size': 16 * scale,
      'font-family': 'Arial,sans-serif',
      'font-weight': 700,
    },
    n,
  );
}
// Every shape has a stable position in the stack, including during a drag.
function renderArtwork() {
  artwork.replaceChildren();
  step().edits.marks.forEach((mark, i) => {
    if (!hasStroke(mark.kind)) return;
    const group = shape('g', { 'data-index': i }, undefined, artwork);
    drawMark(group, mark, geometry[active].scale);
  });
}
function draw() {
  if (!doc || preview) return;
  overlay.replaceChildren();
  overlay.classList.toggle('drag-mark', gesture?.kind === 'move');
  if (gesture?.draft) {
    if (gesture.draft.kind === 'text') {
      const label = textLayer.querySelector('[data-index="' + gesture.id + '"]');
      if (label) gesture.box = placeLabel(label, gesture.draft);
    } else if (gesture.draft.kind === 'mask') {
      drawMark(overlay, gesture.draft, geometry[active].scale);
    } else {
      const group = artwork.querySelector('[data-index="' + gesture.id + '"]');
      group.replaceChildren();
      drawMark(group, gesture.draft, geometry[active].scale);
    }
  }
  // Keep masks above both live layers, including when a mask is being dragged.
  for (const [i, m] of step().edits.marks.entries()) {
    if (m.kind === 'mask' && (!gesture?.draft || i !== gesture.id))
      drawMark(overlay, m, geometry[active].scale);
  }
  drawRing();
  frame();
  if (!crop && (!gesture || ['move', 'resize'].includes(gesture.kind))) return;
  const [l, t, r, b] = bounds(step());
  const scale = geometry[active].scale;
  const kind = crop ? 'crop' : gesture.kind;
  if (kind === 'brush') {
    drawMark(overlay, gesture, scale);
    return;
  }
  const [a, d, u, v] = crop || boxOf(gesture.start, gesture.end);
  if (kind === 'crop') {
    shape('path', {
      d:
        'M' +
        l +
        ' ' +
        t +
        'H' +
        r +
        'V' +
        b +
        'H' +
        l +
        'Z M' +
        a +
        ' ' +
        d +
        'H' +
        u +
        'V' +
        v +
        'H' +
        a +
        'Z',
      fill: '#0d272581',
      'fill-rule': 'evenodd',
    });
    shape('rect', {
      x: a,
      y: d,
      width: u - a,
      height: v - d,
      stroke: 'white',
      'stroke-width': 2,
      'vector-effect': 'non-scaling-stroke',
      fill: 'none',
    });
  } else {
    const points = kind === 'arrow' ? [...gesture.start, ...gesture.end] : [a, d, u, v];
    drawMark(overlay, { kind, points, ...drawingStyle(kind) }, scale);
  }
}
function drawMark(parent, mark, scale, color = mark.color || red) {
  const { kind, points, size = 100 } = mark;
  const [x, y, u, v] = points;
  const stroke = Math.max(2, Math.round(strokeOf(mark) * scale));
  if (kind === 'brush') {
    const width = Math.max(2, Math.round((strokeOf(mark) * scale * size) / 100));
    if (points.length === 2)
      shape('circle', { cx: x, cy: y, r: width / 2, fill: color }, undefined, parent);
    else
      shape(
        'polyline',
        {
          points: points.join(' '),
          fill: 'none',
          stroke: color,
          'stroke-width': width,
          'stroke-linecap': 'round',
          'stroke-linejoin': 'round',
        },
        undefined,
        parent,
      );
  } else if (kind === 'ellipse') {
    shape(
      'ellipse',
      {
        cx: (x + u) / 2,
        cy: (y + v) / 2,
        rx: Math.max(0, (u - x - stroke) / 2),
        ry: Math.max(0, (v - y - stroke) / 2),
        stroke: color,
        'stroke-width': stroke,
        fill: 'none',
      },
      undefined,
      parent,
    );
  } else if (kind === 'arrow') {
    const length = Math.hypot(u - x, v - y);
    if (!length) return;
    const head = Math.min(length * 0.65, (10 + 2 * strokeOf(mark)) * scale);
    const angle = (Math.atan2(v - y, u - x) * 180) / Math.PI;
    const ratio = Math.max(0, head - 1) / length;
    shape(
      'line',
      {
        x1: x,
        y1: y,
        x2: u - (u - x) * ratio,
        y2: v - (v - y) * ratio,
        stroke: color,
        'stroke-width': stroke,
      },
      undefined,
      parent,
    );
    shape(
      'path',
      {
        d: 'M0 0L-16 -8V8Z',
        transform: 'translate(' + u + ' ' + v + ') rotate(' + angle + ') scale(' + head / 16 + ')',
        fill: color,
      },
      undefined,
      parent,
    );
  } else {
    const mask = kind === 'mask';
    // Pillow draws outlines inside the rectangle. SVG centres them on its edges.
    const solid = mask || Math.min(u - x, v - y) <= stroke * 2;
    const inset = solid ? 0 : stroke / 2;
    shape(
      'rect',
      {
        x: x + inset,
        y: y + inset,
        width: u - x - 2 * inset,
        height: v - y - 2 * inset,
        stroke: mask ? '#171c1b' : solid ? 'none' : color,
        fill: mask ? '#171c1b' : solid ? color : 'none',
        'stroke-width': mask ? 1 : stroke,
        'vector-effect': mask ? 'non-scaling-stroke' : 'none',
      },
      undefined,
      parent,
    );
  }
}
function detachGesture() {
  const current = gesture;
  // Clear first so a resulting lostpointercapture cannot finish the same edit twice.
  gesture = null;
  if (current && overlay.hasPointerCapture(current.pointer))
    overlay.releasePointerCapture(current.pointer);
  return current;
}
function clearGesture() {
  const cancelled = detachGesture();
  selected = hovered = null;
  if (!writing) $('#tip').textContent = toolTip();
  syncStyles();
  selection.hidden = true;
  if (cancelled?.draft && !preview) {
    if (cancelled.draft.kind === 'text') renderLabels();
    else if (cancelled.draft.kind === 'mask') paint($('#base'), step(), index() + 1, 'editor');
    else renderArtwork();
  }
  if (cancelled?.kind === 'resize' && cancelled.id === RING) showSize(step().edits.ring);
  crop = null;
  $('#cropBar').hidden = true;
  draw();
}
function selectTool(name) {
  tool = name;
  overlay.classList.remove('over-mark', 'draw-over');
  overlay.dataset.mode = tool;
  $$('[data-tool]').forEach((el) => el.setAttribute('aria-pressed', el.dataset.tool === tool));
  clearGesture();
}
$$('[data-tool]').forEach((el) => (el.onclick = () => selectTool(el.dataset.tool)));
// Keep names stable across deletions and history changes, independently per screenshot and tool.
const lastMarkNumber = new Map();
function addMark(mark) {
  if (step().edits.marks.length >= 100) {
    draw();
    return message('每步最多添加 100 个标注', true);
  }
  const key = active + '/' + mark.kind;
  mark.listNo = (lastMarkNumber.get(key) || 0) + 1;
  lastMarkNumber.set(key, mark.listNo);
  change(() => step().edits.marks.push(mark));
  selectMark(step().edits.marks.length - 1);
}
// Choose the gesture once at pointerdown. Releasing Option/Alt partway
// through a stroke must not turn it into a move.
function drawOver(e) {
  return drawingTool() && e.altKey && !writing;
}
function updateDrawOver(e) {
  overlay.classList.toggle('draw-over', drawOver(e));
}
window.addEventListener('keydown', updateDrawOver);
window.addEventListener('keyup', updateDrawOver);
window.addEventListener('blur', () => {
  overlay.classList.remove('draw-over');
  interruptGesture();
});
overlay.onpointerdown = (e) => {
  if (e.button !== 0 || gesture || busy || writing || !e.isPrimary) return;
  const p = locationOf(e);
  const hit = tool === 'crop' || drawOver(e) ? null : hitMark(p);
  if (hit !== null) {
    startTransform(e, hit, 'move');
    return;
  }
  if (tool === 'text') {
    e.preventDefault();
    beginText(p);
    return;
  }
  if (tool === 'move') {
    selectMark(null);
    return;
  }
  capturePointer(e);
  clearGesture();
  gesture = {
    ...drawingStyle(tool),
    kind: tool,
    pointer: e.pointerId,
    start: p,
    end: p,
    x: e.clientX,
    y: e.clientY,
  };
  if (tool === 'brush') gesture.points = p.slice();
  draw();
};
function updateDrag(e) {
  const dx = e.clientX - gesture.x,
    dy = e.clientY - gesture.y;
  const distance = Math.hypot(dx, dy);
  if (gesture.kind === 'move' || gesture.kind === 'resize') {
    if (!gesture.moved && distance < 4) return;
    const f = factor();
    if (gesture.id !== RING) {
      if (!gesture.moved && gesture.original.kind === 'mask') paintWithoutMask(gesture.id);
      transformMark(gesture, Math.round(dx / f), Math.round(dy / f));
    } else if (gesture.kind === 'resize') {
      const delta = (dx + dy) / 2 / f / geometry[active].scale;
      gesture.size = clamp(step().edits.ring + Math.round(delta) * 5, 50, 300);
      showSize(gesture.size);
    } else {
      const [x, y] = step().point,
        [l, t, r, b] = bounds(step());
      gesture.point = [clamp(x + Math.round(dx / f), l, r - 1), clamp(y + Math.round(dy / f), t, b - 1)];
    }
    gesture.moved = true;
  } else if (gesture.kind === 'brush') {
    const points = gesture.points;
    const events = e.getCoalescedEvents?.() || [];
    for (const sample of [...events, e]) {
      const [x, y] = locationOf(sample);
      if (x === points.at(-2) && y === points.at(-1)) continue;
      if (points.length >= 16384) {
        // Decimate in pairs to keep even a very long stroke inside the API limit.
        const shorter = points.filter((_, i) => i % 4 < 2);
        points.length = 0;
        points.push(...shorter);
      }
      points.push(x, y);
    }
  } else {
    gesture.end = locationOf(e);
    if (gesture.kind === 'ellipse' && e.shiftKey) {
      const [x, y] = gesture.start,
        [u, v] = gesture.end;
      const side = Math.min(Math.abs(u - x), Math.abs(v - y));
      gesture.end = [x + Math.sign(u - x) * side, y + Math.sign(v - y) * side];
    }
  }
}
function drawingShape() {
  return ['rect', 'ellipse', 'arrow', 'mask'].includes(gesture?.kind);
}
// Prefer pointerup's exact coordinates. If it never arrives, settle the
// current shape before the next paint without touching a subsequent drag.
function deferShapeEnd(e) {
  const current = gesture;
  if (current.release) return;
  current.release = e;
  requestAnimationFrame(() => {
    if (gesture === current && current.release === e) finishGesture(e);
  });
}
function pointerMove(e) {
  if (!gesture) {
    if (e.target !== overlay || crop || writing || tool === 'crop') return;
    updateDrawOver(e);
    const hit = hitMark(locationOf(e));
    overlay.classList.toggle('over-mark', hit !== null);
    // Keep the button reachable across the gap from a shape to its corner.
    if (hit === null && !selection.hidden) {
      const b = selection.getBoundingClientRect();
      if (
        e.clientX >= b.left - 4 &&
        e.clientX <= b.right + 4 &&
        e.clientY >= b.top - 4 &&
        e.clientY <= b.bottom + 4
      )
        return;
    }
    if (hovered !== hit) {
      hovered = hit;
      frame();
    }
    return;
  }
  if (gesture.pointer !== e.pointerId) return;
  if (e.pointerType === 'mouse' && !(e.buttons & 1)) {
    // A fast drag can end with a button-up move before pointerup. It may
    // be the only event carrying the opposite corner of the rectangle.
    if (drawingShape()) return deferShapeEnd(e);
    return interruptGesture();
  }
  gesture.release = null;
  updateDrag(e);
  draw();
}
window.addEventListener('pointermove', pointerMove, true);
picture.onpointerleave = () => {
  if (!gesture && hovered !== null) {
    hovered = null;
    frame();
  }
};
// The handle and the SVG receiving capture are siblings. A release can reach
// either one, or another element entirely if the browser drops capture.
window.addEventListener(
  'pointerup',
  (e) => {
    if (gesture?.pointer === e.pointerId) finishGesture(e);
  },
  true,
);
window.addEventListener(
  'pointercancel',
  (e) => {
    if (gesture?.pointer === e.pointerId) interruptGesture();
  },
  true,
);
overlay.onlostpointercapture = (e) => {
  if (e.target !== overlay || gesture?.pointer !== e.pointerId) return;
  // Capture loss can precede the first move or release. Let the window
  // finish a shape from its actual endpoint, even outside the SVG.
  if (!drawingShape()) return interruptGesture();
  if (e.pointerType === 'mouse' && !(e.buttons & 1)) deferShapeEnd(e);
};
window.addEventListener(
  'pointerdown',
  (e) => {
    // If the release was missed entirely, the next press ends the stale drag.
    if (e.button !== 0 || gesture?.pointer !== e.pointerId) return;
    if (drawingShape()) {
      finishGesture(gesture.release);
      return;
    }
    interruptGesture();
    e.preventDefault();
    e.stopPropagation();
  },
  true,
);
overlay.ondblclick = (e) => {
  if (tool === 'crop' || drawOver(e) || writing || busy) return;
  const hit = hitMark(locationOf(e));
  const m = step().edits.marks[hit];
  if (m?.kind === 'text') beginText(m.points, hit);
};
function interruptGesture() {
  if (!gesture) return;
  // An interruption has no reliable end coordinates. Keep the last displayed
  // transform, but don't create a new annotation from an unfinished stroke.
  if (gesture.kind === 'resize' || gesture.kind === 'move') finishGesture();
  else clearGesture();
}
function finishGesture(e) {
  if (e && e.type !== 'lostpointercapture') updateDrag(e);
  const { kind, start, end, point, size, id, draft, original, points, editOnClick } = detachGesture();
  if (kind === 'move' || kind === 'resize') {
    if (id !== RING) {
      if (draft && JSON.stringify(draft) !== JSON.stringify(original))
        change(() => (step().edits.marks[id] = draft));
      else if (e && !draft && editOnClick) {
        beginText(original.points, id);
        return;
      } else if (draft) refresh();
      else draw();
      selectMark(id);
      return;
    }
    if (point && point.some((v, i) => v !== step().point[i])) change(() => (step().point = point));
    else if (size && size !== step().edits.ring) change(() => (step().edits.ring = size));
    else draw();
    selectMark(RING);
    return;
  }
  if (kind === 'brush') {
    addMark({ kind, points, ...drawingStyle(kind) });
    return;
  }
  const rect = boxOf(start, end);
  const width = rect[2] - rect[0],
    height = rect[3] - rect[1];
  if (kind === 'crop') {
    if (Math.min(width, height) < Math.ceil(40 * geometry[active].scale)) {
      draw();
      return message('裁剪区域太小，请扩大选区');
    }
    crop = rect;
    $('#cropSize').textContent = width + ' × ' + height;
    $('#cropBar').hidden = false;
    draw();
    return;
  }
  if (kind === 'arrow' ? Math.max(width, height) < 5 : Math.min(width, height) < 3) {
    draw();
    return message(tools[tool]);
  }
  addMark({ kind, ...drawingStyle(kind), points: kind === 'arrow' ? [...start, ...end] : rect });
}
$('#applyCrop').onclick = () => {
  const [l, t, r, b] = crop;
  const recenter = !contains(crop, step().point);
  change(() => {
    step().edits.crop = crop;
    if (recenter) step().point = [Math.floor((l + r) / 2), Math.floor((t + b) / 2)];
  }, true);
  selectTool('move');
  if (recenter) message('原点击位置在选区外，特写中心已移至选区中央');
};
$('#cancelCrop').onclick = clearGesture;

// The server returns the same escaped section markup and Markdown used in export.
// The shadow root isolates the document stylesheet from the editing controls.
let proofController;
function scheduleDocument(immediate = false) {
  const token = ++previewToken;
  clearTimeout(previewTimer);
  proofController?.abort();
  previewTimer = setTimeout(
    async () => {
      if (!preview) return;
      proofController = new AbortController();
      try {
        const r = await post('document', doc, proofController.signal);
        const data = await r.json();
        if (token !== previewToken || !preview) return;
        $('#markdown').textContent = data.markdown;
        if (format === 'markdown') return;
        const was = $('#paper').scrollTop;
        const style = document.createElement('style');
        style.textContent =
          data.style.replace(':root', ':host').replace('body {', '.guide-body {') +
          ' img:not([src]){width:100%;visibility:hidden}';
        const root = document.createElement('div');
        root.className = 'guide-body';
        root.innerHTML = data.html;
        const old = proof.querySelectorAll('img');
        root.querySelectorAll('img').forEach((img, i) => {
          const prev = old[i];
          if (
            prev &&
            prev.dataset.number === img.dataset.number &&
            prev.dataset.view === img.dataset.view
          ) {
            prev.alt = img.alt;
            img.replaceWith(prev);
          }
        });
        discard(proof);
        proof.replaceChildren(style, root);
        proof.querySelectorAll('img').forEach((img) => {
          const n = Number(img.dataset.number);
          const s = doc.steps[n - 1],
            box = bounds(s),
            scale = geometry[s.id].scale;
          const focus = img.dataset.view === 'focus';
          const width = box[2] - box[0],
            height = box[3] - box[1];
          img.width = focus ? Math.min(width, Math.round(scale * 480)) : width;
          img.height = focus ? Math.min(height, Math.round(scale * 270)) : height;
          img.style.aspectRatio = img.getAttribute('width') + '/' + img.getAttribute('height');
          if (requests.has(img)) paint(img, doc.steps[n - 1], n, img.dataset.view);
          else lazy.observe(img);
        });
        $('#paper').scrollTop = was;
        if (immediate) {
          const section = proof.querySelectorAll('section')[index()];
          if (section && index() > 0)
            $('#paper').scrollTop +=
              section.getBoundingClientRect().top - $('#paper').getBoundingClientRect().top;
          else $('#paper').scrollTop = 0;
        }
      } catch (err) {
        if (err.name !== 'AbortError') message(err.message, true);
      }
    },
    immediate ? 0 : 180,
  );
}
function expandEditor(expanded) {
  $('#workspace').classList.toggle('expanded', expanded);
  const button = $('#expand');
  button.setAttribute('aria-pressed', expanded);
  button.title = expanded ? '退出全屏 (Esc)' : '全屏编辑 (F)';
  button.setAttribute('aria-label', button.title);
  button.querySelector('i').innerHTML = icon(expanded ? 'collapse' : 'expand');
  button.querySelector('span').textContent = expanded ? '退出全屏' : '全屏';
  layout();
}
$('#expand').onclick = () => expandEditor(!$('#workspace').classList.contains('expanded'));
function togglePreview() {
  if (crop) return message('请先应用或取消裁剪');
  if (!preview) expandEditor(false);
  preview = !preview;
  $('#preview').innerHTML = preview ? icon('pen') + '返回编辑' : icon('eye') + '预览文档';
  $('#preview').setAttribute('aria-pressed', preview);
  $('#studio').hidden = preview;
  $('#proof').hidden = !preview;
  if (!preview) {
    ++previewToken;
    proofController?.abort();
    discard(proof);
    proof.replaceChildren();
  }
  refresh();
}
$('#preview').onclick = togglePreview;
$$('[data-format]').forEach(
  (b) =>
    (b.onclick = () => {
      format = b.dataset.format;
      $$('[data-format]').forEach((el) => el.setAttribute('aria-pressed', el === b));
      $('#html').hidden = format !== 'html';
      $('#markdown').hidden = format !== 'markdown';
      scheduleDocument(true);
    }),
);
function offsetMark(id, dx, dy, duplicate = false) {
  const s = step();
  const [l, t, r, b] = bounds(s);
  if (id === RING) {
    if (duplicate) return message('每步只有一个点击圈，可用圆形工具添加其他标记');
    const [x, y] = s.point;
    const point = [clamp(x + dx, l, r - 1), clamp(y + dy, t, b - 1)];
    if (point[0] === x && point[1] === y) return;
    change(() => (s.point = point));
  } else {
    const original = s.edits.marks[id],
      startBox = markBox(id);
    if (!startBox) return;
    if (duplicate) {
      const offset = Math.round(16 * geometry[active].scale);
      dx = startBox[2] + offset > r ? -offset : offset;
      dy = startBox[3] + offset > b ? -offset : offset;
    }
    const move = { original, startBox, kind: 'move' };
    transformMark(move, dx, dy);
    if (duplicate) return addMark(move.draft);
    if (move.box[0] === startBox[0] && move.box[1] === startBox[1]) return;
    change(() => (s.edits.marks[id] = move.draft));
  }
  selectMark(id);
}
document.addEventListener('keydown', (e) => {
  if (!doc || busy || e.isComposing || writing) return;
  if (e.key === 'Escape') {
    if (preview) togglePreview();
    else if (crop || gesture) selectTool('move');
    else if ($('#workspace').classList.contains('expanded')) expandEditor(false);
    else if (batch) $('#batch').click();
    else selectTool('move');
    return;
  }
  const mod = e.metaKey || e.ctrlKey,
    key = e.key.toLowerCase();
  if (mod && (key === 'z' || key === 'y')) {
    e.preventDefault();
    if (key === 'y' || e.shiftKey) historyChange(future, past);
    else historyChange(past, future);
    return;
  }
  if (e.target.matches('input,textarea,[contenteditable]') || gesture || crop) return;
  if (!preview && selected !== null && !e.altKey) {
    if (mod && key === 'd' && !e.shiftKey) {
      e.preventDefault();
      if (!e.repeat) offsetMark(selected, 0, 0, true);
      return;
    }
    if (!mod && (key === 'delete' || key === 'backspace')) {
      e.preventDefault();
      deleteMark(selected);
      return;
    }
  }
  if (mod) return;
  if (key === 'f' && !preview && !e.altKey && !e.repeat) {
    e.preventDefault();
    $('#expand').click();
    return;
  }
  const delta = { ArrowUp: -1, ArrowLeft: -1, ArrowDown: 1, ArrowRight: 1 }[e.key];
  if (!delta) return;
  e.preventDefault();
  const to = index() + delta;
  if (e.altKey) move(active, to);
  else if (selected !== null && !preview) {
    const pixels = delta * (e.shiftKey ? 10 : 1);
    const horizontal = e.key === 'ArrowLeft' || e.key === 'ArrowRight';
    offsetMark(selected, horizontal ? pixels : 0, horizontal ? 0 : pixels);
  } else if (doc.steps[to]) choose(doc.steps[to].id);
});
$('#save').onclick = async () => {
  if (crop || gesture) return message('请先完成或取消当前操作');
  busy = true;
  historyButtons();
  $('#workspace').inert = true;
  $('header').inert = true;
  $('#save').disabled = true;
  $('#save span').textContent = '正在导出…';
  try {
    const r = await post('export', doc);
    const result = await r.json();
    ++previewToken;
    clearTimeout(previewTimer);
    proofController?.abort();
    lazy.disconnect();
    for (const img of requests.keys()) release(img);
    $('main').remove();
    $('header').remove();
    $('#done code').textContent = result.output;
    $('#done').hidden = false;
    $('#notice').hidden = true;
    past.length = future.length = 0;
    clearTimeout(draftTimer);
    doc = null;
  } catch (err) {
    busy = false;
    historyButtons();
    $('#workspace').inert = $('header').inert = false;
    $('#save').disabled = false;
    $('#save span').textContent = '保存并导出';
    message('导出失败：' + err.message, true);
  }
};
async function init() {
  const response = await fetch('data');
  if (!response.ok) throw Error('无法连接本地服务');
  const data = await response.json();
  // Older local servers used to load this script directly from disk.
  const supported = data.markKinds ?? ['mask', 'rect', 'arrow', 'text'];
  const unavailable = [];
  for (const [kind, name] of Object.entries(labels)) {
    if (supported.includes(kind)) continue;
    const button = document.querySelector('[data-tool="' + kind + '"]');
    button.disabled = true;
    button.title = '当前录制进程不支持' + name + '，下次启动录制时可用';
    unavailable.push(name);
  }
  if (unavailable.length) {
    message(
      '本次录制使用旧版服务，暂不支持' + unavailable.join('、') + '。可继续编辑并导出已有步骤。',
      true,
    );
  }
  geometry = data.geometry;
  initStyles(data);
  doc = {
    title: data.title,
    steps: data.windows.map((window, id) => ({
      id,
      window,
      title: '',
      description: '',
      view: data.view,
      point: geometry[id].point.slice(),
      edits: { crop: null, marks: [], ring: 100 },
    })),
  };
  active = 0;
  initDraft(data);
  selectTool('move');
  $('#workspace').inert = false;
  $('#save').disabled = $('#preview').disabled = false;
  refresh();
}
init().catch((err) => message('载入失败：' + err.message, true));
