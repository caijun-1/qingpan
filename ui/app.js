'use strict';

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const esc = value => String(value ?? '').replace(/[&<>"']/g, c =>
  ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'})[c]);
const num = x => Number(x || 0).toLocaleString('zh-CN');
const sum = (list, fn) => list.reduce((total, item) => total + fn(item), 0);
const pages = {
  home: '空间概览', all: '全面清理', ai: 'AI 专清', dev: '开发缓存',
  project: '项目缓存', large: '大文件', duplicates: '重复文件',
  history: '清理记录', settings: '设置', bin: '回收站',
};
const labels = {recycle:'移入回收站', permanent:'永久删除', bin:'清空回收站'};
const state = {
  page:'home', settings:{}, drives:[], bin:{}, rules:[], tools:{}, tool:'', admin:false, version:'',
  scans:{}, choices:{}, filters:{}, folders:{}, search:'', order:'size', offset:0,
  task:null, launching:false, currentDrive:'', maximized:false, updated:'',
};
const systemDark = window.matchMedia('(prefers-color-scheme: dark)');
const dialog = $('#dialog');
let toastTimer;
let fileRequest = 0;
let modalRequest = 0;
let modalState = null;
let queryTimer;

function unit(bytes, precision) {
  const n = Math.max(0, Number(bytes) || 0);
  const power = Math.min(5, Math.max(0, Math.floor(Math.log2(n || 1) / 10)));
  const amount = n / 1024 ** power;
  const digits = precision ?? (power === 0 ? 0 : (amount < 10 ? 2 : 1));
  return [amount.toLocaleString('zh-CN', {maximumFractionDigits:digits,
          minimumFractionDigits:precision ?? 0}), ['B','KB','MB','GB','TB','PB'][power]];
}
function bytes(value) { return unit(value).join(' '); }
function when(ms) {
  const date = new Date(ms);
  if (Number.isNaN(+date)) return '—';
  return date.toLocaleString('zh-CN',{year:'numeric',month:'2-digit',day:'2-digit',
    hour:'2-digit',minute:'2-digit',hour12:false}).replaceAll('/', '-');
}
function now() {
  return new Date().toLocaleTimeString('zh-CN', {hour:'2-digit',minute:'2-digit',hour12:false});
}
function toast(text, error = false) {
  const box = $('#toast');
  box.hidden = false;
  box.className = error ? 'error' : '';
  box.innerHTML = icon(error ? 'warn' : 'check', 17) + esc(text);
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => box.hidden = true, error ? 5000 : 3200);
}
async function call(name, ...args) {
  if (!window.pywebview?.api?.[name]) throw new Error('请在留白客户端中运行');
  let value;
  try {
    value = await window.pywebview.api[name](...args);
  } catch {
    throw new Error('操作未完成，请重试或重启留白');
  }
  if (value?.error) throw new Error(value.error);
  return value;
}
function button(action, text, glyph = '', cls = 'plain', attrs = '') {
  return `<button type="button" data-do="${action}" class="btn ${cls}" ${attrs}>
    ${glyph ? icon(glyph, 17) : ''}${esc(text)}</button>`;
}
function iconButton(action, label, glyph, extra = '', cls = '') {
  return `<button type="button" class="icon-button ${cls}" data-do="${action}" title="${esc(label)}"
    aria-label="${esc(label)}" ${extra}>${icon(glyph, 17)}</button>`;
}
function empty(title, desc = '', glyph = 'empty', content = '') {
  return `<div class="empty"><span>${icon(glyph, 33)}</span><strong>${esc(title)}</strong>
    ${desc ? `<p>${esc(desc)}</p>` : ''}${content}</div>`;
}
function heading(title, subtitle = '', actions = '') {
  return `<div class="heading"><div><h1>${esc(title)}</h1>
    ${subtitle ? `<p>${esc(subtitle)}</p>` : ''}</div>
    <div class="row head-actions">${actions}</div></div>`;
}
function info(t, i = 'info', cls = '') {
  return `<div class="notice ${cls}">${icon(i,16)}<span>${esc(t)}</span></div>`;
}
function controls() {
  const dark = document.documentElement.dataset.theme === 'dark';
  $('#controls').innerHTML =
    iconButton('theme', dark?'切换浅色':'切换深色', dark?'sun':'moon')+'<i></i>'+
    iconButton('minimize','最小化','min')+
    iconButton('maximize',state.maximized?'还原':'最大化',state.maximized?'restore':'max')+
    iconButton('close','关闭','close','','close');
}
function applyTheme() {
  const theme = state.settings.theme;
  document.documentElement.dataset.theme = theme === 'system' ? (systemDark.matches?'dark':'light') : theme;
  controls();
}
systemDark.addEventListener('change', applyTheme);
function navigation() {
  const current = state.page === 'project' ? 'dev' : state.page;
  const busy = state.task?.kind === 'project' ? 'dev' : state.task?.kind;
  const link = key => `<button type="button" data-do="nav" data-page="${key}" class="nav-link"
    ${current === key ? 'aria-current="page"' : ''}>${icon(key === 'home'?'overview':key,20)}
    <span>${pages[key]}</span>${busy === key ? '<i class="spinner"></i>' : ''}</button>`;
  $('#nav').innerHTML = link('home')+link('all')+
    '<div class="nav-label">专项清理</div>'+link('ai')+link('dev')+
    '<div class="nav-label">文件整理</div>'+link('large')+link('duplicates');
  $('#preferences').innerHTML = link('history')+link('settings');
  $('#edition').innerHTML = `<button data-do="nav" data-page="settings" title="运行权限">
    ${icon('shield',16)}${state.admin ? '管理员权限' : '标准权限'}</button>
    <span>v${esc(state.version)}</span>`;
}
function go(page) {
  if (!(page in pages)) return;
  if (dialog.open) dialog.close();
  state.page = page;
  state.offset = 0;
  state.search = '';
  state.order = 'size';
  render();
}
function render() {
  fileRequest++;
  clearTimeout(queryTimer);
  navigation();
  const root = $('#main');
  root.className = 'page-' + state.page;
  const busy = state.task && state.task.kind !== 'bin' && state.task.kind !== state.page ?
    `<button class="busy-link" data-do="resume"><i class="spinner"></i>${pages[state.task.kind]}正在${state.task.action === 'scan'?'扫描':'处理'}，查看进度 ${icon('right',14)}</button>` : '';
  let content = '';
  if (state.task?.kind === state.page || state.task?.kind === 'bin') content = progressView();
  else if (state.page === 'home') content = home();
  else if (state.page === 'settings') content = settingsView();
  else if (state.page === 'history') content = historyView();
  else content = toolView();
  root.innerHTML = busy + content;
  if ($('#large-rows')) loadLarge();
  if ($('#progress-label')) paintProgress();
  if ($('#selection')) syncSelection();
}

function driveCard(d, i) {
  const percent = Math.min(100, Math.max(0, Number(d.percent) || 0));
  const name = d.label && d.label !== '本地磁盘' ? d.label : (d.system ? '系统盘' : '本地磁盘');
  return `<button type="button" class="panel drive ${percent>=90?'high':percent>=80?'medium':''}"
    data-do="drive" data-index="${i}" title="查找 ${esc(d.letter)} 盘的大文件">
    <div class="row drive-name">${diskArt(i,d.system)}
      <strong class="ellipsis">${esc(name)} (${esc(d.letter)}:)</strong>
      ${d.fs?`<span class="fs">${esc(d.fs)}</span>`:''}
      <span class="push used">已用 ${percent}%</span></div>
    <div class="meter"><div style="width:${percent}%"></div></div>
    <div class="row drive-size"><span><b>${bytes(d.free)}</b> 可用</span>
    <span class="push">共 ${bytes(d.total)}</span></div></button>`;
}
function home() {
  const [amount, suffix] = unit(sum(state.drives,d=>d.free), 1);
  const total = sum(state.drives, d=>d.total);
  const shortcuts = {ai:'智能体与编辑器',dev:'开发工具与项目',large:'按大小查找',duplicates:'比对相同内容'};
  const binLabel = state.bin.available ? '回收站  ' + bytes(state.bin.size) : '回收站';
  const lastScan = state.scans.all;
  const action = state.task ? button('resume','查看进度','timer','primary big') :
    button(lastScan ? 'results' : 'full',lastScan?'查看扫描结果':'全面扫描',lastScan?'right':'all','primary big');
  return `<div class="scroll home-scroll">
    ${heading(pages.home, '', `<span class="updated">${esc(state.updated)} 更新</span>${button('refresh','刷新','refresh','light')}`)}
    <div class="landscape">
      <div class="hero-body">
        <div class="hero-label">本机可用空间</div>
        <div class="hero-number">${state.drives.length?amount:'—'} <span>${state.drives.length?suffix:''}</span>
          <em> / &nbsp;${bytes(total)}</em></div>
        <div class="row hero-buttons">${action}
          ${lastScan && !state.task ? button('full','重新扫描','refresh','text') :
            `<span>${icon('shield',15)}扫描不会删除文件</span>`}
        </div>
      </div>
    </div>
    <div class="section-title"><h2>本地磁盘</h2>
      <button type="button" data-do="bin" class="bin-link">${icon('trash',16)}${esc(binLabel)}${icon('right',13)}</button></div>
    <div class="drives ${state.drives.length===1?'single':''}">
      ${state.drives.map(driveCard).join('') || info('未检测到本地磁盘，请稍后刷新。','warn')}
    </div>
    <div class="section-title"><h2>快捷工具</h2></div>
    <div class="tools">${Object.keys(shortcuts).map(k => `<button type="button" class="panel shortcut" data-do="nav" data-page="${k}">
      ${art(k)}<span><strong>${pages[k]}</strong><small>${shortcuts[k]}</small></span>${icon('right',15)}</button>`).join('')}
    </div>
  </div>`;
}

function segmented(key, labelsByValue) {
  return `<div class="segmented">${Object.entries(labelsByValue).map(([v, name]) =>
    `<button data-do="pref" data-key="${key}" data-value="${v}"
    aria-pressed="${String(state.settings[key])===v}">${name}</button>`).join('')}</div>`;
}
function selector(key, values, selected, disabled = false) {
  const names = {tool:'AI 工具范围',root:'扫描位置',min_mb:'大文件起始大小',duplicate_mb:'重复文件起始大小',order:'排序方式',age:'缓存保留时间'};
  return `<label class="select"><select data-select="${key}" aria-label="${esc(names[key]||key)}" ${disabled?'disabled':''}>
    ${values.map(([v,l])=>`<option value="${esc(v)}" ${String(v)===String(selected)?'selected':''}>${esc(l)}</option>`).join('')}
  </select>${icon('down',14)}</label>`;
}
function selectSize(key) {
  const values = key === 'min_mb'?[50,100,200,500,1024,2048,5120]:[1,5,10,50,100,500];
  return selector(key, values.map(n=>[n,'至少 '+bytes(n*1048576)]), state.settings[key], !!state.task);
}
function settingRow(title, desc, control) {
  return `<div class="setting-row"><div><strong>${esc(title)}</strong><p>${esc(desc)}</p></div>${control}</div>`;
}
function settingsView() {
  const prefs = state.settings;
  return heading('设置') + `<div class="scroll settings-scroll">
    <h2>常规</h2><section class="panel">
      ${settingRow('外观主题','跟随系统时会自动切换浅色与深色。',segmented('theme',{light:'浅色',dark:'深色',system:'跟随系统'}))}
      ${settingRow('默认处理方式','适用于所有清理工具。永久删除无法从回收站还原。',segmented('delete_mode',{recycle:'移入回收站',permanent:'永久删除'}))}
      ${settingRow('缓存保留时间','跳过近期修改的文件。若规则要求保留更久，将采用较长时间。',
        selector('age',[1,3,7,14,30,60,90].map(n=>[n,`至少 ${n} 天`]),prefs.age,!!state.task))}
      ${settingRow('大文件起始大小','查找大文件时使用的最小体积。',selectSize('min_mb'))}
      ${settingRow('重复文件起始大小','阈值越低，需要读取的文件越多。',selectSize('duplicate_mb'))}
    </section>
    <h2>排除文件夹</h2><section class="panel">
      ${settingRow('始终跳过以下位置','所有扫描都将跳过这些目录及其子目录。',button('exclude','添加文件夹','add','plain'))}
      ${prefs.excluded.map((f,i)=>`<div class="setting-row excluded">${icon('folder')}<span>${esc(f)}</span>
          ${iconButton('remove-exclusion','移除排除项','close',`data-index="${i}"`)}</div>`).join('')}
    </section>
    <h2>运行信息</h2><section class="panel">
      ${settingRow(state.admin?'管理员权限':'标准权限',state.admin?'已使用管理员权限运行。':'访问受限的系统目录时可能需要管理员权限。',
        state.admin?icon('shield',22):button('elevate','以管理员身份重启','shield'))}
      <div class="setting-row about"><img src="../assets/icon.svg" alt="" width="38" height="38">
        <div><strong>留白 Liubai &nbsp; v${esc(state.version)}</strong>
        <p>扫描和清理均在本机进行。设置与汇总记录保存在 %APPDATA%\\Liubai。</p></div></div>
    </section></div>`;
}
function historyView() {
  const s = state.settings;
  return heading('清理记录','仅在本机保留最近 50 次记录，不记录文件名和路径。',
    button('clear-history','清除记录','trash','plain',s.history.length?'':'disabled'))+
    `<div class="scroll history">
      <div class="panel history-summary">
        <div><small>累计移入回收站</small><b>${bytes(s.recycled)}</b></div>
        <div><small>累计永久删除</small><b>${bytes(s.deleted)}</b></div>
        <div><small>当前回收站</small><b>${state.bin.available?bytes(state.bin.size):'—'}</b></div>
        ${button('bin','管理回收站','trash')}
      </div>
      ${info('移入回收站的文件仍占用空间。统计采用文件大小，磁盘实际余量请查看空间概览。')}
      <section class="panel">
        ${s.history.map(row=>`<div class="history-row">
          <span class="tile ${row.kind}">${icon(row.kind==='bin'?'trash':row.kind,20)}</span>
          <div><strong>${pages[row.kind]}</strong><p>${esc(row.time)}${row.cancelled?' · 已停止':''}</p></div>
          <span>${labels[row.mode]}</span><span>${num(row.removed)} 项${row.failed?' · 跳过 '+num(row.failed)+' 项':''}</span>
          <b>${bytes(row.size)}</b></div>`).join('')||empty('暂无清理记录','完成首次清理后，记录会显示在这里。','history')}
      </section></div>`;
}
