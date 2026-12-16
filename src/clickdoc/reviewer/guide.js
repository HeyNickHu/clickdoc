'use strict';
// Shared verbatim between the shadow-root preview and the offline guide.
function connectGuide(root, scroller, signal) {
  root.querySelector('.manual').addEventListener(
    'click',
    (event) => {
      const shot = event.target.closest('.shot');
      if (!shot) return;
      const image = shot.querySelector('img');
      if (image.naturalWidth) openScreenshot(image, root, signal);
    },
    { signal },
  );
  const nav = root.querySelector('.toc');
  const links = Array.from(nav.querySelectorAll('a'));
  const steps = Array.from(root.querySelectorAll('section'));
  const viewport = scroller === window;
  const top = () => (viewport ? 0 : scroller.getBoundingClientRect().top);
  let current = -1;
  const host = viewport ? document.documentElement : scroller;
  let clickedAt;
  function highlight(index) {
    if (index === current) return;
    links[current]?.removeAttribute('aria-current');
    current = index;
    const link = links[index];
    link.setAttribute('aria-current', 'step');
    const group = link.closest('details');
    if (group) group.open = true;
    const box = link.getBoundingClientRect(),
      parent = nav.getBoundingClientRect();
    if (box.top < parent.top || box.bottom > parent.bottom)
      nav.scrollTop += box.top - parent.top - parent.height / 2;
  }
  function update() {
    // Short guides may fit within the viewport. Keep an explicit selection
    // until the reader actually scrolls, even at the bottom of the page.
    if (host.scrollTop === clickedAt) return;
    clickedAt = undefined;
    const edge = top() + 54;
    let lo = 0,
      hi = steps.length;
    while (lo + 1 < hi) {
      const mid = (lo + hi) >> 1;
      if (steps[mid].getBoundingClientRect().top <= edge) lo = mid;
      else hi = mid;
    }
    if (host.scrollTop > 0 && host.scrollTop + host.clientHeight >= host.scrollHeight - 2)
      lo = steps.length - 1;
    highlight(lo);
  }
  nav.addEventListener(
    'click',
    (e) => {
      const link = e.target.closest('a');
      if (!link) return;
      e.preventDefault();
      const index = links.indexOf(link);
      const step = steps[index];
      highlight(index);
      scroller.scrollBy({ top: step.getBoundingClientRect().top - top() - 16 });
      step.focus({ preventScroll: true });
      clickedAt = host.scrollTop;
    },
    { signal },
  );
  scroller.addEventListener('scroll', update, { passive: true, signal });
  const size = new ResizeObserver(update);
  size.observe(root.querySelector('main'));
  signal?.addEventListener('abort', () => size.disconnect(), { once: true });
  update();
}

// Only reuse the rendered, potentially redacted image. No original file is requested.
function openScreenshot(source, root, signal) {
  const viewer = document.createElement('dialog');
  viewer.className = 'viewer';
  viewer.setAttribute('aria-label', '查看截图');
  const button = (name, label, path) =>
    `<button class="${name}" type="button" title="${label}" aria-label="${label}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg></button>`;
  viewer.innerHTML = `
    <div class="caption"><span></span>${button('dismiss', '关闭', 'M6 6l12 12M6 18L18 6')}</div>
    <div class="viewport"></div>
    <div class="controls" role="group" aria-label="图片缩放">
      ${button('minus', '缩小', 'M5 12h14')}
      <button type="button" class="percent" title="还原至 100%" aria-label="还原至 100%"></button>
      ${button('plus', '放大', 'M5 12h14M12 5v14')}
      ${button('fit', '适应窗口', 'M9 4H4v5m11-5h5v5M4 15v5h5m6 0h5v-5')}
    </div>`;
  const get = (selector) => viewer.querySelector(selector);
  const pane = get('.viewport'),
    image = new Image();
  image.draggable = false;
  pane.append(image);
  get('.caption span').textContent = image.alt = source.alt;
  image.src = source.currentSrc || source.src;
  const width = source.naturalWidth,
    height = source.naturalHeight;
  let scale = 1;
  const fit = () => Math.min(1, pane.clientWidth / width, pane.clientHeight / height);
  // Keep the same point of the screenshot under the cursor as its size changes.
  function zoom(next, pointer) {
    const box = pane.getBoundingClientRect();
    const x = pointer?.clientX ?? box.left + box.width / 2;
    const y = pointer?.clientY ?? box.top + box.height / 2;
    const before = image.getBoundingClientRect();
    const ratioX = before.width ? (x - before.left) / before.width : 0.5;
    const ratioY = before.height ? (y - before.top) / before.height : 0.5;
    const min = fit();
    scale = Math.min(4, Math.max(min, next));
    image.style.width = width * scale + 'px';
    image.style.height = height * scale + 'px';
    pane.scrollLeft = ratioX * width * scale - (x - box.left);
    pane.scrollTop = ratioY * height * scale - (y - box.top);
    pane.classList.toggle('pannable', scale > min);
    get('.percent').textContent = Math.round(scale * 100) + '%';
    get('.minus').disabled = scale <= min;
    get('.plus').disabled = scale >= 4;
  }
  get('.plus').onclick = () => zoom(scale * 1.25);
  get('.minus').onclick = () => zoom(scale / 1.25);
  get('.fit').onclick = () => zoom(fit());
  get('.percent').onclick = () => zoom(1);
  get('.dismiss').onclick = () => viewer.close();
  viewer.onclick = (e) => {
    if (e.target === viewer || e.target === pane) viewer.close();
  };
  viewer.onkeydown = (e) => {
    // Escape must not also dismiss the editor's document preview.
    e.stopPropagation();
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.key === 'Escape') viewer.close();
    else if (e.key === '+' || e.key === '=') get('.plus').click();
    else if (e.key === '-') get('.minus').click();
    else if (e.key === '0') get('.fit').click();
    else return;
    e.preventDefault();
  };
  pane.addEventListener(
    'wheel',
    (e) => {
      e.preventDefault();
      const delta = Math.max(-1, Math.min(1, e.deltaY / (e.deltaMode ? 3 : 100)));
      zoom(scale * Math.pow(1.25, -delta), e);
    },
    { passive: false },
  );

  let drag;
  image.onpointerdown = (e) => {
    if (!e.isPrimary || e.button !== 0) return;
    image.setPointerCapture(e.pointerId);
    drag = {
      id: e.pointerId,
      x: e.clientX,
      y: e.clientY,
      left: pane.scrollLeft,
      top: pane.scrollTop,
    };
  };
  image.onpointermove = (e) => {
    if (drag?.id !== e.pointerId) return;
    const dx = e.clientX - drag.x,
      dy = e.clientY - drag.y;
    if (!drag.moved && Math.hypot(dx, dy) < 4) return;
    drag.moved = true;
    pane.classList.add('dragging');
    pane.scrollLeft = drag.left - dx;
    pane.scrollTop = drag.top - dy;
  };
  image.onpointerup = (e) => {
    if (drag?.id !== e.pointerId || drag.moved) return;
    const min = fit();
    zoom(scale > min ? min : min < 1 ? 1 : 2, e);
  };
  image.onlostpointercapture = (e) => {
    if (drag?.id !== e.pointerId) return;
    drag = null;
    pane.classList.remove('dragging');
  };

  const resize = () => zoom(fit());
  const close = () => viewer.close();
  viewer.onclose = () => {
    window.removeEventListener('resize', resize);
    signal?.removeEventListener('abort', close);
    viewer.remove();
  };
  (root === document ? document.body : root).append(viewer);
  viewer.showModal();
  resize();
  window.addEventListener('resize', resize);
  signal?.addEventListener('abort', close, { once: true });
}
