'use strict';
const $ = (s) => document.querySelector(s);
const dialog = $('#projectDialog');
const nameField = dialog.querySelector('input');
let items = [],
  deleted = false,
  loadId = 0;
function fail(error) {
  $('#problem').textContent = error.message;
}
function closeMenus() {
  for (const menu of document.querySelectorAll('.popup')) {
    menu.hidden = true;
    menu.previousElementSibling.setAttribute('aria-expanded', 'false');
  }
}
document.addEventListener('click', closeMenus);
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') {
    const open = $('.more[aria-expanded=true]');
    closeMenus();
    open?.focus();
  }
});
function openDialog(action, item) {
  const backing = action === 'backup';
  const deleting = action === 'delete' || action === 'purge';

  const labels = {
    backup: '备份项目',
    duplicate: '复制项目',
    rename: '重命名',
    create: '新建空白项目',
    delete: '移入回收站',
    purge: '永久删除项目',
    rollback: '恢复上一版草稿',
  };
  dialog.querySelector('h2').textContent = labels[action];
  const confirm = dialog.querySelector('[type=submit]');
  confirm.textContent = backing
    ? '下载项目包'
    : action === 'purge'
      ? '永久删除'
      : deleting
        ? '移入回收站'
        : '确定';
  confirm.className = deleting ? 'destructive' : 'primary';
  dialog.querySelector('p').textContent = backing
    ? '项目包包含可编辑的草稿和未打码原图，仅用于备份或迁移。向他人分享指南请导出文档。'
    : action === 'rollback'
      ? '将恢复「' + item.title + '」上一次保存的内容。当前草稿会成为新的上一版。'
      : action === 'delete'
        ? '「' + item.title + '」的原图和草稿会保留在本机，可以从回收站恢复。'
        : deleting
          ? '将永久删除「' + item.title + '」的本地原图和编辑记录，已导出的文档会保留。'
          : action === 'duplicate'
            ? '副本会独立保存当前步骤、标注和未打码原图，使用新的导出目录。'
            : action === 'rename'
              ? '项目名称也会用作指南标题。'
              : '可在编辑器中修改名称。项目会在本机保留未打码的原图。';
  nameField.hidden = deleting || backing || action === 'rollback';
  nameField.value = action === 'duplicate' ? item.title + ' 副本' : item?.title || '';
  dialog.querySelector('form').onsubmit = async (e) => {
    e.preventDefault();
    dialog.close();
    $('#problem').textContent = '';
    try {
      const title = nameField.value.trim();
      if (backing) {
        if (document.body.hasAttribute('data-desktop')) {
          await projectRequest('p/' + item.id + '/savebackup', { revision: item.revision });
          return;
        }
        const response = await fetch('p/' + item.id + '/backup', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ revision: item.revision }),
        });
        if (!response.ok) throw Error((await response.json()).error);
        const a = document.createElement('a');
        a.href = URL.createObjectURL(await response.blob());
        a.download = 'clickdoc-' + item.id + '.clickdoc';
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 60000);
        return;
      }

      const result = await projectRequest(item ? 'p/' + item.id + '/' + action : action, {
        title,
        revision: item?.revision,
      });
      if (result.id) location.href = 'p/' + result.id + '/';
      else await load();
    } catch (err) {
      fail(err);
    }
  };
  dialog.showModal();
  if (!nameField.hidden) nameField.select();
}
dialog.querySelector('[type=button]').onclick = () => dialog.close();
$('#record').onclick = $('#first').onclick = async () => {
  $('#problem').textContent = '';
  try {
    const id = await recordWindow({});
    if (id) location.href = 'p/' + id + '/';
  } catch (err) {
    fail(err);
    await load().catch(fail);
  }
};
$('#new').onclick = () => openDialog('create');
const groups = {
  allProjects: '我的项目',
  draftProjects: '草稿',
  publishedProjects: '已导出',
  trash: '回收站',
};
let group = 'allProjects';
for (const id of Object.keys(groups)) {
  $('#' + id).onclick = () => {
    group = id;
    deleted = id === 'trash';
    $('#problem').textContent = $('#search').value = '';
    load().catch(fail);
  };
}
function layout(value) {
  $('#cards').dataset.layout = value;
  for (const b of document.querySelectorAll('button[data-layout]'))
    b.setAttribute('aria-pressed', b.dataset.layout === value);
}
for (const b of document.querySelectorAll('button[data-layout]')) {
  b.onclick = () => {
    layout(b.dataset.layout);
    saveView('library-layout', b.dataset.layout);
  };
}
function saveView(key, value) {
  try {
    sessionStorage.setItem(key, value);
  } catch {
    // Private browser sessions may disable storage.
  }
}
try {
  layout(sessionStorage.getItem('library-layout') === 'list' ? 'list' : 'grid');
  const order = sessionStorage.getItem('library-sort');
  if (['newest', 'oldest', 'asc', 'desc'].includes(order)) $('#sort').value = order;
} catch {
  layout('grid');
}
window.addEventListener('keydown', (e) => {
  if (document.querySelector('dialog[open]') || e.isComposing) return;
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'f') {
    e.preventDefault();
    $('#search').focus();
    $('#search').select();
  }
});
const byName = new Intl.Collator('zh-CN', { numeric: true, sensitivity: 'base' });
$('#sort').onchange = () => {
  saveView('library-sort', $('#sort').value);
  render();
};
function render() {
  const term = $('#search').value.trim().toLowerCase();
  const visible = items.filter((p) =>
    group === 'draftProjects' ? !p.exported : group === 'publishedProjects' ? p.exported : true,
  );
  const shown = visible.filter((p) => p.title.toLowerCase().includes(term) || p.id.includes(term));
  const sort = $('#sort').value;
  shown.sort((a, b) => {
    if (sort === 'asc' || sort === 'desc')
      return byName.compare(a.title, b.title) * (sort === 'asc' ? 1 : -1);
    return (b.updated - a.updated) * (sort === 'newest' ? 1 : -1);
  });
  $('#count').textContent = shown.length;
  $('#cards').replaceChildren();
  $('#empty').hidden = !!items.length || group !== 'allProjects';
  $('#noResults').textContent = term
    ? '没有找到匹配的项目'
    : deleted
      ? '回收站为空'
      : group === 'draftProjects'
        ? '暂无草稿'
        : '暂无已导出的项目';
  $('#noResults').hidden = !$('#empty').hidden || !!shown.length;
  for (const p of shown) {
    const el = $('#card').content.firstElementChild.cloneNode(true);
    const link = el.querySelector('a');
    link.href = 'p/' + p.id + '/';
    link.title = p.title + ' · ' + p.id;
    el.querySelector('h2').textContent = p.title;
    const cover = el.querySelector('.cover');
    if (p.cover && !deleted) {
      const image = new Image();
      image.alt = '';
      image.loading = 'lazy';
      image.src = link.href + 'cover';
      image.onerror = () => image.replaceWith('封面加载失败');
      cover.append(image);
    } else {
      cover.classList.add('typographic');
      const sheet = document.createElement('span');
      sheet.textContent = p.title;
      cover.append(sheet);
    }
    const tag = document.createElement('span');
    tag.textContent = deleted ? '已删除' : p.recovered ? '已恢复' : p.exported ? '已导出' : '草稿';
    tag.className = p.exported ? 'published' : '';
    el.querySelector('p').append(
      tag,
      p.count +
        ' 步 · ' +
        new Date(p.updated * 1000).toLocaleString('zh-CN', {
          month: 'numeric',
          day: 'numeric',
          hour: '2-digit',
          minute: '2-digit',
        }),
    );
    const menu = el.querySelector('.popup');
    const more = el.querySelector('.more');
    more.setAttribute('aria-label', '项目操作 · ' + p.title);
    more.onclick = (e) => {
      e.stopPropagation();
      const show = menu.hidden;
      closeMenus();
      menu.hidden = !show;
      more.setAttribute('aria-expanded', String(show));
      if (show) {
        menu.classList.toggle(
          'above',
          more.getBoundingClientRect().bottom + menu.offsetHeight > innerHeight,
        );
        if (e.detail === 0) menu.querySelector('button:not([hidden])').focus();
      }
    };
    el.querySelector('.backup').onclick = () => openDialog('backup', p);
    el.querySelector('.duplicate').onclick = () => openDialog('duplicate', p);
    el.querySelector('.rename').onclick = () => openDialog('rename', p);
    el.querySelector('.danger').onclick = () => openDialog('delete', p);
    el.querySelector('.rollback').hidden = !p.previous;
    el.querySelector('.rollback').onclick = () => openDialog('rollback', p);
    if (deleted) {
      link.removeAttribute('href');
      const restore = el.querySelector('.more');
      restore.className = 'restoreDeleted link';
      restore.textContent = '恢复';
      restore.setAttribute('aria-label', '恢复 ' + p.title);
      restore.removeAttribute('aria-expanded');
      restore.onclick = async () => {
        restore.disabled = true;
        try {
          await projectRequest('p/' + p.id + '/undelete', { revision: p.revision });
          group = 'allProjects';
          deleted = false;
          await load();
        } catch (err) {
          restore.disabled = false;
          fail(err);
        }
      };
      const purge = el.querySelector('.danger');
      purge.textContent = '永久删除';
      purge.onclick = () => openDialog('purge', p);
      menu.replaceWith(purge);
    }
    $('#cards').append(el);
  }
}
async function load() {
  const seq = ++loadId;
  const result = await fetch(deleted ? 'trash' : 'projects');
  if (!result.ok) throw Error('无法读取本地项目库');
  const list = await result.json();
  if (seq !== loadId) return;
  items = list;
  window.dispatchEvent(new CustomEvent("projectlist", {detail: deleted ? [] : list}));
  for (const id of Object.keys(groups)) $('#' + id).setAttribute('aria-pressed', group === id);
  $('#sectionName').textContent = groups[group];
  $('#trashHint').hidden = !deleted;
  render();
}
$('#search').oninput = render;
window.addEventListener('pageshow', () => load().catch(fail));
$('#restoreProject').onclick = () => $('#package').click();
$('#package').onchange = async (e) => {
  const file = e.target.files[0];
  e.target.value = '';
  if (!file) return;
  const button = $('#restoreProject');
  button.disabled = true;
  try {
    if (!file.size || file.size > 512 * 1024 ** 2) throw Error('请选择 512 MiB 以内的项目包');
    const response = await fetch('restore', {
      method: 'POST',
      headers: { 'Content-Type': 'application/octet-stream' },
      body: file,
    });
    const result = await response.json();
    if (!response.ok) throw Error(result.error);
    location.href = 'p/' + result.id + '/';
  } catch (err) {
    fail(err);
  } finally {
    button.disabled = false;
  }
};

function showPermissions(show) {
  $('#permissionsList').hidden = !show;
  $('#permissionsToggle').setAttribute('aria-expanded', String(show));
  $('#permissionsToggle').textContent = show ? '收起' : '录制权限';
}
async function desktopStatus() {
  const [{ permissions, shortcuts }, {values}] = await Promise.all([recordingStatus(),projectRequest('settings')]);
  const ready = permissions.accessibility && permissions.screen;
  $('#desktopPanel').hidden = false;
  $('#desktopPanel').classList.toggle('ready', ready);
  $('#desktopPanel h2').textContent = ready ? '录制已就绪' : '录制前准备';
  $('#desktopNote').textContent = ready
    ? shortcuts.record
      ? '按 ' + shortcuts.record + ' 开始或结束录制，倒计时 ' + values.quick + ' 秒后锁定当前窗口。'
      : '点击 Mac 菜单栏中的 ClickDoc 图标开始录制。'
    : '请在「隐私与安全性」中允许 ClickDoc 录制。截图和草稿只保存在本机。';
  for (const btn of document.querySelectorAll('[data-permission]')) {
    const allowed = permissions[btn.dataset.permission];
    btn.disabled = allowed;
    btn.textContent = allowed ? '✓ 已允许' : '前往设置';
  }
  $('#permissionHint').hidden = ready;
  return ready;
}

if (document.body.hasAttribute('data-desktop')) {
  $('#permissionsToggle').onclick = () => showPermissions($('#permissionsList').hidden);
  for (const btn of document.querySelectorAll('[data-permission]')) {
    btn.onclick = async () => {
      try {
        await projectRequest('permission', { kind: btn.dataset.permission });
      } catch (err) {
        fail(err);
      }
    };
  }
  window.addEventListener('focus', () => desktopStatus().catch(fail));
  async function openSection() {
    const section = location.hash;
    history.replaceState(null, '', location.pathname);
    if (section === '#record' && !$('#sourcePicker[open]')) $('#record').click();
    const ready = await desktopStatus();
    showPermissions(!ready || section === '#permissions');
  }
  window.addEventListener('hashchange', () => openSection().catch(fail));
  openSection().catch(fail);
}
