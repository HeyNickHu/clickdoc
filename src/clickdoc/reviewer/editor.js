'use strict';
const $ = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));
const icons = {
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
  move: '点击或拖动定位红圈',
  crop: '拖出需要保留的区域',
  mask: '拖出实心遮挡区域',
  arrow: '从箭尾拖到箭头位置',
  rect: '拖出矩形边框',
  text: '点选文字起始位置',
};
const labels = { mask: '打码', arrow: '箭头', rect: '矩形', text: '文字' };
const list = $('#list'),
  surface = $('#surface'),
  picture = $('#picture'),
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
  labelPoint = null,
  editingText = null,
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
    body: JSON.stringify(body),
    signal,
  });
  if (!r.ok) throw Error((await r.json()).error || '请求失败');
  return r;
}

// Keep only the current blobs. When history or selection changes, late responses
// must never overwrite newer images (especially a recently redacted step).
const requests = new Map();
function release(img) {
  const req = requests.get(img);
  if (!req) return;
  req.controller.abort();
  if (req.url) URL.revokeObjectURL(req.url);
  requests.delete(img);
  img.removeAttribute('src');
}
function paint(img, s, number, mode) {
  const key = JSON.stringify([
    s.id,
    mode,
    mode === 'editor' ? 0 : number,
    mode === 'editor' ? null : s.point,
    s.edits,
  ]);
  if (requests.get(img)?.key === key) return;
  release(img);
  const req = { key, controller: new AbortController() };
  requests.set(img, req);
  const editor = mode === 'editor';
  if (editor) {
    // Preserve the scroll position of a zoomed image while edits are rendered.
    picture.style.visibility = 'hidden';
    $('#loading').hidden = false;
    $('#loading').textContent = '正在载入截图…';
  }
  async function load() {
    const r = await post('render', { step: s, number, mode }, req.controller.signal);
    const blob = await r.blob();
    if (requests.get(img) !== req) return;
    req.url = URL.createObjectURL(blob);
    img.src = req.url;
    await img.decode();
    if (requests.get(img) !== req) return;
    if (editor) {
      $('#loading').hidden = true;
      picture.hidden = false;
      picture.style.visibility = 'visible';
      layout();
    }
  }
  load().catch((err) => {
    if (requests.get(img) !== req) return;
    release(img);
    if (editor) $('#loading').textContent = '截图加载失败';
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
function snapshot() {
  return JSON.stringify({ doc, active });
}
function remember(key = null) {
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
        '<span class="ordinal"></span><div class="thumb"><img alt="" draggable="false"><span></span></div><button class="grip" title="拖动排序">' +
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
      release(img);
      img.dataset.version = version;
      lazy.unobserve(img);
      lazy.observe(img);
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
function renderMarks() {
  const s = step(),
    box = bounds(s);
  $('#restore').hidden = !s.edits.crop;
  $('#dimensions').textContent = box[2] - box[0] + ' × ' + (box[3] - box[1]) + ' px';
  const marks = $('#marks');
  marks.innerHTML =
    '<div class="mark"><i class="dot">' +
    icon('target') +
    '</i><span>点击位置</span><button id="resetPoint" class="link">归位</button></div>';
  const original = geometry[s.id].point;
  const inside = contains(box, original);
  $('#resetPoint').disabled = !inside || original.every((v, i) => v === s.point[i]);
  $('#resetPoint').title = inside ? '恢复录制时的位置' : '原位置在裁剪范围外，请先还原裁剪';
  $('#resetPoint').onclick = () => change(() => (s.point = original.slice()));
  s.edits.marks.forEach((m, i) => {
    const row = document.createElement('div');
    row.className = 'mark';
    row.innerHTML = icon(m.kind) + '<span></span><button>' + icon('close') + '</button>';
    const text = m.text || labels[m.kind];
    row.querySelector('span').textContent = text;
    row.title = text;
    const button = row.querySelector('button');
    button.setAttribute('aria-label', '移除' + labels[m.kind]);
    button.onclick = () => change(() => s.edits.marks.splice(i, 1));
    if (m.kind === 'text') {
      const edit = document.createElement('button');
      edit.setAttribute('aria-label', '修改标注文字');
      edit.innerHTML = icon('pen');
      edit.onclick = () => {
        editingText = i;
        labelPoint = m.points;
        $('#labelText').value = m.text;
        $('#textDialog').showModal();
        $('#labelText').focus();
      };
      row.insertBefore(edit, button);
    }
    marks.append(row);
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
  $('#percent').textContent = Math.round(factor * 100) + '%';
  $('#minus').disabled = factor <= 0.025;
  $('#plus').disabled = factor >= 4;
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
function shape(tag, attrs, text) {
  const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  if (text !== undefined) el.textContent = text;
  overlay.append(el);
}
function draw() {
  if (!doc || preview) return;
  overlay.replaceChildren();
  const s = step(),
    scale = geometry[s.id].scale,
    n = index() + 1;
  const [l, t, r, b] = bounds(s);
  const [x, y] = gesture?.kind === 'move' ? gesture.end : s.point;
  const radius = 20 * scale,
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
  const red = '#ed2436';
  for (const [color, width] of [
    ['white', 5],
    [red, 3],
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
    fill: red,
    stroke: 'white',
    'stroke-width': 2 * scale,
  });
  shape(
    'text',
    {
      x: bx,
      y: by + 5.6 * scale,
      fill: 'white',
      'text-anchor': 'middle',
      'font-size': 16 * scale,
      'font-family': 'Arial,sans-serif',
      'font-weight': 700,
    },
    n,
  );
  if (!crop && (!gesture || gesture.kind === 'move')) return;
  const kind = crop ? 'crop' : gesture.kind;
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
  } else if (kind === 'arrow') {
    const [x1, y1] = gesture.start,
      [x2, y2] = gesture.end;
    const angle = (Math.atan2(y2 - y1, x2 - x1) * 180) / Math.PI;
    shape('line', { x1, y1, x2, y2, stroke: red, 'stroke-width': 3 * scale });
    shape('path', {
      d: 'M0 0L-16 -8V8Z',
      transform: 'translate(' + x2 + ' ' + y2 + ') rotate(' + angle + ') scale(' + scale + ')',
      fill: red,
    });
  } else {
    shape('rect', {
      x: a,
      y: d,
      width: u - a,
      height: v - d,
      stroke: kind === 'mask' ? 'none' : red,
      fill: kind === 'mask' ? '#171c1b' : 'none',
      'stroke-width': 3 * scale,
    });
  }
}
function clearGesture() {
  gesture = null;
  crop = null;
  $('#cropBar').hidden = true;
  draw();
}
function selectTool(name) {
  tool = name;
  overlay.dataset.tool = tool;
  $$('[data-tool]').forEach((el) => el.setAttribute('aria-pressed', el.dataset.tool === tool));
  $('#tip').textContent = tools[tool];
  clearGesture();
}
$$('[data-tool]').forEach((el) => (el.onclick = () => selectTool(el.dataset.tool)));
function addMark(mark) {
  if (step().edits.marks.length >= 100) return message('每步最多添加 100 个标注', true);
  change(() => step().edits.marks.push(mark));
}
overlay.onpointerdown = (e) => {
  if (e.button !== 0 || gesture || busy) return;
  const p = locationOf(e);
  if (tool === 'text') {
    editingText = null;
    labelPoint = p;
    $('#labelText').value = '';
    $('#textDialog').showModal();
    $('#labelText').focus();
    return;
  }
  overlay.setPointerCapture(e.pointerId);
  clearGesture();
  gesture = { kind: tool, pointer: e.pointerId, start: p, end: p };
  draw();
};
overlay.onpointermove = (e) => {
  if (gesture?.pointer !== e.pointerId) return;
  gesture.end = locationOf(e);
  draw();
};
overlay.onpointercancel = () => clearGesture();
overlay.onpointerup = (e) => {
  if (gesture?.pointer !== e.pointerId) return;
  const { kind, start } = gesture;
  const end = locationOf(e);
  gesture = null;
  if (kind === 'move') {
    change(() => (step().point = end));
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
  addMark({ kind, points: kind === 'arrow' ? [...start, ...end] : rect });
};
$('#applyCrop').onclick = () => {
  const [l, t, r, b] = crop;
  const recenter = !contains(crop, step().point);
  change(() => {
    step().edits.crop = crop;
    if (recenter) step().point = [Math.floor((l + r) / 2), Math.floor((t + b) / 2)];
  }, true);
  selectTool('move');
  if (recenter) message('原点击位置在选区外，红圈已移至中心，可拖动调整');
};
$('#cancelCrop').onclick = clearGesture;
$('#cancelText').onclick = () => $('#textDialog').close();
$('#textForm').onsubmit = (e) => {
  e.preventDefault();
  const text = $('#labelText').value.trim();
  if (!text) return;
  $('#textDialog').close();
  if (editingText !== null) change(() => (step().edits.marks[editingText].text = text));
  else addMark({ kind: 'text', points: labelPoint, text });
};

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
function togglePreview() {
  if (crop) return message('请先应用或取消裁剪');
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
document.addEventListener('keydown', (e) => {
  if (!doc || busy || e.isComposing || $('#textDialog').open) return;
  if (e.key === 'Escape') {
    if (preview) togglePreview();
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
  if (e.target.matches('input,textarea,[contenteditable]') || gesture || crop || mod) return;
  const delta = { ArrowUp: -1, ArrowLeft: -1, ArrowDown: 1, ArrowRight: 1 }[e.key];
  if (!delta) return;
  e.preventDefault();
  const to = index() + delta;
  if (e.altKey) move(active, to);
  else if (doc.steps[to]) choose(doc.steps[to].id);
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
    $('#textDialog').remove();
    past.length = future.length = 0;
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
  geometry = data.geometry;
  doc = {
    title: data.title,
    steps: data.windows.map((window, id) => ({
      id,
      window,
      title: '',
      description: '',
      view: data.view,
      point: geometry[id].point.slice(),
      edits: { crop: null, marks: [] },
    })),
  };
  active = 0;
  selectTool('move');
  $('#workspace').inert = false;
  $('#save').disabled = $('#preview').disabled = false;
  refresh();
}
init().catch((err) => message('载入失败：' + err.message, true));
