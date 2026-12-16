'use strict';

// One contextual menu for both steps and layers. Use real buttons so the
// same commands work from the keyboard, including Shift+F10 on a step.
function closeContext() {
  $('#contextMenu').hidden = true;
}
function showContext(event, anchor, actions) {
  event.preventDefault();
  const menu = $('#contextMenu');
  menu.replaceChildren();
  for (const [name, glyph, invoke, disabled] of actions) {
    const b = document.createElement('button');
    b.setAttribute('role', 'menuitem');
    b.innerHTML = icon(glyph);
    b.append(name);
    b.disabled = !!disabled;
    if (glyph === 'trash') b.className = 'danger';
    b.onclick = () => {
      closeContext();
      anchor.focus({ preventScroll: true });
      invoke();
    };
    menu.append(b);
  }
  menu.hidden = false;
  const rect = anchor.getBoundingClientRect();
  const pointer = event.type === 'contextmenu' && (event.clientX || event.clientY);
  const x = pointer
    ? event.clientX
    : anchor.classList.contains('layerMenu')
      ? rect.right - menu.offsetWidth
      : rect.left;
  const y = pointer
    ? event.clientY
    : rect.bottom + 4 + menu.offsetHeight <= innerHeight - 6
      ? rect.bottom + 4
      : rect.top - menu.offsetHeight - 4;
  menu.style.left = clamp(x, 6, innerWidth - menu.offsetWidth - 6) + 'px';
  menu.style.top = clamp(y, 6, innerHeight - menu.offsetHeight - 6) + 'px';
  const enabled = Array.from(menu.querySelectorAll(':enabled'));
  enabled[0].focus({ preventScroll: true });
  menu.onkeydown = (e) => {
    e.stopPropagation();
    if (e.key === 'Escape' || e.key === 'Tab') {
      closeContext();
      anchor.focus({ preventScroll: true });
    } else if (['ArrowDown', 'ArrowUp'].includes(e.key)) {
      e.preventDefault();
      const next = enabled.indexOf(e.target) + (e.key === 'ArrowDown' ? 1 : -1);
      enabled[(next + enabled.length) % enabled.length].focus();
    }
  };
}
function stepMenu(e, row, id) {
  e.preventDefault();
  if (busy || gesture || crop) return message('请先完成当前操作');
  if (id !== active) choose(id);
  const pos = index();
  const last = doc.steps.length - 1;
  showContext(e, row, [
    ...(projectId
      ? [
          ['复制步骤', 'copy', () => cloneStep(pos + 1)],
          [isNote(step()) ? '添加截图' : '替换截图', 'replace', () => chooseImages(pos, true)],
          ['在上方插入', 'plus', () => openInsert(pos)],
          ['在下方插入', 'plus', () => openInsert(pos + 1)],
        ]
      : []),
    [
      step().chapter ? '编辑章节标题' : '插入章节标题',
      'plus',
      () => {
        if (designing) showDesign(false);
        if ($('#workspace').classList.contains('propertiesClosed')) $('.fold.right').click();
        chapterInput();
      },
    ],
    ['上移一步', 'up', () => move(id, pos - 1), pos === 0],
    ['下移一步', 'down', () => move(id, pos + 1), pos === last],
    ['移到开头', 'front', () => move(id, 0), pos === 0],
    ['移到末尾', 'back', () => move(id, last), pos === last],
    ['删除步骤', 'trash', () => remove(new Set([id]))],
  ]);
}

// Array indices identify marks within a single edit. The ring has its
// own settings and participates in the same bottom-to-top order.
function layerOrder(edits = step().edits) {
  const ids = edits.marks.map((_, i) => i);
  if (edits.ringIndex == null) {
    ids.sort(
      (a, b) => Number(edits.marks[a].kind === 'mask') - Number(edits.marks[b].kind === 'mask'),
    );
  }
  ids.splice(edits.ringIndex ?? ids.length, 0, RING);
  return ids;
}
function layerState(id) {
  const e = step().edits;
  return id === RING ? { hidden: e.ringHidden, locked: e.ringLocked, kind: 'ring' } : e.marks[id];
}
function editable(id) {
  const m = layerState(id);
  return m && !m.hidden && !m.locked && (id !== RING || !!step().edits.ring);
}
function raiseLayer(id, front) {
  const e = step().edits;
  const order = layerOrder().filter((i) => i !== id);
  if (front) order.push(id);
  else order.unshift(id);
  change(() => {
    e.ringIndex = order.indexOf(RING);
    e.marks = order.filter((i) => i !== RING).map((i) => e.marks[i]);
  });
  if (!preview) selectMark(id === RING ? RING : front ? e.marks.length - 1 : 0);
}
function toggleLayer(id, prop) {
  if (busy || gesture || crop) return message('请先完成当前操作');
  const old = layerState(id);
  const value = !old[prop];
  change(() => {
    if (id === RING) step().edits[prop === 'hidden' ? 'ringHidden' : 'ringLocked'] = value;
    else old[prop] = value;
  });
  if (old.kind === 'mask' && prop === 'hidden' && value)
    message('仅在画布隐藏，预览和导出仍会打码');
}
function setupLayer(row, id, rank) {
  const m = layerState(id);
  const removed = id === RING && !step().edits.ring;
  row.style.order = -rank * 2;
  row.classList.toggle('mutedLayer', !!m.hidden);
  const name = id === RING ? '点击圈' : markName(m);
  // Preserve button nodes across refreshes, including when a click commits inline text.
  function control(cls, glyph, title) {
    let button = row.querySelector('.' + cls);
    if (!button) {
      button = document.createElement('button');
      button.className = cls;
      row.lastElementChild.before(button);
    }
    button.hidden = removed;
    button.innerHTML = icon(glyph);
    button.title = title;
    button.setAttribute('aria-label', title + ' · ' + name);
    return button;
  }
  const hide = m.kind === 'mask' ? '仅在画布隐藏' : '隐藏图层';
  const eye = control('layerEye', m.hidden ? 'invisible' : 'eye', m.hidden ? '显示图层' : hide);
  const lock = control(
    'layerLock',
    m.locked ? 'lock' : 'unlock',
    m.locked ? '解锁图层' : '锁定图层',
  );
  const menu = control('layerMenu', 'more', '图层顺序');
  menu.setAttribute('aria-haspopup', 'menu');
  eye.onclick = () => toggleLayer(id, 'hidden');
  lock.onclick = () => toggleLayer(id, 'locked');
  lock.classList.toggle('locked', !!m.locked);
  for (const b of row.querySelectorAll('button:not(.layerEye,.layerLock)'))
    b.disabled = !editable(id);
  if (!step().edits.marks.length) menu.disabled = true;
  if (removed) $('#toggleRing').disabled = false;
  if (id === RING) {
    $('#ringControl').style.order = -rank * 2 + 1;
    slider.disabled = !editable(id);
  }
  menu.onclick = row.oncontextmenu = (event) => {
    event.preventDefault();
    if (menu.disabled || busy || gesture || crop) return;
    showContext(event, menu, [
      ['置顶', 'front', () => raiseLayer(id, true), rank === step().edits.marks.length],
      ['置底', 'back', () => raiseLayer(id, false), rank === 0],
    ]);
  };
}
function removeLayers(ids) {
  const e = step().edits;
  change(() => {
    if (ids.has(RING)) e.ring = 0;
    if (e.ringIndex != null)
      e.ringIndex -= Array.from(ids).filter((i) => i >= 0 && i < e.ringIndex).length;
    e.marks = e.marks.filter((_, i) => !ids.has(i));
  });
}

const multi = new Set();
function resetGroup() {
  if (multi.size) overlay.querySelectorAll('.groupBox').forEach((box) => box.remove());
  for (const i of multi) markRow(i)?.classList.remove('multi');
  multi.clear();
  $('#multiDelete').hidden = true;
}
function selectLayers(ids) {
  const list = Array.from(ids).filter(editable);
  selectMark(list.length === 1 ? list[0] : null);
  if (list.length > 1) {
    for (const i of list) {
      multi.add(i);
      markRow(i).classList.add('multi');
    }
    $('#tip').textContent = '已选 ' + list.length + ' 个 · 拖动或方向键移动 · Delete 删除';
    $('#multiDelete').hidden = false;
    $('#multiDelete').textContent = '删除所选 (' + list.length + ')';
    syncStyles();
  }
  draw();
}
function currentSelection() {
  return new Set(selected === null ? multi : [selected]);
}
function toggleSelection(id) {
  const ids = currentSelection();
  if (!ids.delete(id)) ids.add(id);
  selectLayers(ids);
}
function outline(box, marquee = false) {
  const [x, y, r, b] = box;
  shape('rect', {
    class: marquee ? 'marquee' : 'groupBox',
    x,
    y,
    width: r - x,
    height: b - y,
    rx: 2,
    'vector-effect': 'non-scaling-stroke',
    stroke: '#007aff',
    'stroke-width': 1.5,
    fill: marquee ? '#007aff22' : 'none',
    'stroke-dasharray': marquee ? '5 3' : 'none',
  });
}
function finishMarquee(g) {
  const [x, y, r, b] = boxOf(g.start, g.end);
  if (Math.max(r - x, b - y) > 3) {
    for (const i of layerOrder()) {
      if (!editable(i)) continue;
      const box = markBox(i);
      if (box && box[0] < r && box[2] > x && box[1] < b && box[3] > y) g.ids.add(i);
    }
  }
  selectLayers(g.ids);
}
function groupDrag() {
  const members = Array.from(multi, (id) => ({
    id,
    kind: 'move',
    original: layerState(id),
    startBox: markBox(id),
  }));
  return { kind: 'group', members };
}
function moveGroup(g, dx, dy) {
  // Constrain the shared translation once, so edge hits never squash the group.
  const [l, t, r, b] = bounds(step());
  for (const { id, startBox } of g.members) {
    const [x, y, u, v] =
      id === RING ? [...step().point, step().point[0] + 1, step().point[1] + 1] : startBox;
    dx = clamp(dx, Math.min(0, Math.ceil(l - x)), Math.max(0, Math.floor(r - u)));
    dy = clamp(dy, Math.min(0, Math.ceil(t - y)), Math.max(0, Math.floor(b - v)));
  }
  g.moved = !!(dx || dy);
  for (const m of g.members) {
    if (m.id === RING) g.point = [step().point[0] + dx, step().point[1] + dy];
    else transformMark(m, dx, dy);
  }
}
function finishGroup(g) {
  const ids = new Set(multi);
  if (g.moved) {
    change(() => {
      if (g.point) step().point = g.point;
      for (const m of g.members) if (m.draft) step().edits.marks[m.id] = m.draft;
    });
  } else if (g.members.some((m) => m.draft) || g.point) refresh();
  selectLayers(ids);
}

function openMaskDialog() {
  if (gesture || crop || busy) return message('请先完成当前操作');
  const dialog = $('#maskDialog');
  const all = $('#allTargets');
  const submit = dialog.querySelector('[type=submit]');
  const error = dialog.querySelector('[role=alert]');
  const masks = step().edits.marks.filter((m) => m.kind === 'mask');
  const targets = $('#maskTargets');
  const choices = [];
  targets.replaceChildren();
  error.textContent = '';
  $('#maskInfo').textContent =
    '将当前步骤的 ' +
    masks.length +
    ' 处打码（含隐藏的打码）按原图比例添加到所选截图。保留已有标注，请在导出前核对位置。';
  doc.steps.forEach((s, i) => {
    if (s === step() || isNote(s)) return;
    const label = document.createElement('label');
    const box = document.createElement('input');
    box.type = 'checkbox';
    const name = document.createElement('span');
    name.textContent = pad(i + 1) + '  ' + plainTitle(s, i);
    const size = document.createElement('small');
    size.textContent = geo(s).width + ' × ' + geo(s).height;
    label.append(box, name, size);
    targets.append(label);
    choices.push({ box, s });
  });
  function update() {
    const n = choices.filter(({ box }) => box.checked).length;
    all.checked = n === choices.length;
    all.indeterminate = n > 0 && !all.checked;
    submit.disabled = !n;
    submit.textContent = n ? '应用到 ' + n + ' 步' : '应用打码';
    error.textContent = '';
  }
  targets.onchange = update;
  all.onchange = () => {
    for (const { box } of choices) box.checked = all.checked;
    update();
  };
  update();
  dialog.querySelector('[type=button]').onclick = () => dialog.close();
  dialog.querySelector('form').onsubmit = (e) => {
    e.preventDefault();
    const full = (s) => [0, 0, geo(s).width, geo(s).height];
    const plans = [];
    for (const { box, s } of choices) {
      if (!box.checked) continue;
      const known = new Set(
        s.edits.marks.filter((m) => m.kind === 'mask').map((m) => m.points.join()),
      );
      const added = [];
      for (const m of masks) {
        const points = mapPoints(m.points, full(step()), full(s), true);
        if (known.has(points.join())) continue;
        known.add(points.join());
        added.push({ kind: 'mask', points });
      }
      if (s.edits.marks.length + added.length > 100) {
        error.textContent =
          '第 ' + (doc.steps.indexOf(s) + 1) + ' 步会超过 100 个标注。请调整选择，本次尚未应用。';
        return;
      }
      if (added.length) plans.push({ s, added });
    }
    dialog.close();
    if (!plans.length) return message('所选步骤已经有相同的打码');
    change(() => {
      for (const { s, added } of plans) {
        const key = s.id + '/mask';
        let n = lastMarkNumber.get(key) || 0;
        for (const m of added) s.edits.marks.push({ ...m, listNo: ++n });
        lastMarkNumber.set(key, n);
      }
    });
    message('已为 ' + plans.length + ' 步添加打码，请核对位置 · 可撤销');
  };
  dialog.showModal();
}

function setupPanels() {
  const workspace = $('#workspace');
  const panels = [
    { id: 'rail', name: '步骤栏', min: 185, base: '--rail', sign: 1 },
    { id: 'properties', name: '详情栏', min: 248, base: '--side', sign: -1 },
  ];
  function resize(priority) {
    if (innerWidth <= 800) return;
    // Measure CSS defaults without overriding the header's shared --rail.
    let room = workspace.clientWidth - 360;
    for (const panel of [priority, ...panels.filter((p) => p !== priority)].filter(Boolean)) {
      const other = panels.find((p) => p !== panel);
      const reserve = other.width == null && !other.closed ? other.min : 0;
      const max = Math.min(540, room - reserve);
      const width = panel.closed
        ? 0
        : clamp(panel.preferred ?? panel.measure.offsetWidth, panel.min, max);
      panel.width = width;
      workspace.style.setProperty('--' + panel.id + 'Width', width + 'px');
      panel.handle.setAttribute('aria-valuenow', width);
      panel.handle.setAttribute('aria-valuemax', Math.max(width, max));
      room -= width;
    }
    panels.forEach((p) => (p.width = null));
  }
  for (const p of panels) {
    const side = p.sign === 1 ? 'left' : 'right';
    const handle = (p.handle = document.createElement('div'));
    handle.className = 'divider ' + side;
    handle.tabIndex = 0;
    handle.setAttribute('role', 'separator');
    handle.setAttribute('aria-orientation', 'vertical');
    handle.setAttribute('aria-valuemin', p.min);
    handle.setAttribute('aria-label', '调整' + p.name + '宽度');
    handle.setAttribute('aria-controls', p.id);
    handle.title = '拖动调整宽度 · 双击恢复';
    const toggle = document.createElement('button');
    toggle.className = 'fold ' + side;
    toggle.setAttribute('aria-controls', p.id);
    const measure = (p.measure = document.createElement('div'));
    measure.style.cssText =
      'position:absolute;visibility:hidden;width:var(' + p.base + ');height:0;overflow:hidden';
    workspace.append(measure, handle, toggle);
    function update() {
      workspace.classList.toggle(p.id + 'Closed', !!p.closed);
      toggle.title = (p.closed ? '展开' : '收起') + p.name;
      toggle.setAttribute('aria-label', toggle.title);
      toggle.setAttribute('aria-expanded', String(!p.closed));
      toggle.innerHTML = icon('up');
      toggle.style.transform = 'rotate(' + p.sign * (p.closed ? 90 : -90) + 'deg)';
      handle.hidden = !!p.closed;
    }
    update();
    toggle.onclick = () => {
      p.closed = !p.closed;
      update();
      resize(p);
    };
    function adjust(px) {
      const other = panels.find((q) => q !== p);
      p.preferred = clamp(
        px,
        p.min,
        Math.min(
          540,
          workspace.clientWidth - 360 - (other.closed ? 0 : $('#' + other.id).offsetWidth),
        ),
      );
      resize(p);
    }
    handle.ondblclick = () => {
      p.preferred = null;
      resize(p);
    };
    handle.onkeydown = (e) => {
      if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
        e.preventDefault();
        e.stopPropagation();
        adjust($('#' + p.id).offsetWidth + (e.key === 'ArrowRight' ? 10 : -10) * p.sign);
      }
    };
    handle.onpointerdown = (e) => {
      if (e.button !== 0) return;
      e.preventDefault();
      handle.setPointerCapture(e.pointerId);
      const start = e.clientX,
        width = $('#' + p.id).offsetWidth;
      handle.onpointermove = (event) => {
        if (handle.hasPointerCapture(event.pointerId))
          adjust(width + p.sign * (event.clientX - start));
      };
    };
  }
  resize();
  window.addEventListener('resize', () => resize());
}
function setupWorkspace() {
  setupPanels();
  $('#batchMask').onclick = openMaskDialog;
  $('#multiDelete').onclick = () => removeLayers(new Set(multi));
  document.addEventListener(
    'pointerdown',
    (e) => {
      if (!e.target.closest('#contextMenu')) closeContext();
    },
    true,
  );
  document.addEventListener(
    'scroll',
    (e) => {
      if (e.target !== $('#contextMenu')) closeContext();
    },
    true,
  );
  window.addEventListener('resize', closeContext);
  window.addEventListener('blur', closeContext);
}
