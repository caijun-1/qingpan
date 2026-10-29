/* =========================================================
   清盘 CleanDisk · 前端逻辑
   ========================================================= */
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

const state = {
  drives: [],
  isAdmin: false,
  settings: { theme: 'light', delete_mode: 'recycle', min_mb: 200, total_freed: 0, last_clean_at: null },
  categories: [],
  results: {},
  selected: new Set(),
  scanning: false,
  cleaning: false,
  large: { drive: 'C:\\', files: [], scanning: false },
  page: 'overview',
};

const CAT_ICONS = {
  temp_user: 'i-broom',
  temp_system: 'i-disk',
  browser_cache: 'i-overview',
  app_cache: 'i-folder',
  thumbnails: 'i-file',
  gpu_cache: 'i-disk',
  wer: 'i-alert',
  crash_dump: 'i-alert',
  windows_logs: 'i-file',
  update_cache: 'i-refresh',
  prefetch: 'i-play',
  recent: 'i-info',
  recycle_bin: 'i-trash',
};

const PAGE_NAMES = { overview: '概览', clean: '垃圾清理', large: '大文件', settings: '设置' };

/* --------------------------- 工具 --------------------------- */
function fmtBytes(n) {
  n = Number(n) || 0;
  if (n < 1) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let i = 0;
  let v = n;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i += 1;
  }
  let digits = 0;
  if (i > 0) digits = v >= 100 ? 0 : v >= 10 ? 1 : 2;
  return `${v.toFixed(digits)} ${units[i]}`;
}

function esc(str) {
  return String(str == null ? '' : str).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function api(method, ...args) {
  if (!window.pywebview || !window.pywebview.api) return Promise.resolve(null);
  return window.pywebview.api[method](...args);
}

function toast(message, type = 'ok') {
  const host = $('#toast-host');
  const el = document.createElement('div');
  el.className = `toast${type === 'error' ? ' error' : ''}`;
  el.innerHTML = `<svg><use href="#${type === 'error' ? 'i-alert' : 'i-check'}"></use></svg><span>${esc(message)}</span>`;
  host.appendChild(el);
  setTimeout(() => {
    el.classList.add('out');
    setTimeout(() => el.remove(), 260);
  }, 2600);
}

function confirmDialog({ title, message, okText = '确定', danger = false }) {
  return new Promise((resolve) => {
    const host = $('#modal-host');
    host.innerHTML = `
      <div class="modal-mask">
        <div class="modal">
          <h3>${esc(title)}</h3>
          <p>${message}</p>
          <div class="modal-actions">
            <button class="btn ghost" data-act="cancel">取消</button>
            <button class="btn ${danger ? 'danger-ghost' : 'primary'}" data-act="ok">${esc(okText)}</button>
          </div>
        </div>
      </div>`;
    const close = (val) => {
      host.innerHTML = '';
      resolve(val);
    };
    $('[data-act="cancel"]', host).onclick = () => close(false);
    $('[data-act="ok"]', host).onclick = () => close(true);
    $('.modal-mask', host).onclick = (e) => {
      if (e.target.classList.contains('modal-mask')) close(false);
    };
  });
}

/* --------------------------- 页面切换 --------------------------- */
function switchPage(page) {
  if (!PAGE_NAMES[page]) return;
  state.page = page;
  $$('.nav-item').forEach((el) => el.classList.toggle('active', el.dataset.page === page));
  $$('.page').forEach((el) => el.classList.toggle('active', el.id === `page-${page}`));
  $('#crumb').textContent = PAGE_NAMES[page];
  $('#scroller').scrollTop = 0;
}

/* --------------------------- 渲染 --------------------------- */
function renderDrives() {
  const grid = $('#drive-grid');
  if (!state.drives.length) {
    grid.innerHTML = '<div class="empty">没有检测到可用磁盘</div>';
    return;
  }
  grid.innerHTML = state.drives
    .map((d) => {
      const pct = Math.max(0.5, Math.min(100, d.percent));
      const r = 26;
      const c = 2 * Math.PI * r;
      const offset = c * (1 - pct / 100);
      const color = pct >= 90 ? '#ef5350' : pct >= 78 ? '#f0a020' : '';
      return `
      <div class="drive-card" data-drive="${esc(d.root)}">
        <div class="ring">
          <svg width="62" height="62" viewBox="0 0 62 62">
            <circle class="ring-track" cx="31" cy="31" r="${r}" fill="none" stroke-width="6"></circle>
            <circle class="ring-fill" cx="31" cy="31" r="${r}" fill="none" stroke-width="6"
              stroke-dasharray="${c.toFixed(1)}" stroke-dashoffset="${c.toFixed(1)}"
              data-offset="${offset.toFixed(1)}" ${color ? `style="stroke:${color}"` : ''}></circle>
          </svg>
          <div class="ring-label">${Math.round(d.percent)}%</div>
        </div>
        <div class="drive-info">
          <div class="drive-title">
            <span>${esc(d.letter)}:</span>
            <span class="tag">${esc(d.fs || '本地')}</span>
            ${d.system ? '<span class="tag">系统</span>' : ''}
          </div>
          <div class="drive-sub">可用 <b>${fmtBytes(d.free)}</b> · 共 ${fmtBytes(d.total)}</div>
          <div class="drive-sub" style="color:var(--text-3);margin-top:2px">${esc(d.label)}</div>
        </div>
      </div>`;
    })
    .join('');

  requestAnimationFrame(() => {
    $$('.ring-fill').forEach((el) => {
      el.style.strokeDashoffset = el.dataset.offset;
    });
  });

  $$('.drive-card').forEach((card) => {
    card.onclick = () => {
      const root = card.dataset.drive;
      state.large.drive = root;
      renderChips();
      switchPage('large');
    };
  });
}

function renderChips() {
  const box = $('#drive-chips');
  if (!state.drives.length) {
    box.innerHTML = '';
    return;
  }
  if (!state.drives.some((d) => d.root === state.large.drive)) {
    state.large.drive = state.drives[0].root;
  }
  box.innerHTML = state.drives
    .map((d) => `<button class="chip${d.root === state.large.drive ? ' active' : ''}" data-drive="${esc(d.root)}">${esc(d.letter)}:</button>`)
    .join('');
  $$('.chip', box).forEach((btn) => {
    btn.onclick = () => {
      state.large.drive = btn.dataset.drive;
      renderChips();
    };
  });
}

function catRow(cat) {
  const res = state.results[cat.id];
  const has = !!res;
  const size = has ? res.size : 0;
  const tone = cat.group === '应用缓存' ? 'tone-app' : cat.id === 'recycle_bin' ? 'tone-warn' : 'tone-sys';
  const badges = [];
  if (cat.risk === 'low') badges.push('<span class="badge low">低风险</span>');
  if (cat.risk === 'caution') badges.push('<span class="badge caution">谨慎</span>');
  if (cat.admin && !state.isAdmin) badges.push('<span class="badge admin">需管理员</span>');
  const checked = state.selected.has(cat.id);
  return `
    <div class="cat-item${checked ? ' checked' : ''}${has ? '' : ' pending'}" data-id="${cat.id}">
      <div class="cat-check"><svg><use href="#i-check"></use></svg></div>
      <div class="cat-icon ${tone}"><svg><use href="#${CAT_ICONS[cat.id] || 'i-file'}"></use></svg></div>
      <div class="cat-body">
        <div class="cat-name">${esc(cat.name)}${badges.join('')}</div>
        <div class="cat-desc">${esc(cat.desc)}</div>
      </div>
      <div class="cat-meta">
        <span class="cat-files" data-files>${has && res.files ? res.files.toLocaleString('zh-CN') + ' 个文件' : ''}</span>
        <span class="cat-size${has && size === 0 ? ' zero' : ''}" data-size>${has ? fmtBytes(size) : '未扫描'}</span>
      </div>
      <div class="scan-sweep"></div>
    </div>`;
}

function renderCategories() {
  const list = $('#cat-list');
  const groups = new Map();
  state.categories.forEach((cat) => {
    if (!groups.has(cat.group)) groups.set(cat.group, []);
    groups.get(cat.group).push(cat);
  });
  list.innerHTML = Array.from(groups.entries())
    .map(
      ([group, items]) => `
      <div class="cat-group">
        <div class="group-label">${esc(group)}</div>
        ${items.map(catRow).join('')}
      </div>`
    )
    .join('');

  $$('.cat-item', list).forEach((row) => {
    row.onclick = () => toggleCat(row.dataset.id);
  });
  syncSelectionUI();
}

function patchCatRow(id) {
  const row = $(`.cat-item[data-id="${id}"]`);
  const res = state.results[id];
  if (!row || !res) return;
  row.classList.remove('scanning');
  const sizeEl = $('[data-size]', row);
  const filesEl = $('[data-files]', row);
  sizeEl.textContent = fmtBytes(res.size);
  sizeEl.classList.toggle('zero', !res.size);
  filesEl.textContent = res.files ? `${res.files.toLocaleString('zh-CN')} 个文件` : '';
  row.classList.add('done-anim');
  setTimeout(() => row.classList.remove('done-anim'), 450);
}

function toggleCat(id) {
  if (!state.results[id]) return;
  if (state.selected.has(id)) state.selected.delete(id);
  else state.selected.add(id);
  const row = $(`.cat-item[data-id="${id}"]`);
  if (row) row.classList.toggle('checked', state.selected.has(id));
  syncSelectionUI();
}

function syncSelectionUI() {
  let total = 0;
  let selectedSize = 0;
  state.categories.forEach((cat) => {
    const r = state.results[cat.id];
    if (!r) return;
    total += r.size;
    if (state.selected.has(cat.id)) selectedSize += r.size;
  });

  $('#sum-size').textContent = fmtBytes(total);
  $('#sum-selected').textContent = fmtBytes(selectedSize);
  $('#action-count').textContent = String(state.selected.size);
  $('#action-size').textContent = fmtBytes(selectedSize);
  $('#btn-clean').disabled = state.selected.size === 0 || state.cleaning || state.scanning;

  const badge = $('#nav-badge');
  if (total > 0) {
    badge.hidden = false;
    badge.textContent = fmtBytes(total);
  } else {
    badge.hidden = true;
  }

  const allSelectable = state.categories.filter((c) => (state.results[c.id] || {}).size > 0);
  const allSelected = allSelectable.length > 0 && allSelectable.every((c) => state.selected.has(c.id));
  $('#btn-select-all').textContent = allSelected ? '取消全选' : '全选';
}

function updateStats() {
  $('#stat-total').textContent = fmtBytes(state.settings.total_freed || 0);
  $('#stat-last').textContent = state.settings.last_clean_at || '暂无记录';
  $('#stat-admin').textContent = state.isAdmin ? '管理员' : '标准用户';
  $('#admin-text').textContent = state.isAdmin ? '管理员权限' : '标准权限';
  $('#admin-pill').classList.toggle('on', state.isAdmin);
  $('#perm-desc').textContent = state.isAdmin
    ? '已获得管理员权限，可以清理 Windows 更新缓存、系统日志等项目'
    : '标准权限下，Windows 更新缓存、系统日志等少数项目无法清理';
  $('#btn-elevate').style.display = state.isAdmin ? 'none' : '';
  $('#ver').textContent = state.version || '1.0.0';
}

/* --------------------------- 扫描垃圾 --------------------------- */
async function startScan() {
  if (state.scanning || state.cleaning) return;
  state.scanning = true;
  state.results = {};
  state.selected.clear();
  renderCategories();

  $('#btn-scan').disabled = true;
  $('#scan-btn-text').textContent = '扫描中';
  $('#scan-status').textContent = '正在准备扫描…';
  $('#scan-bar').style.width = '2%';
  $('#hero-metric').textContent = '—';
  if (state.page !== 'clean') switchPage('clean');

  const res = await api('scan_junk');
  if (!res || !res.started) {
    state.scanning = false;
    $('#btn-scan').disabled = false;
    $('#scan-btn-text').textContent = '重新扫描';
    toast('当前有任务正在进行，请稍候', 'error');
  }
}

function onJunkStart(data) {
  state.scanTotal = data.total || 13;
  $('#scan-status').textContent = '开始扫描…';
}

function onJunkItemStart(data) {
  const row = $(`.cat-item[data-id="${data.id}"]`);
  if (row) {
    row.classList.add('scanning');
    const sizeEl = $('[data-size]', row);
    if (sizeEl) sizeEl.textContent = '扫描中';
  }
  const cat = state.categories.find((c) => c.id === data.id);
  if (cat) $('#scan-status').textContent = `正在扫描 · ${cat.name}`;
  const total = state.scanTotal || 13;
  $('#scan-bar').style.width = `${Math.min(96, ((data.index || 0) / total) * 100 + 4)}%`;
}

function onJunkItem(data) {
  state.results[data.id] = { size: data.size || 0, files: data.files || 0 };
  patchCatRow(data.id);
  const total = data.total || state.scanTotal || 13;
  $('#scan-bar').style.width = `${Math.min(99, ((data.index + 1) / total) * 100)}%`;
  syncSelectionUI();
}

function onJunkDone(data) {
  state.scanning = false;
  state.scanTotal = 0;
  $('#btn-scan').disabled = false;
  $('#scan-btn-text').textContent = '重新扫描';
  $('#scan-bar').style.width = '100%';
  const total = data.total_size || 0;
  $('#scan-status').textContent = total > 0 ? `扫描完成，共发现 ${fmtBytes(total)} 可清理内容` : '扫描完成，磁盘很干净';
  $('#hero-metric').textContent = total > 0 ? fmtBytes(total) : '0 B';
  $('#hero-hint').textContent = '上次扫描完成于 ' + new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' });

  state.categories.forEach((cat) => {
    const r = state.results[cat.id];
    if (r && r.size > 0 && cat.risk !== 'caution') state.selected.add(cat.id);
  });
  $$('.cat-item').forEach((row) => row.classList.toggle('checked', state.selected.has(row.dataset.id)));
  syncSelectionUI();
  setTimeout(() => {
    $('#scan-bar').style.width = '0%';
  }, 900);
}

/* --------------------------- 执行清理 --------------------------- */
async function startClean() {
  if (!state.selected.size || state.scanning || state.cleaning) return;
  const ids = Array.from(state.selected);
  const totalSize = ids.reduce((sum, id) => sum + ((state.results[id] || {}).size || 0), 0);

  if (ids.includes('recycle_bin')) {
    const ok = await confirmDialog({
      title: '清空回收站？',
      message: `回收站中的文件清空后将无法恢复（约 ${fmtBytes((state.results.recycle_bin || {}).size || 0)}）。确定继续吗？`,
      okText: '清空回收站',
      danger: true,
    });
    if (!ok) return;
  }

  state.cleaning = true;
  $('#btn-clean').disabled = true;
  $('#btn-scan').disabled = true;
  $('#scan-btn-text').textContent = '清理中';
  $('#scan-status').textContent = '正在清理…';
  $('#scan-bar').style.width = '3%';

  const res = await api('clean', ids);
  if (!res || !res.started) {
    state.cleaning = false;
    $('#btn-clean').disabled = false;
    $('#btn-scan').disabled = false;
    $('#scan-btn-text').textContent = '扫描';
    toast('当前有任务正在进行', 'error');
    return;
  }
  state.cleanTotal = ids.length;
  state.cleanSize = totalSize;
}

function onCleanItemStart(data) {
  const row = $(`.cat-item[data-id="${data.id}"]`);
  if (row) row.classList.add('scanning');
  const cat = state.categories.find((c) => c.id === data.id);
  if (cat) $('#scan-status').textContent = `正在清理 · ${cat.name}`;
}

function onCleanItem(data) {
  const row = $(`.cat-item[data-id="${data.id}"]`);
  if (row) {
    row.classList.remove('scanning');
    row.classList.remove('checked');
    const sizeEl = $('[data-size]', row);
    if (sizeEl) {
      sizeEl.textContent = '已清理';
      sizeEl.classList.add('zero');
    }
    const filesEl = $('[data-files]', row);
    if (filesEl) filesEl.textContent = '';
  }
  if (state.results[data.id]) {
    state.results[data.id].size = 0;
    state.results[data.id].files = 0;
  }
  state.selected.delete(data.id);
  const total = state.cleanTotal || 1;
  const idx = Object.keys(state.results || {}).length;
  $('#scan-bar').style.width = `${Math.min(99, (idx / total) * 100)}%`;
  syncSelectionUI();
}

async function onCleanDone(data) {
  state.cleaning = false;
  $('#btn-scan').disabled = false;
  $('#scan-btn-text').textContent = '重新扫描';
  $('#btn-clean').disabled = true;
  $('#scan-bar').style.width = '100%';
  syncSelectionUI();

  if (data.freed > 0) {
    $('#scan-status').textContent = `清理完成，本次释放 ${fmtBytes(data.freed)}`;
    toast(`已释放 ${fmtBytes(data.freed)} 空间`);
  } else {
    $('#scan-status').textContent = data.failed ? '部分文件正在使用中，未能清理' : '没有可清理的内容';
    if (data.failed) toast('部分文件被占用，已自动跳过', 'error');
  }

  state.settings.total_freed = data.total_freed;
  state.settings.last_clean_at = new Date().toISOString().slice(0, 16).replace('T', ' ');
  if (data.drives) {
    state.drives = data.drives;
    renderDrives();
    renderChips();
  }
  updateStats();
  $('#hero-metric').textContent = '0 B';
  setTimeout(() => {
    $('#scan-bar').style.width = '0%';
  }, 900);
}

/* --------------------------- 大文件 --------------------------- */
function renderFiles(files) {
  const list = $('#file-list');
  if (!files.length) {
    list.innerHTML = `
      <div class="empty">
        <svg><use href="#i-empty"></use></svg>
        <div>这个分区里没有找到符合条件的大文件</div>
      </div>`;
    return;
  }
  list.innerHTML = files
    .map(
      (f) => `
      <div class="file-row" data-path="${esc(f.path)}">
        <div class="file-icon"><svg><use href="#i-file"></use></svg></div>
        <div class="file-body">
          <div class="file-name">${esc(f.name)}</div>
          <div class="file-path">${esc(f.dir)}</div>
        </div>
        <div class="file-size">${fmtBytes(f.size)}</div>
        <div class="row-actions">
          <button class="icon-btn" data-act="reveal" title="打开所在位置"><svg><use href="#i-folder"></use></svg></button>
          <button class="icon-btn danger" data-act="delete" title="删除"><svg><use href="#i-trash"></use></svg></button>
        </div>
      </div>`
    )
    .join('');

  $$('.file-row', list).forEach((row) => {
    const path = row.dataset.path;
    $('[data-act="reveal"]', row).onclick = (e) => {
      e.stopPropagation();
      api('reveal_path', path);
    };
    $('[data-act="delete"]', row).onclick = async (e) => {
      e.stopPropagation();
      await removeFile(path, row);
    };
    row.ondblclick = () => api('reveal_path', path);
  });
}

async function removeFile(path, row) {
  const mode = state.settings.delete_mode;
  const name = path.split('\\').pop();
  const ok = await confirmDialog({
    title: mode === 'permanent' ? '永久删除该文件？' : '删除该文件？',
    message:
      mode === 'permanent'
        ? `「${esc(name)}」将被永久删除，无法通过回收站找回。`
        : `「${esc(name)}」将被移到回收站，可以随时还原。`,
    okText: '删除',
    danger: mode === 'permanent',
  });
  if (!ok) return;

  const res = await api('delete_files', [path], mode);
  if (res && res.freed > 0) {
    row.style.transition = 'opacity .2s, transform .2s';
    row.style.opacity = '0';
    row.style.transform = 'translateX(12px)';
    setTimeout(() => row.remove(), 200);
    toast(`已删除，释放 ${fmtBytes(res.freed)}`);
    if (res.drives) {
      state.drives = res.drives;
      renderDrives();
    }
    if (res.total_freed) {
      state.settings.total_freed = res.total_freed;
      state.settings.last_clean_at = new Date().toISOString().slice(0, 16).replace('T', ' ');
      updateStats();
    }
  } else {
    toast('删除失败，文件可能正在被使用', 'error');
  }
}

async function startLargeScan() {
  if (state.large.scanning) return;
  state.large.scanning = true;
  $('#btn-scan-large').disabled = true;
  $('#btn-cancel-large').hidden = false;
  $('#large-status').classList.add('show');
  $('#large-bar').style.width = '2%';
  $('#large-path').textContent = '准备扫描 ' + state.large.drive;
  $('#file-list').innerHTML = '';

  const res = await api('scan_large', state.large.drive, Number($('#min-size').value));
  if (!res || !res.started) {
    state.large.scanning = false;
    $('#btn-scan-large').disabled = false;
    $('#btn-cancel-large').hidden = true;
    $('#large-status').classList.remove('show');
    toast('当前有任务正在进行', 'error');
  }
}

function onLargeDone(data) {
  state.large.scanning = false;
  $('#btn-scan-large').disabled = false;
  $('#btn-cancel-large').hidden = true;
  $('#large-status').classList.remove('show');
  if (data.error) {
    $('#file-list').innerHTML = `<div class="empty"><div>${esc(data.error)}</div></div>`;
    return;
  }
  state.large.files = data.files || [];
  renderFiles(state.large.files);
  const msg = data.cancelled ? '已停止扫描' : `找到 ${data.total_count} 个大文件，共 ${fmtBytes(data.total_size)}`;
  toast(msg);
}

/* --------------------------- 设置 --------------------------- */
function applyTheme(theme) {
  document.documentElement.dataset.theme = theme === 'dark' ? 'dark' : 'light';
  $$('#seg-theme button').forEach((b) => b.classList.toggle('active', b.dataset.value === theme));
}

function bindSettings() {
  $$('#seg-theme button').forEach((btn) => {
    btn.onclick = async () => {
      state.settings.theme = btn.dataset.value;
      applyTheme(state.settings.theme);
      await api('save_settings', { theme: state.settings.theme });
    };
  });
  $$('#seg-delete button').forEach((btn) => {
    btn.onclick = async () => {
      state.settings.delete_mode = btn.dataset.value;
      $$('#seg-delete button').forEach((b) => b.classList.toggle('active', b === btn));
      await api('save_settings', { delete_mode: state.settings.delete_mode });
    };
  });
  $$('#seg-size button').forEach((btn) => {
    btn.onclick = async () => {
      state.settings.min_mb = Number(btn.dataset.value);
      $$('#seg-size button').forEach((b) => b.classList.toggle('active', b === btn));
      $('#min-size').value = String(state.settings.min_mb);
      await api('save_settings', { min_mb: state.settings.min_mb });
    };
  });

  $('#btn-elevate').onclick = async () => {
    const ok = await confirmDialog({
      title: '以管理员身份重启？',
      message: '重启后可清理 Windows 更新缓存、系统临时文件等需要更高权限的项目。当前窗口会自动关闭。',
      okText: '立即重启',
    });
    if (ok) await api('elevate');
  };
}

/* --------------------------- 事件绑定 --------------------------- */
function bindEvents() {
  $$('.nav-item').forEach((btn) => {
    btn.onclick = () => switchPage(btn.dataset.page);
  });

  $('#win-min').onclick = () => api('minimize');
  $('#win-max').onclick = () => api('toggle_maximize');
  $('#win-close').onclick = () => api('close');

  $('#btn-refresh').onclick = async () => {
    const res = await api('refresh_drives');
    if (res) {
      state.drives = res.drives;
      state.isAdmin = res.is_admin;
      renderDrives();
      renderChips();
      updateStats();
      toast('磁盘信息已刷新');
    }
  };

  $('#btn-hero-scan').onclick = startScan;
  $('#btn-scan').onclick = startScan;
  $('#btn-clean').onclick = startClean;

  $('#btn-select-all').onclick = () => {
    const selectable = state.categories.filter((c) => (state.results[c.id] || {}).size > 0);
    const allSelected = selectable.length > 0 && selectable.every((c) => state.selected.has(c.id));
    state.selected.clear();
    if (!allSelected) selectable.forEach((c) => state.selected.add(c.id));
    $$('.cat-item').forEach((row) => row.classList.toggle('checked', state.selected.has(row.dataset.id)));
    syncSelectionUI();
  };

  $('#btn-scan-large').onclick = startLargeScan;
  $('#btn-cancel-large').onclick = () => api('cancel');
  $('#min-size').onchange = () => {
    state.settings.min_mb = Number($('#min-size').value);
    api('save_settings', { min_mb: state.settings.min_mb });
  };

  $('#admin-pill').onclick = () => {
    if (!state.isAdmin) $('#btn-elevate').click();
  };

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') $('#modal-host').innerHTML = '';
  });
}

/* --------------------------- 后端事件 --------------------------- */
window.__qp = (evt) => {
  if (!evt || !evt.type) return;
  const data = evt.data || {};
  switch (evt.type) {
    case 'junk_start':
      onJunkStart(data);
      break;
    case 'junk_item_start':
      onJunkItemStart(data);
      break;
    case 'junk_item':
      onJunkItem(data);
      break;
    case 'junk_done':
      onJunkDone(data);
      break;
    case 'clean_start':
      state.cleanTotal = data.total;
      break;
    case 'clean_item_start':
      onCleanItemStart(data);
      break;
    case 'clean_item':
      onCleanItem(data);
      break;
    case 'clean_done':
      onCleanDone(data);
      break;
    case 'large_start':
      $('#large-status').classList.add('show');
      break;
    case 'large_progress': {
      const p = data;
      $('#large-path').textContent = p.current || '';
      const pct = Math.min(92, Math.max(4, Math.log10(1 + (p.scanned || 0)) * 12));
      $('#large-bar').style.width = `${pct}%`;
      break;
    }
    case 'large_done':
      onLargeDone(data);
      break;
    default:
      break;
  }
};

/* --------------------------- 启动 --------------------------- */
async function boot() {
  const info = await api('boot');
  if (!info) return;
  state.version = info.version;
  state.drives = info.drives || [];
  state.isAdmin = info.is_admin;
  state.settings = Object.assign(state.settings, info.settings || {});
  state.categories = info.categories || [];

  applyTheme(state.settings.theme);
  $$('#seg-delete button').forEach((b) => b.classList.toggle('active', b.dataset.value === state.settings.delete_mode));
  $$('#seg-size button').forEach((b) => b.classList.toggle('active', Number(b.dataset.value) === Number(state.settings.min_mb)));
  $('#min-size').value = String(state.settings.min_mb);

  renderDrives();
  renderChips();
  renderCategories();
  updateStats();
  bindEvents();
  bindSettings();
}

if (window.pywebview && window.pywebview.api) {
  boot();
} else {
  window.addEventListener('pywebviewready', boot);
}