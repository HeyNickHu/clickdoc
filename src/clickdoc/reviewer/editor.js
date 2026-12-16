'use strict';
const $ = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));
const icons = {
  copy: 'M8 8h12v13H8zM4 16V3h12',
  replace: 'M4 8h16l-4-4m4 12H4l4 4',
  front: 'M4 4h16M6 13l6-6 6 6M12 7v14',
  back: 'M4 20h16M6 11l6 6 6-6M12 17V3',
  unlock: 'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0M12 14v3',
  lock: 'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 14v3',
  invisible: 'M3 3l18 18M9 5Q16 3 22 12l-3 4M5 8l-3 4q6 9 14 6',
  more: 'M4 12a1 1 0 1 1 2 0 1 1 0 1 1-2 0M11 12a1 1 0 1 1 2 0 1 1 0 1 1-2 0M18 12a1 1 0 1 1 2 0 1 1 0 1 1-2 0',
  move: 'M4 3l16 9-7 1 4 7-3 2-4-7-5 5z',
  lens: 'M17 17l5 5M19 11a8 8 0 1 1-16 0 8 8 0 1 1 16 0M7 11h8M11 7v8',
  ellipse: 'M22 12a10 8 0 1 1-20 0 10 8 0 1 1 20 0',
  brush: 'M9 14 18 3q2-2 3 1L12 16M9 14q-4-1-4 3 0 2-3 3 10 3 10-4z',
  pen: 'M4 16 17 3l4 4L8 20l-5 1z M14 6l4 4',
  undo: 'M8 4 3 9l5 5M3 9h11a6 6 0 0 1 0 12h-3',
  redo: 'M16 4l5 5-5 5m5-5H10a6 6 0 0 0 0 12h3',
  eye: 'M2 12Q12-4 22 12Q12 28 2 12M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  export: 'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  folder: 'M2 7V5a2 2 0 0 1 2-2h5l3 3h8a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7Zm0 2h20',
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
  move: '拖动空白处框选 · Shift 多选 · 拖右下角缩放',
  ellipse: '拖出圆形或椭圆，按住 Shift 画正圆',
  brush: '按住自由绘图，松开完成一笔',
  crop: '拖出需要保留的区域',
  mask: '拖出实心遮挡区域',
  arrow: '从箭尾拖到箭头位置',
  rect: '拖出矩形边框',
  text: '连续点击添加文字，拖动已有文字移位',
};
const labels = {
  lens: '放大镜',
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
const isNote = (s) => s?.kind === 'text';
const geo = (s) => geometry[s.asset ?? s.id];
const bounds = (s) => s.edits.crop || [0, 0, geo(s).width, geo(s).height];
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
// Keep compressed, already-redacted thumbnails only. Decoded bitmaps are released
// when a row leaves the scroll buffer, even in a very long document.
const thumbnails = new Map();
let thumbnailBytes = 0;
function cacheThumbnail(key, blob) {
  if (thumbnails.has(key) || blob.size > 512 * 1024) return;
  thumbnails.set(key, blob);
  thumbnailBytes += blob.size;
  while (thumbnailBytes > 8 * 1024 * 1024 || thumbnails.size > 120) {
    const oldest = thumbnails.keys().next().value;
    thumbnailBytes -= thumbnails.get(oldest).size;
    thumbnails.delete(oldest);
  }
}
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
  for (const mark of masks) drawMark(svg, mark, geo(s).scale);
  img.after(svg);
  return svg;
}

function paint(img, s, number, mode) {
  const editor = mode === 'editor';
  // Keep the bitmap stable while editing. Only redactions need to be baked
  // into it. Thumbnails, document previews and exports still use Pillow.
  const masks = s.edits.marks.filter((m) => m.kind === 'mask' && (!editor || !m.hidden));
  if (editor) s = { ...s, edits: { ...s.edits, ringIndex: undefined, marks: masks } };
  const edits = editor ? [s.edits.crop, masks] : s.edits;
  const options = mode === 'full' || mode === 'focus' ? imageOptions() : undefined;
  const key = JSON.stringify([
    s.id,
    s.asset,
    mode,
    editor ? null : [number, s.point],
    edits,
    options,
  ]);
  const previous = requests.get(img);
  if (previous?.key === key) return;
  const canCover = editor || mode === 'thumb';
  const frameKey = JSON.stringify([s.id, s.asset, mode, s.edits.crop, canCover ? null : masks]);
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
    let blob = mode === 'thumb' && thumbnails.get(key);
    if (!blob) {
      const r = await post(
        'render',
        { step: s, number, mode, imageOptions: options },
        req.controller.signal,
      );
      blob = await r.blob();
      if (mode === 'thumb' && !req.controller.signal.aborted) cacheThumbnail(key, blob);
    }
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
        if (step()?.edits.marks.some((m) => m.kind === 'lens')) renderArtwork();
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
      if (mode === 'thumb') delete img.thumbVersion;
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
      const img = e.target;
      if (!e.isIntersecting) {
        if (doc?.steps.length >= 24) release(img);
        continue;
      }
      if (!img.isConnected) continue;
      const n = Number(img.dataset.number);
      if (doc?.steps[n - 1] && !isNote(doc.steps[n - 1]))
        paint(img, doc.steps[n - 1], n, img.dataset.view);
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
// Both project and temporary drafts stay out of browser storage.
let draftRevision = 0,
  draftTimer;
const draftStatus = $('#draftStatus');
function draftState(text, error = '') {
  draftStatus.classList.toggle('error', !!error);
  draftStatus.disabled = !error;
  draftStatus.title = error
    ? error + '，点击重试'
    : projectId
      ? '原图和修改保存在本机项目库'
      : '草稿仅在本机审核期间可用，请保持终端运行';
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
  if (projectId) return saveProject();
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
  draftState(projectId ? '已保存到本地' : '草稿已恢复');
}

function snapshot() {
  // Keep immutable branding strings shared instead of duplicating them in every undo entry.
  const { publication, ...content } = doc;
  return { content: JSON.stringify(content), publication, active };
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
  const saved = from.pop();
  active = saved.active;
  doc = JSON.parse(saved.content);
  if (saved.publication) doc.publication = saved.publication;
  expandChapter();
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
  expandChapter();
  zoom = null;
  scheduleDraft();
  refresh();
  if (preview && designing) scheduleDocument(true);
}
function syncStepActions() {
  $('#insert').hidden = $('#recordMore').hidden = batch || !projectId;
  $('#recordMore').title = doc.steps.length ? '在第 ' + (index() + 1) + ' 步后补录' : '补录步骤';
  $('#batch').hidden = !doc.steps.length;
  $('#bulk').hidden = !batch;
  $('#batch').textContent = batch ? '完成' : '多选';
  $('#deleteMany').disabled = !checked.size;
  $('#deleteMany').textContent = checked.size ? '删除所选 (' + checked.size + ')' : '删除所选';
  $('#all').textContent = checked.size === doc.steps.length ? '取消全选' : '全选';
}
function remove(ids) {
  if (!ids.size) return;
  const i = index(),
    n = ids.size;
  change(() => {
    let incoming = '';
    doc.steps = doc.steps.filter((s) => {
      if (ids.has(s.id)) {
        incoming = s.chapter || incoming;
        return false;
      }
      if (incoming && !s.chapter) s.chapter = incoming;
      incoming = '';
      return true;
    });
    if (!step()) active = doc.steps[Math.min(i, doc.steps.length - 1)]?.id ?? null;
    batch = false;
    checked.clear();
  }, ids.has(active));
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
    const rows = $$('#list .item');
    at = rows.findIndex((row) => {
      if (row.hidden) return false;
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
  $$('.chapterBar').forEach((b) => b.remove());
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
        '</button><input type="checkbox"><button class="removeStep" title="删除步骤">' +
        icon('close') +
        '</button>';
      const removeStep = row.querySelector('.removeStep');
      removeStep.onpointerdown = (e) => e.stopPropagation();
      removeStep.onclick = (e) => {
        e.stopPropagation();
        remove(new Set([s.id]));
      };
      const check = row.querySelector('input');
      row.onpointerdown = (e) => {
        if (e.pointerType === 'mouse' || e.target.closest('.grip')) dragStep(e, s.id);
      };
      if (projectId) addInsertionButton(row, s.id);
      row.tabIndex = 0;
      row.setAttribute('aria-haspopup', 'menu');
      row.oncontextmenu = (e) => stepMenu(e, row, s.id);
      row.onkeydown = (e) => {
        if (e.shiftKey && e.key === 'F10') return stepMenu(e, row, s.id);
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
          syncStepActions();
        } else choose(s.id);
      };
    }
    existing.delete(s.id);
    const title = plainTitle(s, i);
    const version = JSON.stringify([i, s.asset, s.point, s.edits]);
    const selected = s.id === active;
    const checkState = checked.has(s.id);
    if (
      row.lastTitle === title &&
      row.lastVersion === version &&
      row.lastBatch === batch &&
      row.lastSelected === selected &&
      row.lastChecked === checkState &&
      row.querySelector('img').thumbVersion !== undefined
    ) {
      if (list.children[i] !== row) list.insertBefore(row, list.children[i] || null);
      return;
    }
    Object.assign(row, {
      lastTitle: title,
      lastVersion: version,
      lastBatch: batch,
      lastSelected: selected,
      lastChecked: checkState,
    });
    row.className = 'item' + (selected ? ' active' : '');
    row.querySelector('.ordinal').textContent = pad(i + 1);
    row.setAttribute('aria-current', s.id === active ? 'step' : 'false');
    row.querySelector('.thumb span').textContent = title;
    row.querySelector('.thumb').title = title;
    const check = row.querySelector('input');
    check.hidden = !batch;
    check.checked = checked.has(s.id);
    check.setAttribute('aria-label', '选择第 ' + (i + 1) + ' 步');
    row.querySelector('.grip').hidden = batch;
    const removeStep = row.querySelector('.removeStep');
    removeStep.hidden = batch;
    removeStep.setAttribute('aria-label', '删除第 ' + (i + 1) + ' 步');
    row.querySelector('.grip').setAttribute('aria-label', '拖动第 ' + (i + 1) + ' 步排序');
    if (list.children[i] !== row) list.insertBefore(row, list.children[i] || null);
    const img = row.querySelector('img');
    row.classList.toggle('textOnly', isNote(s));
    if (isNote(s)) {
      lazy.unobserve(img);
      release(img);
      delete img.thumbVersion;
      return;
    }
    img.dataset.number = i + 1;
    img.dataset.view = 'thumb';
    if (img.thumbVersion !== version) {
      img.thumbVersion = version;
      if (requests.has(img)) paint(img, s, i + 1, 'thumb');
      else lazy.observe(img);
    }
  });
  existing.forEach((row) => {
    discard(row);
    row.remove();
  });
  syncStepActions();
  renderChapters();
}
function showSelection() {
  const row = $('.item.active');
  if (!row || batch || row.hidden) return;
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
function syncTitleWidth() {
  const title = $('#title');
  $('.guide i').dataset.title = title.value || title.placeholder;
}
function editField(input, key, isGuide = false) {
  input.oninput = () => {
    remember(input.id);
    if (isGuide) {
      doc.title = input.value;
      syncTitleWidth();
    } else step()[key] = input.value;
    if (!isGuide && key === 'title') {
      const title = plainTitle(step(), index());
      $('.item.active').lastTitle = title;
      $('.item.active .thumb span').textContent = title;
      $('.item.active .thumb').title = title;
    }
    if (preview) scheduleDocument();
    else if (isNote(step())) showNote();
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
const hasStroke = (kind) => ['brush', 'rect', 'ellipse', 'arrow', 'lens'].includes(kind);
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
  if (!doc || !step() || $('#styles').hidden) return;
  const mark = writing || step().edits.marks[selected];
  const kind = writing ? 'text' : selected === RING ? 'ring' : mark?.kind || tool;
  const color =
    kind === 'ring' ? step().edits.ringColor || red : mark ? mark.color || red : defaults.color;
  const width = strokeOf(mark || { ...defaults, kind });
  for (const b of $$('#colors button')) {
    b.disabled = multi.size > 0 || ['mask', 'crop'].includes(kind);
    b.setAttribute('aria-pressed', !b.disabled && b.dataset.color === color);
  }
  for (const b of $$('#strokes button')) {
    b.disabled = multi.size > 0 || (!hasStroke(kind) && kind !== 'move');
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
  const member = gesture?.members?.find((m) => m.id === id);
  if (member?.draft) return member.box;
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
  let interior = null;
  for (const i of layerOrder().reverse()) {
    if (!editable(i)) continue;
    if (i === RING) {
      if (!ringBounds) continue;
      const [cx, cy] = step().point,
        [bx, by, badge] = badgePosition;
      if (
        Math.hypot(x - cx, y - cy) <= ringRadius() + tolerance ||
        Math.hypot(x - bx, y - by) <= badge + tolerance
      )
        return RING;
      continue;
    }
    const m = step().edits.marks[i];
    if (m.kind === 'mask' || m.kind === 'lens') {
      if (contains(m.points, p)) return i;
      continue;
    }
    if (m.kind === 'arrow' || m.kind === 'brush') {
      if (
        nearPath(p, m.points, tolerance + (strokeOf(m) * geo(step()).scale * (m.size || 100)) / 200)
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
    } else if (
      x >= l - tolerance &&
      x <= r + tolerance &&
      y >= t - tolerance &&
      y <= b + tolerance
    ) {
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
  const { width, height } = geo(step());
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
          ? 1 + (dx + dy) / (24 * geo(step()).scale)
          : Math.hypot(sx, sy) / Math.hypot(w, h);
      draft.size = clamp(Math.round((m.size || 100) * ratio), 50, 400);
    }
    box = pathBounds(points);
  } else if (m.kind === 'lens') {
    const ratio = clamp(
      1 + (w * dx + h * dy) / (w * w + h * h),
      Math.min(1, 6 / Math.min(w, h)),
      Math.min((u - x) / w, (v - y) / h),
    );
    box = [x, y, x + Math.round(w * ratio), y + Math.round(h * ratio)];
    draft = { ...m, points: box };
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
  const editOnClick =
    kind === 'move' && tool === 'text' && original?.kind === 'text' && selected === id;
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
  const edits = {
    ...s.edits,
    marks: s.edits.marks.filter((_, i) => (id instanceof Set ? !id.has(i) : i !== id)),
  };
  paint($('#base'), { ...s, edits }, index() + 1, 'editor');
}
function frame() {
  const id = multi.size ? null : writing ? writing.id : (hovered ?? selected);
  const row = id === null ? null : markRow(id);
  if (row !== highlightedRow) {
    highlightedRow?.classList.remove('highlighted');
    row?.classList.add('highlighted');
    highlightedRow = row;
  }
  const box = writing ? writing.box : id === null ? null : markBox(id);
  overlay.querySelector('.path-highlight')?.remove();
  selection.hidden = true;
  if (!box || crop || tool === 'crop' || (gesture && !['move', 'resize'].includes(gesture.kind)))
    return;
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
    if (
      hovered === id &&
      (mark.kind === 'brush' || mark.kind === 'arrow') &&
      row.matches(':hover')
    ) {
      const trace = shape('g', { class: 'path-highlight', 'pointer-events': 'none' });
      drawMark(trace, mark, geo(step()).scale, '#007aff');
    }
  }
  $('#resizeMark').hidden = !!writing;
  const label = writing ? '文字' : id === RING ? '点击圈' : labels[step().edits.marks[id].kind];
  $('#removeMark').setAttribute('aria-label', '删除' + label);
  $('#resizeMark').setAttribute('aria-label', '缩放' + label);
  $('#resizeMark').title = '拖动缩放' + label;
}
function selectMark(id) {
  resetGroup();
  hovered = null;
  selected = id;
  if (!writing) {
    const copy = navigator.platform.includes('Mac') ? '⌘D' : 'Ctrl+D';
    $('#tip').textContent =
      id === null
        ? toolTip()
        : '方向键微调 · ' + (id === RING ? '' : copy + ' 复制 · ') + 'Delete 删除';
  }
  syncStyles();
  frame();
  if (highlightedRow && !$('#properties').matches(':hover'))
    revealRow($('#details'), highlightedRow);
}
function deleteMark(id) {
  if (id === null || !editable(id)) return;
  removeLayers(new Set([id]));
  if (id === RING) {
    message('已移除点击圈和编号，可在右侧恢复');
  }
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
  const { width, height, scale } = geo(step());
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
  const order = layerOrder();
  step().edits.marks.forEach((m, i) => {
    if (m.kind !== 'text' || m.hidden || writing?.id === i) return;
    const label = document.createElement('textarea');
    label.className = 'canvas-text';
    label.readOnly = true;
    label.tabIndex = -1;
    label.wrap = 'off';
    label.value = m.text;
    label.dataset.index = i;
    label.style.zIndex = order.indexOf(i) + 1;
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
  locate.onclick = (e) => (e.shiftKey && !preview && !crop ? toggleSelection(id) : locateMark(id));
  // Reordering layers can fire pointerenter under a stationary cursor.
  // Only a real pointer move should override the current selection.
  row.onpointermove = (e) => {
    if (
      hovered === id ||
      e.pointerType === 'touch' ||
      preview ||
      writing ||
      gesture ||
      tool === 'crop' ||
      locate.disabled
    )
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
  const size = box[2] - box[0] + ' × ' + (box[3] - box[1]) + ' px';
  $('#percent').title = size + ' · 点击按原始尺寸显示';
  const visible = !!s.edits.ring;
  const order = layerOrder();
  setupLayer(ringRow, RING, order.indexOf(RING));
  $('#batchMask').hidden =
    !s.edits.marks.some((m) => m.kind === 'mask') || !doc.steps.some((t) => t !== s && !isNote(t));
  $('#toggleRing').innerHTML = visible ? icon('close') : '恢复点击圈';
  $('#toggleRing').classList.toggle('roundClose', visible);
  $('#toggleRing').setAttribute('aria-label', visible ? '移除点击圈' : '恢复点击圈');
  $('#ringControl').hidden = !visible;
  if (visible) showSize(s.edits.ring);
  const dot = ringRow.querySelector('.dot');
  dot.style.color = s.edits.ringColor || red;
  dot.style.filter = lightColors.includes(s.edits.ringColor) ? 'drop-shadow(0 0 1px #171c1b)' : '';
  const original = geo(s).point;
  const inside = contains(box, original);
  $('#resetPoint').hidden = !visible;
  $('#resetPoint').disabled =
    !editable(RING) || !inside || original.every((v, i) => v === s.point[i]);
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
        '<span></span></button>' +
        (m.kind === 'text'
          ? '<button aria-label="修改标注文字">' + icon('pen') + '</button>'
          : '') +
        '<button class="roundClose">' +
        icon('close') +
        '</button>';
      linkMark(row, i);
      row.lastElementChild.onclick = () => deleteMark(i);
    }
    setupLayer(row, i, order.indexOf(i));
    const name = markName(m);
    const locate = row.querySelector('.locate');
    const text = m.text ? name + ' · ' + m.text : name;
    const symbol = locate.querySelector('svg');
    symbol.style.color = m.kind === 'mask' ? '' : m.color || red;
    symbol.style.filter = lightColors.includes(m.color) ? 'drop-shadow(0 0 1px #171c1b)' : '';
    locate.querySelector('span').textContent = text;
    locate.setAttribute('aria-label', '定位' + name);
    row.lastElementChild.setAttribute('aria-label', '移除' + name);
    locate.title = '定位' + text;
    if (s.edits.crop) {
      const [x, y, u, v] = m.kind === 'text' ? labelGeometry(m, m.text).box : markBox(i);
      if (x >= box[2] || y >= box[3] || u <= box[0] || v <= box[1]) {
        locate.querySelector('span').textContent += ' · 裁剪外';
        locate.title += ' · 裁剪外';
      }
    }
    if (m.kind === 'text') locate.nextElementSibling.onclick = () => beginText(m.points, i);
  });
}
$('#restore').onclick = () => change(() => (step().edits.crop = null), true);
function refresh() {
  closeContext();
  clearGesture();
  historyButtons();
  renderList();
  showSelection();
  $('#title').value = doc.title;
  syncTitleWidth();
  const empty = !doc.steps.length;
  $('#emptySteps').hidden = !empty;
  $('#save').disabled = $('#preview').disabled = $('#properties').hidden = empty;
  if (empty) {
    if (preview) return togglePreview();
    expandEditor(false);
    release($('#base'));
    picture.hidden = $('#studio').hidden = $('#note').hidden = true;
    return;
  }
  syncExtras();
  if (designing) syncDesign();
  $('#position').textContent = pad(index() + 1) + ' / ' + pad(doc.steps.length);
  fields.title.placeholder = 'Step ' + (index() + 1);
  for (const [key, input] of Object.entries(fields)) input.value = step()[key] ?? '';
  $$('[data-view]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.view === step().view));
  const note = isNote(step());
  if (note && $('#workspace').classList.contains('expanded')) expandEditor(false);
  $('#imageFields').hidden = note;
  $('#note').hidden = !note || preview;
  $('#studio').hidden = note || preview;
  $('#replace').textContent = note ? '添加截图' : '替换截图';
  if (note) {
    release($('#base'));
    picture.hidden = true;
    showNote();
  } else renderMarks();
  if (preview) scheduleDocument(true, !designing);
  else if (note) return;
  else {
    paint($('#base'), step(), index() + 1, 'editor');
    renderArtwork();
    layout();
  }
}

// Image coordinates always refer to the original PNG. Cropping shifts only
// the viewport; zoom and device pixel ratio never change stored annotations.
function layout() {
  if (!doc || !step() || preview || isNote(step()) || picture.hidden) return;
  const [l, t, r, b] = bounds(step()),
    w = r - l,
    h = b - t;
  const padding = 2 * parseFloat(getComputedStyle(surface).paddingLeft);
  const fit = Math.min(
    (surface.clientWidth - padding) / w,
    (surface.clientHeight - padding) / h,
    1,
  );
  const factor = zoom || Math.max(0.001, fit);
  picture.style.width = w * factor + 'px';
  picture.style.height = h * factor + 'px';
  overlay.setAttribute('viewBox', [l, t, w, h].join(' '));
  for (const layer of artwork.children)
    layer.setAttribute('viewBox', overlay.getAttribute('viewBox'));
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
  const percent =
    gesture?.kind === 'resize' && gesture.id === RING ? gesture.size : step().edits.ring;
  return (20 * geo(step()).scale * percent) / 100;
}
function drawRing() {
  ringBounds = null;
  const s = step(),
    scale = geo(step()).scale,
    n = index() + 1;
  if (!s.edits.ring || s.edits.ringHidden) return;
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
      stroke: '#0667d9',
      'stroke-width': 1.5,
      'stroke-dasharray': '4 4',
      'vector-effect': 'non-scaling-stroke',
    });
    shape('circle', {
      cx,
      cy,
      r: 4 / factor(),
      fill: '#0667d9',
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
  const [l, t, r, b] = bounds(step());
  layerOrder().forEach((i, rank) => {
    const mark = layerState(i);
    if (mark.kind === 'text' || mark.hidden || (i === RING && step().edits.ringIndex == null))
      return;
    const group = shape(
      'svg',
      { 'data-index': i, viewBox: [l, t, r - l, b - t].join(' ') },
      undefined,
      artwork,
    );
    group.style.zIndex = rank + 1;
    if (i !== RING) drawMark(group, mark, geo(step()).scale);
  });
}
function draw() {
  if (!doc || !step() || preview || isNote(step())) return;
  overlay.replaceChildren();
  overlay.classList.toggle('drag-mark', ['move', 'group'].includes(gesture?.kind));
  for (const g of gesture?.members ?? (gesture ? [gesture] : [])) {
    if (!g.draft) continue;
    const selector = '[data-index="' + g.id + '"]';
    if (g.draft.kind === 'text') {
      const label = textLayer.querySelector(selector);
      if (label) g.box = placeLabel(label, g.draft);
    } else {
      const group = artwork.querySelector(selector);
      group.replaceChildren();
      drawMark(group, g.draft, geo(step()).scale);
    }
  }
  drawRing();
  const ringLayer = artwork.querySelector('[data-index="-1"]');
  if (ringLayer) ringLayer.replaceChildren(...overlay.children);
  frame();
  for (const i of multi) {
    const box = markBox(i);
    if (box) outline(box);
  }
  if (gesture?.kind === 'marquee') return outline(boxOf(gesture.start, gesture.end), true);
  if (!crop && (!gesture || ['move', 'resize', 'group'].includes(gesture.kind))) return;
  const [l, t, r, b] = bounds(step());
  const scale = geo(step()).scale;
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
      fill: '#11142181',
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
  if (kind === 'lens' && mark.source) {
    const [a, b, c, d] = mark.source,
      [l, t, r, f] = bounds(step());
    const ratio = Math.min((u - x) / (c - a), (v - y) / (d - b));
    const w = (c - a) * ratio,
      h = (d - b) * ratio,
      left = (x + u - w) / 2,
      top = (y + v - h) / 2;
    const dx = (x + u - a - c) / 2,
      dy = (y + v - b - d) / 2;
    const fraction = 1 / Math.max(1, Math.abs((2 * dx) / (c - a)), Math.abs((2 * dy) / (d - b)));
    shape(
      'line',
      {
        x1: (a + c) / 2 + dx * fraction,
        y1: (b + d) / 2 + dy * fraction,
        x2: (x + u) / 2,
        y2: (y + v) / 2,
        stroke: color,
        'stroke-width': stroke,
      },
      undefined,
      parent,
    );
    const border = (x, y, width, height) =>
      shape(
        'rect',
        {
          x: x + stroke / 2,
          y: y + stroke / 2,
          width: Math.max(0, width - stroke),
          height: Math.max(0, height - stroke),
          stroke: color,
          'stroke-width': stroke,
          fill: 'none',
        },
        undefined,
        parent,
      );
    border(a, b, c - a, d - b);
    const view = shape(
      'svg',
      {
        x: left,
        y: top,
        width: w,
        height: h,
        viewBox: [a, b, c - a, d - b].join(' '),
        overflow: 'hidden',
      },
      undefined,
      parent,
    );
    view.style.width = w + 'px';
    view.style.height = h + 'px';
    shape('rect', { x: a, y: b, width: c - a, height: d - b, fill: '#171c1b' }, undefined, view);
    const src = $('#base').getAttribute('src');
    if (src)
      shape(
        'image',
        { href: src, x: l, y: t, width: r - l, height: f - t, preserveAspectRatio: 'none' },
        undefined,
        view,
      );
    for (const m of step().edits.marks) if (m.kind === 'mask') drawMark(view, m, scale);
    border(left, top, w, h);
  } else if (kind === 'brush') {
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
  resetGroup();
  selected = hovered = null;
  if (!writing) $('#tip').textContent = toolTip();
  syncStyles();
  selection.hidden = true;
  if ((cancelled?.draft || cancelled?.members) && !preview && step() && !isNote(step())) {
    renderLabels();
    renderArtwork();
    paint($('#base'), step(), index() + 1, 'editor');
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
const toolKeys = {
  v: 'move',
  c: 'crop',
  m: 'mask',
  a: 'arrow',
  r: 'rect',
  o: 'ellipse',
  b: 'brush',
  t: 'text',
};
for (const [key, name] of Object.entries(toolKeys)) {
  const button = $('[data-tool="' + name + '"]');
  button.onclick = () => selectTool(name);
  button.title = button.textContent.trim() + ' (' + key.toUpperCase() + ')';
  button.setAttribute('aria-keyshortcuts', key.toUpperCase());
}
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
    if (e.shiftKey) {
      e.preventDefault();
      return toggleSelection(hit);
    }
    if (multi.has(hit)) {
      capturePointer(e);
      gesture = { ...groupDrag(), pointer: e.pointerId, x: e.clientX, y: e.clientY };
      return;
    }
    startTransform(e, hit, 'move');
    return;
  }
  if (tool === 'text') {
    e.preventDefault();
    beginText(p);
    return;
  }
  if (tool === 'move') {
    const ids = e.shiftKey ? currentSelection() : new Set();
    capturePointer(e);
    clearGesture();
    gesture = { kind: 'marquee', ids, pointer: e.pointerId, start: p, end: p };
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
  if (gesture.kind === 'group') {
    if (!gesture.started && distance < 4) return;
    if (!gesture.started && gesture.members.some((m) => m.original.kind === 'mask'))
      paintWithoutMask(multi);
    gesture.started = true;
    moveGroup(gesture, Math.round(dx / factor()), Math.round(dy / factor()));
  } else if (gesture.kind === 'move' || gesture.kind === 'resize') {
    if (!gesture.moved && distance < 4) return;
    const f = factor();
    if (gesture.id !== RING) {
      if (!gesture.moved && gesture.original.kind === 'mask') paintWithoutMask(gesture.id);
      transformMark(gesture, Math.round(dx / f), Math.round(dy / f));
    } else if (gesture.kind === 'resize') {
      const delta = (dx + dy) / 2 / f / geo(step()).scale;
      gesture.size = clamp(step().edits.ring + Math.round(delta) * 5, 50, 300);
      showSize(gesture.size);
    } else {
      const [x, y] = step().point,
        [l, t, r, b] = bounds(step());
      gesture.point = [
        clamp(x + Math.round(dx / f), l, r - 1),
        clamp(y + Math.round(dy / f), t, b - 1),
      ];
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
  if (tool === 'crop' || drawOver(e) || writing || busy || e.shiftKey || multi.size) return;
  const hit = hitMark(locationOf(e));
  const m = step().edits.marks[hit];
  if (m?.kind === 'text') beginText(m.points, hit);
};
function interruptGesture() {
  if (!gesture) return;
  // An interruption has no reliable end coordinates. Keep the last displayed
  // transform, but don't create a new annotation from an unfinished stroke.
  if (['resize', 'move', 'group'].includes(gesture.kind)) finishGesture();
  else clearGesture();
}
function finishGesture(e) {
  if (e && e.type !== 'lostpointercapture') updateDrag(e);
  const g = detachGesture();
  if (g.kind === 'marquee') return finishMarquee(g);
  if (g.kind === 'group') return finishGroup(g);
  const { kind, start, end, point, size, id, draft, original, points, editOnClick } = g;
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
    if (Math.min(width, height) < Math.ceil(40 * geo(step()).scale)) {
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
  if (recenter && step().edits.ringLocked)
    return message('点击圈已锁定，请保留点击位置，或取消裁剪后解锁点击圈');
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
const pdfObserver = new IntersectionObserver(
  (entries) => {
    for (const { target, isIntersecting } of entries) {
      if (!target.isConnected) continue;
      if (isIntersecting) {
        if (!target.hasAttribute('src')) target.src = target.dataset.page;
      } else if (target.parentElement.parentElement.childElementCount > 12) {
        target.removeAttribute('src');
      }
    }
  },
  { root: $('#paper'), rootMargin: '120px 0px' },
);
function drawPdf(data, followStep) {
  const pages = $('#pdfPages');
  const paper = $('#paper');
  const fragment = document.createDocumentFragment();
  const target = followStep && index() > 0 ? data.starts[index()] : 1;
  const scrollToStep = () => {
    paper.scrollTop = pages.children[target - 1].offsetTop - pages.firstChild.offsetTop;
  };
  if (pages.dataset.proof === data.pdf && pages.firstElementChild) {
    if (followStep) scrollToStep();
    return;
  }
  pdfObserver.disconnect();
  pages.dataset.proof = data.pdf;
  for (let n = 1; n <= data.count; n++) {
    const figure = document.createElement('figure');
    const image = new Image();
    const caption = document.createElement('figcaption');
    image.alt = 'PDF 第 ' + n + ' 页';
    image.decoding = 'async';
    image.onload = () => {
      caption.textContent = n + ' / ' + data.count;
    };
    image.onerror = () => {
      if (image.hasAttribute('src')) caption.textContent = '页面加载失败，请重新打开 PDF 预览';
    };
    image.dataset.page = 'pdf.' + data.pdf + '.' + n;
    if (followStep && n === target) image.src = image.dataset.page;
    pdfObserver.observe(image);
    caption.textContent = n + ' / ' + data.count;
    figure.append(image, caption);
    fragment.append(figure);
  }
  const old = paper.scrollTop;
  pages.replaceChildren(fragment);
  if (followStep) scrollToStep();
  else paper.scrollTop = old;
}
function scheduleDocument(immediate = false, followStep = immediate) {
  const token = ++previewToken;
  clearTimeout(previewTimer);
  proofController?.abort();
  previewTimer = setTimeout(
    async () => {
      if (!preview) return;
      proofController = new AbortController();
      if (format === 'pdf' && !$('#pdfPages figure'))
        $('#pdfPages').textContent = '正在生成 PDF 预览…';
      try {
        const r = await post('document', { ...doc, previewFormat: format }, proofController.signal);
        const data = await r.json();
        if (token !== previewToken || !preview) return;
        if (format === 'pdf') {
          discard(proof);
          proof.replaceChildren();
          drawPdf(data, followStep);
          return;
        }
        const was = $('#paper').scrollTop;
        const style = document.createElement('style');
        style.textContent =
          data.style.replace(':root', ':host').replace(/^body \{/m, '.guide-body {') +
          ' img[data-number]:not([src]){width:100%;height:auto;visibility:hidden}';
        const root = document.createElement('div');
        root.className = format === 'markdown' ? 'readme-body' : 'guide-body';
        root.innerHTML = data.html;
        const old = proof.querySelectorAll('img[data-number]');
        root.querySelectorAll('img[data-number]').forEach((img, i) => {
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
        proof.querySelectorAll('img[data-number]').forEach((img) => {
          const n = Number(img.dataset.number);
          const s = doc.steps[n - 1],
            box = bounds(s),
            scale = geo(s).scale;
          const focus = img.dataset.view === 'focus';
          const width = box[2] - box[0],
            height = box[3] - box[1];
          const originalWidth = focus ? Math.min(width, Math.round(scale * 480)) : width;
          const originalHeight = focus ? Math.min(height, Math.round(scale * 270)) : height;
          // img.width reads the current CSS layout, which can already be scaled
          // down to the column. Derive both hints from the same source pixels.
          const targetWidth = Math.min(imageOptions().width || originalWidth, originalWidth);
          img.width = targetWidth;
          img.height = Math.max(1, Math.round((originalHeight * targetWidth) / originalWidth));
          if (requests.has(img)) paint(img, doc.steps[n - 1], n, img.dataset.view);
          else lazy.observe(img);
        });
        $('#paper').scrollTop = was;
        if (followStep) {
          const section =
            format === 'markdown'
              ? root.querySelector('[data-step="' + (index() + 1) + '"]')
              : root.querySelectorAll('section')[index()];
          if (section && index() > 0)
            $('#paper').scrollTop +=
              section.getBoundingClientRect().top - $('#paper').getBoundingClientRect().top;
          else $('#paper').scrollTop = 0;
        }
        if (format === 'html') connectGuide(root, $('#paper'), proofController.signal);
      } catch (err) {
        if (err.name !== 'AbortError' && token === previewToken) {
          if (format === 'pdf')
            $('#pdfPages').textContent = '无法生成 PDF 预览，请检查步骤和图片。';
          message(err.message, true);
        }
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
    pdfObserver.disconnect();
    $('#pdfPages').replaceChildren();
  }
  refresh();
}
$('#preview').onclick = togglePreview;
$$('[data-format]').forEach(
  (b) =>
    (b.onclick = () => {
      if (format === b.dataset.format && $('#pdfPages figure')) return;
      pdfObserver.disconnect();
      format = b.dataset.format;
      $$('[data-format]').forEach((el) => el.setAttribute('aria-pressed', el === b));
      $('#html').hidden = format === 'pdf';
      $('#pdfPages').hidden = format !== 'pdf';
      $('#pdfPages').replaceChildren();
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
      const offset = Math.round(16 * geo(step()).scale);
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
  if (!doc || busy || e.isComposing || writing || $('dialog[open]')) return;
  if (e.key === 'Escape') {
    if (preview) togglePreview();
    else if (crop || gesture) selectTool('move');
    else if (multi.size) selectMark(null);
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
  if (e.target.matches('input,textarea,select,[contenteditable]') || gesture || crop) return;
  if (!preview && multi.size && !mod && !e.altKey && ['delete', 'backspace'].includes(key)) {
    e.preventDefault();
    removeLayers(new Set(multi));
    return;
  }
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
  if (mod || !step()) return;
  if (
    !isNote(step()) &&
    !preview &&
    !e.altKey &&
    !e.shiftKey &&
    !e.repeat &&
    Object.hasOwn(toolKeys, key)
  ) {
    e.preventDefault();
    selectTool(toolKeys[key]);
    return;
  }
  if (key === 'f' && !isNote(step()) && !preview && !e.altKey && !e.repeat) {
    e.preventDefault();
    $('#expand').click();
    return;
  }
  const delta = { ArrowUp: -1, ArrowLeft: -1, ArrowDown: 1, ArrowRight: 1 }[e.key];
  if (!delta) return;
  e.preventDefault();
  const to = index() + delta;
  if (e.altKey) move(active, to);
  else if ((selected !== null || multi.size) && !preview) {
    const pixels = delta * (e.shiftKey ? 10 : 1);
    const horizontal = e.key === 'ArrowLeft' || e.key === 'ArrowRight';
    if (multi.size) {
      const g = groupDrag();
      moveGroup(g, horizontal ? pixels : 0, horizontal ? 0 : pixels);
      finishGroup(g);
    } else offsetMark(selected, horizontal ? pixels : 0, horizontal ? 0 : pixels);
  } else if (doc.steps[to]) choose(doc.steps[to].id);
});
async function exportTemporary() {
  busy = true;
  historyButtons();
  $('#workspace').inert = true;
  $('header').inert = true;
  $('#save').disabled = true;
  $('#save span').textContent = '正在导出…';
  try {
    const result = await runExport({
      ...doc,
      output: $('#destination').value,
      reveal: $('#autoReveal').checked,
    });
    ++previewToken;
    clearTimeout(previewTimer);
    proofController?.abort();
    pdfObserver.disconnect();
    lazy.disconnect();
    for (const img of requests.keys()) release(img);
    $('main').remove();
    $('header').remove();
    $('#done code').textContent = result.output;
    $('#done p').textContent =
      result.files.map((f) => f.name + ' (' + bytes(f.size) + ')').join(' · ') + ' 已保存至';
    if (result.warning) $('#done p:last-child').textContent = result.warning;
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
}
async function init() {
  const response = await fetch('data');
  if (!response.ok)
    throw Error((await response.json().catch(() => ({}))).error || '无法连接本地服务');
  const data = await response.json();
  // Older local servers used to load this script directly from disk.
  const supported = data.markKinds ?? ['mask', 'rect', 'arrow', 'text'];
  const unavailable = [];
  for (const [kind, name] of Object.entries(labels)) {
    if (kind === 'lens' || supported.includes(kind)) continue;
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
  setupWorkspace();
  geometry = data.geometry;
  Object.assign(defaults, data.drawing);
  initStyles(data);
  doc = {
    title: data.title,
    steps: data.windows.map((window, id) => ({
      id,
      window,
      title: data.suggestions?.[id] || '',
      description: '',
      view: data.view ?? 'full',
      point: geometry[id].point.slice(),
      edits: { crop: null, marks: [], ring: 100 },
    })),
  };
  active = 0;
  if (data.project) {
    setupProject(data);
    $('#startSteps').onclick = () => openInsert(0);
  } else {
    // Temporary sessions have no import tools. Keep a recovery path after a reload.
    const originals = structuredClone(doc.steps);
    $('#startSteps').textContent = '恢复原始录制步骤';
    $('#startSteps').onclick = () =>
      change(() => {
        doc.steps = structuredClone(originals);
        active = doc.steps[0].id;
      }, true);
  }
  initDraft(data);
  setupPublishing(data.output);
  selectTool('move');
  $('#workspace').inert = false;
  refresh();
}
init().catch((err) => message('载入失败：' + err.message, true));

function defaultsForDrawing(values) {
  Object.assign(defaults,{color:values.color,stroke:values.stroke});
  if(doc) syncStyles();
}
