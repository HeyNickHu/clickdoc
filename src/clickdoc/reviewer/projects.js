'use strict';
// Loaded alongside editor.js. Only project mode enables disk-backed actions.
let projectId,
  savedRevision,
  saveQueue = Promise.resolve(),
  nextId = 0;
function saveProject() {
  const revision = draftRevision;
  const payload = JSON.stringify({ revision, active, doc: draftDocument() });
  // Carry the last acknowledged revision into each write, including after retries.
  saveQueue = saveQueue.then(async () => {
    if (revision <= savedRevision) return true;
    try {
      const body = JSON.stringify({ ...JSON.parse(payload), base: savedRevision });
      const response = await fetch('draft', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body,
        keepalive: new Blob([body]).size < 64000,
      });
      if (!response.ok) throw Error((await response.json()).error);
      savedRevision = revision;
      if (revision === draftRevision) draftState('已保存到本地');
      return true;
    } catch (e) {
      draftState('保存失败', e.message);
      if (revision === draftRevision) message(e.message, true);
      return false;
    }
  });
  return saveQueue;
}

async function projectAction(fn) {
  if (busy) return;
  if (crop || gesture) return message('请先完成或取消当前操作');
  if (writing) finishText();
  busy = true;
  $('#workspace').inert = $('header').inert = true;
  try {
    if (await saveDraft()) await fn();
  } catch (e) {
    message(e.message, true);
  } finally {
    busy = false;
    $('#workspace').inert = $('header').inert = false;
    historyButtons();
  }
}

function showNote() {
  const s = step();
  $('#note small').textContent = 'STEP ' + pad(index() + 1);
  $('#note h2').textContent = plainTitle(s, index());
  $('#note p').textContent =
    s.description || '在「步骤详情」中填写标题和说明，或点击此处开始输入。';
  $('#note p').classList.toggle('placeholder', !s.description);
}

function addInsertionButton(row, id) {
  const btn = document.createElement('button');
  btn.className = 'insertHere';
  btn.title = '在此步骤后添加';
  btn.setAttribute('aria-label', btn.title);
  btn.innerHTML = icon('plus');
  btn.onpointerdown = (e) => e.stopPropagation();
  btn.onclick = (e) => {
    e.stopPropagation();
    openInsert(doc.steps.findIndex((s) => s.id === id) + 1);
  };
  row.append(btn);
}

function openInsert(position) {
  if (busy || crop || gesture) return message('请先完成当前操作');
  const select = $('#positionChoice');
  select.replaceChildren(new Option('最前面', 0));
  doc.steps.forEach((s, i) => select.add(new Option('第 ' + (i + 1) + ' 步之后', i + 1)));
  select.value = position;
  $('#clone').hidden = !step();
  $('#insertDialog').showModal();
}

function insertSteps(steps, position, remove = 0) {
  if (preview) togglePreview();
  expandEditor(false);
  for (const s of steps) {
    s.id = nextId++;
    for (const m of s.edits.marks) {
      const key = s.id + '/' + m.kind;
      lastMarkNumber.set(key, Math.max(lastMarkNumber.get(key) || 0, m.listNo));
    }
  }
  change(() => {
    doc.steps.splice(position, remove, ...steps);
    active = steps[0].id;
    expandChapter();
    checked.clear();
    batch = false;
  }, true);
  showSelection();
}

function cloneStep(position) {
  const clone = structuredClone(step());
  delete clone.chapter;
  insertSteps([clone], position);
}

// Half-open boxes (including masks) expand outwards. All other coordinates
// are pixel centers, so they must remain strictly inside the target.
function mapPoints(points, from, to, box = false) {
  return points.map((v, i) => {
    const a = i % 2,
      span = to[a + 2] - to[a];
    const mapped = to[a] + ((v - from[a]) * span) / (from[a + 2] - from[a]);
    if (box && i >= 2) return clamp(Math.ceil(mapped), to[a] + 1, to[a + 2]);
    return clamp(box ? Math.floor(mapped) : Math.round(mapped), to[a], to[a + 2] - 1);
  });
}
function mapMark(mark, from, to) {
  const box = ['mask', 'rect', 'ellipse', 'lens'].includes(mark.kind);
  return {
    ...mark,
    ...(mark.kind === 'lens' ? { source: mapPoints(mark.source, from, to, true) } : {}),
    points: mapPoints(mark.points, from, to, box),
  };
}
function replaceImage(previous, image) {
  image.title = previous.title;
  image.description = previous.description;
  for (const key of ['chapter', 'notice', 'noticeText'])
    if (key in previous) image[key] = previous[key];
  if (isNote(previous)) return;
  const old = geo(previous),
    target = geo(image);
  const from = [0, 0, old.width, old.height],
    to = [0, 0, target.width, target.height];
  const edits = previous.edits;
  image.view = previous.view;
  image.window = previous.window;
  image.edits = {
    ...edits,
    crop: edits.crop && mapPoints(edits.crop, from, to, true),
    marks: edits.marks.map((m) => mapMark(m, from, to)),
  };
  image.point = mapPoints(previous.point, from, to);
  const [l, t, r, b] = bounds(image);
  image.point = [clamp(image.point[0], l, r - 1), clamp(image.point[1], t, b - 1)];
}

async function importImages(files, position, replace = false) {
  if (!files.length) return;
  if (files.some((f) => f.size > 32 * 1024 * 1024)) return message('每张图片不能超过 32 MiB', true);
  await projectAction(async () => {
    const items = [];
    for (const file of files) {
      const response = await fetch('image', {
        method: 'POST',
        headers: { 'Content-Type': 'application/octet-stream' },
        body: file,
      });
      const result = await response.json();
      if (!response.ok) throw Error(result.error);
      geometry[result.step.asset] = result.geometry;
      items.push(result.step);
    }
    if (replace) replaceImage(step(), items[0]);
    insertSteps(items, position, replace ? 1 : 0);
    message(replace ? '已替换，请重新核对标注和打码位置' : '已添加 ' + items.length + ' 张图片');
  });
}

function chooseImages(position, replace = false) {
  const field = $('#images');
  field.value = '';
  field.multiple = !replace;
  field.onchange = () => importImages(Array.from(field.files), position, replace);
  field.click();
}

function setupProject(data) {
  projectId = data.project;
  savedRevision = data.draft.revision;
  nextId = Math.max(0, ...data.draft.doc.steps.map((s) => s.id + 1));
  $('#home').hidden = $('.stepActions').hidden = false;
  $('#home').onclick = $('#toLibrary').onclick = () =>
    projectAction(() => (location.href = '../../'));
  function editNote(field) {
    if (designing) showDesign(false);
    if ($('#workspace').classList.contains('propertiesClosed')) $('.fold.right').click();
    field.focus();
  }
  $('#note h2').onclick = () => editNote(fields.title);
  $('#note p').onclick = () => editNote(fields.description);
  $('#duplicate').onclick = () => cloneStep(index() + 1);
  $('#insert').onclick = () => openInsert(index() + 1);
  $('#replace').onclick = () => chooseImages(index(), true);
  $$('[data-close]').forEach((b) => (b.onclick = () => b.closest('dialog').close()));
  const at = () => {
    $('#insertDialog').close();
    return Number($('#positionChoice').value);
  };
  $('#import').onclick = () => chooseImages(at());
  $('#clone').onclick = () => cloneStep(at());
  $('#textStep').onclick = () => {
    insertSteps(
      [{ kind: 'text', title: '', description: '', edits: { crop: null, marks: [], ring: 0 } }],
      at(),
    );
    editNote(fields.title);
  };
  $('#pasteImage').onclick = async () => {
    const position = at();
    try {
      for (const entry of await navigator.clipboard.read()) {
        const type = entry.types.find((t) => t.startsWith('image/'));
        if (type) return await importImages([await entry.getType(type)], position);
      }
      message('剪贴板中没有图片', true);
    } catch {
      message('无法读取剪贴板，请用 ⌘V 或 Ctrl+V 粘贴图片', true);
    }
  };
  $('#recordMore').onclick = () => recordAfter(index() + 1);
  $('#additional').onclick = () => recordAfter(at());
  function recordAfter(position) {
    projectAction(async () => {
      const id = await recordWindow({ position, revision: savedRevision });
      if (!id) return;
      if (id !== projectId) {
        location.href = '../' + id + '/';
        return;
      }
      const response = await fetch('data');
      if (!response.ok) throw Error('补录已保存，请重新打开项目');
      const updated = await response.json();
      past.push(snapshot());
      future.length = 0;
      group = null;
      Object.assign(geometry, updated.geometry);
      initDraft(updated);
      savedRevision = draftRevision;
      nextId = Math.max(nextId, ...doc.steps.map((s) => s.id + 1));
      zoom = null;
      refresh();
      message('补录已插入，可撤销');
    });
  }
  window.addEventListener('beforeunload', (e) => {
    if (savedRevision !== draftRevision) {
      e.preventDefault();
      e.returnValue = '';
    }
  });
  document.addEventListener('dragover', (e) => {
    if (!e.dataTransfer.types.includes('Files')) return;
    e.preventDefault();
    $('#workspace').classList.add('drop');
  });
  document.addEventListener('dragleave', (e) => {
    if (!e.relatedTarget) $('#workspace').classList.remove('drop');
  });
  document.addEventListener('drop', (e) => {
    $('#workspace').classList.remove('drop');
    if (!e.dataTransfer.files.length) return;
    e.preventDefault();
    if (!$('dialog[open]')) importImages(Array.from(e.dataTransfer.files), index() + 1);
  });
}

let copiedMark;
function clipboardReady(e) {
  return (
    doc &&
    !busy &&
    !writing &&
    !gesture &&
    !crop &&
    !$('dialog[open]') &&
    !e.target.closest('input,textarea,[contenteditable]')
  );
}
function copyAnnotation(token) {
  if (selected === null || writing || preview) return;
  const s = step();
  const mark =
    selected === RING
      ? {
          kind: 'ring',
          points: s.point.slice(),
          ring: s.edits.ring,
          color: s.edits.ringColor || red,
        }
      : structuredClone(s.edits.marks[selected]);
  copiedMark = { mark, from: bounds(s), token };
  message('标注已复制，切换步骤后按 ⌘V 或 Ctrl+V 粘贴');
}
function pasteAnnotation() {
  if (!copiedMark || busy || writing || gesture || crop) return;
  if (!step() || isNote(step()) || preview) return message('请选择要粘贴的截图');
  const mark = mapMark(copiedMark.mark, copiedMark.from, bounds(step()));
  if (mark.kind === 'ring') {
    if (step().edits.ringLocked) return message('请先解锁点击圈');
    change(() => {
      step().point = mark.points;
      step().edits.ringHidden = false;
      step().edits.ring = mark.ring;
      step().edits.ringColor = mark.color;
    });
    selectMark(RING);
    return;
  }
  addMark(mark);
  if (mark.kind === 'mask') message('请核对打码位置');
}
document.addEventListener('copy', (e) => {
  if (!clipboardReady(e) || preview || selected === null) return;
  e.preventDefault();
  const token = crypto.randomUUID();
  copyAnnotation(token);
  e.clipboardData.setData('application/x-clickdoc-mark', token);
});
document.addEventListener('paste', (e) => {
  if (!clipboardReady(e)) return;
  const files = Array.from(e.clipboardData.files).filter((f) => f.type.startsWith('image/'));
  if (projectId && files.length) {
    e.preventDefault();
    return importImages(files, index() + 1);
  }
  if (
    !copiedMark?.token ||
    e.clipboardData.getData('application/x-clickdoc-mark') !== copiedMark.token
  )
    return;
  e.preventDefault();
  pasteAnnotation();
});
