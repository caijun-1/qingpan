'use strict';

const helper = {
  all: '检查系统、应用、AI 工具和开发缓存，确认后再处理。',
  ai: '检查智能体与编辑器缓存。会话、作品和模型仅统计占用。',
  dev: '检查本机开发工具，也可以指定项目查找构建缓存。',
  project: '仅检查指定项目中的 Python 和前端构建缓存。',
  large: '按文件大小排序，双击文件即可定位到所在目录。',
  duplicates: '先比较大小，再计算哈希并逐字节核对。每组至少保留一份。',
};
const risks = {suggested:'推荐', review:'手动确认', protected:'仅统计'};
const groupGlyph = {'AI 工具':'ai','开发缓存':'dev','应用缓存':'app','系统清理':'disk'};
const catGlyph = b => b.risk === 'protected' ? 'lock' : b.id.endsWith('_logs') ? 'file' : ({
  browser:'globe', temp:'folder', thumbs:'layers', cursor:'dev', claude_cache:'sun',
  recent:'history', automation:'globe', antigravity:'sparkle', trae:'layers', windsurf:'app',
}[b.id] || groupGlyph[b.group] || 'folder');
function current() { return state.scans[state.page]; }
function bucket(id) { return current()?.buckets.find(b => b.id === id); }
function selection() { return state.choices[state.page] ||= {}; }
function pickAll(b, value) {
  if (b.risk === 'protected' || !b.count) return;
  const picks = selection();
  if (value && state.page === 'duplicates') {
    picks[b.id] = {all:true, indices:new Set([0]), count:b.count-1, size:b.savings};
  } else if (value) {
    picks[b.id] = {all:true, indices:new Set(), count:b.count, size:b.size};
  } else {
    delete picks[b.id];
  }
}
function recommended() {
  state.choices[state.page] = {};
  for (const b of current().buckets) if (b.risk === 'suggested') pickAll(b, true);
}
function checkBox(action, name, checked, attrs = '', mixed = false) {
  return `<input type="checkbox" data-do="${action}" aria-label="${esc(name)}"
    ${checked?'checked':''} ${mixed?'data-mixed="true"':''} ${attrs}>`;
}
function toggleFile(id, index, size, checked) {
  const b = bucket(id);
  if (!b || b.risk === 'protected') return;
  const picks = selection();
  const c = picks[id] ||= {all:false, indices:new Set(), count:0, size:0};
  const wasChecked = c.all !== c.indices.has(index);
  if (wasChecked === checked) return;
  if (state.page === 'duplicates' && checked && c.count >= b.count - 1) {
    toast('每组至少保留一份文件',true);
    syncSelection();
    return;
  }
  if (c.all === checked) c.indices.delete(index);
  else c.indices.add(index);
  c.count += checked ? 1 : -1;
  c.size += checked ? size : -size;
  if (!c.count) delete picks[id];
  syncSelection();
}
function choicesPayload() {
  const body = {};
  for (const [id, value] of Object.entries(selection())) {
    if (value.count) body[id] = {all:value.all, indices:[...value.indices]};
  }
  return body;
}
function syncSelection() {
  const picks = selection();
  const totalCount = sum(Object.values(picks), c=>c.count);
  const totalSize = sum(Object.values(picks), c=>c.size);
  const summary = $('#selection');
  if (summary) {
    summary.innerHTML = `已选 <b>${num(totalCount)}</b> 个文件，合计 <strong>${bytes(totalSize)}</strong>`;
    $('[data-do="prepare"]').disabled = !totalCount || !!state.task;
    const clear = $('[data-do="clear"]');
    if (clear) clear.disabled = !totalCount;
  }
  for (const box of $$('[data-do="pick"]')) {
    const b = bucket(box.dataset.id);
    if (!b) continue;
    const count = picks[b.id]?.count || 0;
    box.indeterminate = !!count && count !== b.count;
    box.checked = count === b.count && count !== 0;
    box.closest('.bucket-row')?.classList.toggle('picked', !!count);
  }
  for (const box of $$('[data-do="file"]')) {
    const c = picks[box.dataset.id];
    box.checked = !!c && (c.all !== c.indices.has(+box.dataset.index));
    box.closest('.file-row').classList.toggle('picked', box.checked);
    box.disabled = state.page === 'duplicates' && !box.checked && c?.count >= bucket(box.dataset.id).count - 1;
  }
  for (const badge of $$('[data-picked]')) {
    const count = picks[badge.dataset.picked]?.count;
    badge.textContent = count ? `已选 ${num(count)} 份` : '';
  }
  if ($('#modal-count') && modalState) {
    const c = picks[modalState.id];
    $('#modal-count').textContent = `本项已选 ${num(c?.count)} 个 · ${bytes(c?.size)}`;
  }
  for (const btn of $$('[data-do="pick-page"]')) {
    const root = btn.closest('dialog') || $('#main');
    const items = $$('[data-do="file"]',root);
    btn.disabled = !items.length;
    btn.textContent = items.every(x=>x.checked) && items.length ? '取消本页' : '选择本页';
  }
  const groupToggle = $('#modal-select');
  if (groupToggle && modalState) {
    const b = bucket(modalState.id);
    groupToggle.textContent = state.page === 'duplicates' ?
      (picks[b.id]?.count?'取消本组':'保留最新一份') :
      (picks[b.id]?.count === b.count?'取消整项':'选中整项');
  }
}

function toolView() {
  const page = state.page;
  const scan = current();
  const isFile = ['large','duplicates'].includes(page);
  const project = page === 'project';
  const dev = project || page === 'dev';
  const canScan = !(project && !state.folders.project) &&
    !(isFile && !(state.folders[page] || state.drives.length));
  const start = button('scan',scan?'重新扫描':'开始扫描',scan?'refresh':'all','primary',
                       state.task || !canScan ? 'disabled':'');
  const tool = page==='ai' ? selector('tool',[['','全部 AI 工具'],...Object.entries(state.tools)],state.tool,!!state.task) : '';
  const title = heading(dev ? pages.dev : pages[page],helper[page],tool+start);
  const tabs = dev ? `<div class="tabs dev-tabs">${['dev','project'].map(k=>
    `<button data-do="nav" data-page="${k}" aria-pressed="${page===k}">${k==='dev'?'全局缓存':'项目缓存'}</button>`).join('')}</div>` : '';
  const toolbar = (isFile || project) ? pathToolbar(page) : '';
  if (!scan) {
    let intro;
    if (isFile || project) {
      const msg = project ? ['选择项目文件夹', '支持 Python 字节码、pytest、Ruff、mypy、Next.js、Vite 等缓存。'] :
        (page === 'duplicates' ? ['查找内容相同的文件','建议从下载或图片文件夹开始。完整比对会读取本地文件，可能需要一些时间。'] :
        ['查找占用空间的大文件','选择磁盘或文件夹并设定大小。系统、应用数据目录和云端占位文件会跳过。']);
      if (project && state.folders.project) msg[0] = '已选择项目，可以开始扫描';
      intro = `<div class="scroll panel file-empty">${empty(msg[0],msg[1],page,
        project && !state.folders.project?button('choose','选择文件夹','folder'):'')}</div>`;
    } else {
      const groups = page==='all' ? ['系统清理','应用缓存','AI 工具','开发缓存'] : [page==='ai'?'AI 工具':'开发缓存'];
      const rules = state.rules.filter(r=>groups.includes(r.group) && (page!=='ai' || !state.tool || r.tool===state.tool));
      const protection = rules.filter(r=>r.risk==='protected').length;
      intro = `<div class="summary preflight"><span class="tile ${page}">${icon(page,24)}</span>
        <div><b>${rules.length-protection} 项清理规则${protection?` · ${protection} 项保护规则`:''}</b>
          <p>${protection===rules.length?'该范围仅统计占用，不会提供删除选项。':`至少保留最近 ${state.settings.age} 天的缓存。旧日志和下载包由你手动选择。`}</p></div>
        ${button('nav','调整设置','settings','text','data-page="settings"')}</div>
        <div class="scroll rules">${groups.map(group=>`<h2>${group}</h2><section class="panel">${
          rules.filter(r=>r.group===group).map(r=>ruleRow(r,false)).join('')}</section>`).join('')}</div>`;
    }
    return title+tabs+toolbar+intro;
  }
  const stats = resultStats(scan);
  const list = page==='large' ? largeList() : page==='duplicates' ? duplicateList(scan) : categories(scan);
  return title+tabs+toolbar+stats+list+footer(scan);
}

function pathToolbar(page) {
  const isProject = page === 'project';
  const folder = state.folders[page];
  const options = state.drives.map(d=>[d.root,`${d.label||'本地磁盘'} (${d.letter}:)`]);
  if (folder) options.push([folder,folder]);
  const disabled = state.task?'disabled':'';
  return `<div class="path-toolbar row">
    ${isProject ? `<div class="path-box ellipsis" title="${esc(folder)}">${icon('folder')}<span class="ellipsis">${esc(folder||'尚未选择项目目录')}</span></div>` :
      selector('root',options,folder||state.currentDrive,!!state.task)}
    ${button('choose',isProject?'选择项目':'选择文件夹','folder','plain',disabled)}
    ${isProject?'':selectSize(page==='large'?'min_mb':'duplicate_mb')}
    ${folder && !isProject ? iconButton('reset-folder','改为扫描磁盘','close',disabled):''}
  </div>`;
}

function resultStats(scan) {
  const meta = scan.meta;
  const available = scan.buckets.filter(b=>b.risk!=='protected');
  const keep = sum(scan.buckets.filter(b=>b.risk==='protected'), b=>b.size);
  const isDup = scan.kind==='duplicates';
  const size = sum(available, b=>b.savings);
  const label = isDup?'重复占用':scan.kind==='large'?'大文件合计':'可选文件';
  const count = sum(available,b=>b.count);
  const desc = (isDup?`${num(available.length)} 组 · `:'')+num(count)+' 个文件';
  let notes = [`检查 ${num(meta.visited)} 个文件`,scan.elapsed?`耗时 ${scan.elapsed} 秒`:'用时不足 0.1 秒'];
  if (meta.skipped) notes.push(`跳过 ${num(meta.skipped)} 项`);
  return `<div class="summary result">
    <div class="size-stat"><small>${label}</small><b>${bytes(size)}</b></div>
    ${keep ? `<div class="size-stat protected"><small>${icon('lock',13)} 仅统计</small><b>${bytes(keep)}</b></div>` : ''}
    <div class="result-note"><strong>${desc}</strong><p>${notes.join(' · ')}</p></div>
    </div>${meta.truncated ? info(isDup && meta.group_count>300?
      '仅展示可节省空间最多的 300 组，请缩小扫描范围。':'已达到文件数量上限，结果不完整，请缩小扫描范围。','warn','caution'):''}`;
}
function ruleRow(b, live = true) {
  const protectedItem = b.risk === 'protected';
  const canOpen = live && b.detected;
  const attrs = `data-id="${esc(b.id)}"`;
  const shade = b.risk==='protected'?'large':b.id.endsWith('_logs')?'duplicates':
    ({cursor:'large',trae:'dev',claude_cache:'duplicates',windsurf:'dev',codex_cache:'large'})[b.id] ||
    ({'AI 工具':'ai','开发缓存':'dev','系统清理':'large','应用缓存':'duplicates'})[b.group];
  const age = protectedItem ? 0 : Math.max(b.age, state.settings.age);
  return `<div class="bucket-row ${live?'live':''} ${live&&!b.count?'dim':''}">
    ${live ? (protectedItem?`<span class="fixed-lock">${icon('lock',16)}</span>` :
      checkBox('pick',b.name,false,attrs+(b.count?'':' disabled'))):''}
    <${canOpen?'button':'div'} class="bucket-body" ${canOpen?`data-do="details" ${attrs}`:''}>
      <span class="tile ${shade}">${icon(catGlyph(b),19)}</span>
      <span class="bucket-about"><span class="row"><strong>${esc(b.name)}</strong>
        <small class="risk ${b.risk}">${risks[b.risk]}</small>${b.admin&&!state.admin?`<span class="admin-hint">${icon('shield',13)} 部分需提权</span>`:''}</span>
        <span class="desc">${esc(b.desc)}</span></span>
      ${live ? `<span class="amount"><b>${b.detected?bytes(b.size):'未检测到'}</b>
        <small>${b.skipped?`跳过 ${num(b.skipped)} 项`:b.detected?num(b.count)+' 个文件':''}</small></span>
        <span class="disclosure">${canOpen?icon('right',16):''}</span>` : `<span class="age">${age?'保留 '+age+' 天':'始终保留'}</span>`}
    </${canOpen?'button':'div'}></div>`;
}
function categories(scan) {
  const page = scan.kind;
  const filter = state.filters[page] || 'found';
  const populated = scan.buckets.filter(b=>b.count);
  const tabs = [['found','有内容'],['suggested','推荐'],['review','手动确认'],['protected','仅统计'],['all','全部规则']];
  const lists = {found:populated, all:scan.buckets};
  for (const risk of Object.keys(risks)) lists[risk] = populated.filter(b=>b.risk===risk);
  const visible = lists[filter].slice().sort((a,b)=>
    Number(b.risk!=='protected')-Number(a.risk!=='protected') || b.size-a.size);
  const hasProtected = scan.buckets.some(b=>b.risk==='protected');
  return `<div class="tabs">${tabs.filter(([k])=>k!=='protected'||hasProtected).map(([k,title])=>
    `<button data-do="filter" data-value="${k}" aria-pressed="${filter===k}">${title} <span>${lists[k].length}</span></button>`).join('')}</div>
    <div class="scroll panel rows">
    ${visible.length ? visible.map(b=>ruleRow(b)).join('') :
      empty('没有符合条件的项目',filter==='found'?'近期文件已保留，可在全部规则中查看扫描范围。':'换一个筛选条件看看。','check')}</div>`;
}

function footer(scan) {
  const mode = state.settings.delete_mode;
  const hasSuggested = scan.buckets.some(b=>b.risk==='suggested' && b.count);
  return `<footer>
    <div class="row selection-actions">
      ${hasSuggested ? button('recommend','仅选推荐','','text') :
        scan.kind==='duplicates' && scan.buckets.length ? button('newest','每组保留最新','','text'):''}
      ${button('clear','取消选择','','text subtle','disabled')}
    </div>
    <div class="push" id="selection"></div>
    ${button('prepare',labels[mode], 'trash',mode==='permanent'?'danger':'primary','disabled')}
  </footer>`;
}

function findBar(query,order,sort=true) {
  return `<div class="row find">
    <label class="search">${icon('search',16)}
      <input type="search" maxlength="512" value="${esc(query)}" placeholder="搜索文件名或路径" aria-label="搜索文件名或路径"></label>
    ${sort?selector('order',[['size','从大到小'],['small','从小到大'],['time','最近修改'],['name','文件名称']],order):''}
    ${button('pick-page','选择本页','','text')}</div>`;
}

function fileRows(data, id, duplicate=false) {
  if (!data.total) return empty('没有符合条件的文件','试试其他搜索词或调整扫描范围。','search');
  return data.items.map(file=>{
    const attr = `data-id="${esc(id)}" data-index="${file.index}"`;
    const name = file.name;
    const dir = file.path.slice(0,-name.length);
    return `<div class="file-row" ${attr}>
      ${checkBox('file',name,false,attr+` data-size="${file.size}"`)}
      <span class="tile ${duplicate?'duplicates':'large'}">${icon('file',18)}</span>
      <div class="file-data" title="${esc(file.path)}">
        <strong class="ellipsis">${esc(name)}${duplicate&&!file.index?' <small class="risk suggested">最新</small>':''}</strong>
        <p class="ellipsis">${esc(dir)}</p>
      </div>
      <div class="amount"><b>${bytes(file.size)}</b><small>${esc(when(file.mtime))}</small></div>
      ${iconButton('locate','在资源管理器中定位','folder',attr)}
    </div>`;
  }).join('');
}
function pager(data) {
  const step = 80;
  const n = data.items.length;
  if (!data.total) return '';
  return `<span>第 ${num(data.offset+1)}–${num(data.offset+n)} 项，共 ${num(data.total)} 项</span>
    ${iconButton('prev','上一页','left',data.offset?'':'disabled')}
    ${iconButton('next','下一页','right',data.offset+step<data.total?'':'disabled')}`;
}
function largeList() {
  return findBar(state.search,state.order)+
    '<div class="scroll panel rows" id="large-rows"></div><div class="pager" id="large-pages"></div>';
}
async function loadLarge() {
  const req = ++fileRequest;
  const list = $('#large-rows');
  if (!list) return;
  try {
    const data = await call('details',current().token,'large',state.offset,state.search,state.order);
    if (req !== fileRequest || !list.isConnected) return;
    list.innerHTML = fileRows(data,'large');
    list.scrollTop = 0;
    $('#large-pages').innerHTML = pager(data);
    syncSelection();
  } catch(err) { if (list.isConnected) list.innerHTML = empty(err.message,'','warn'); }
}
function duplicateList(scan) {
  return `<div class="group-head"><h2>相同内容</h2><span>展开一组可比较路径和时间</span></div>
    <div class="scroll panel rows">
    ${scan.buckets.map(b=>`<button class="dup-row" data-do="details" data-id="${b.id}">
      <span class="tile duplicates">${icon('duplicates',19)}</span>
      <span class="file-data"><strong class="ellipsis">${esc(b.name)}</strong>
        <span class="ellipsis desc">${num(b.count)} 份，每份 ${bytes(b.first.size)}</span></span>
      <span class="picked-count" data-picked="${b.id}"></span>
      <div class="amount"><b>${bytes(b.savings)}</b><small>重复占用</small></div>${icon('right',16)}</button>`).join('') ||
        empty('未找到重复文件','可降低大小阈值，或选择其他文件夹。','check')}</div>`;
}
function progressView() {
  const task = state.task;
  const cleaning = task.action === 'clean';
  return heading(pages[task.kind])+`<div class="progress-view panel">
    <div class="orbit"><div>${icon(task.kind==='bin'?'trash':task.kind,38)}</div></div>
    <h2 id="progress-label">正在准备</h2>
    <p id="progress-path" class="ellipsis"></p>
    <div class="progress-track"><div id="progress-value"></div></div>
    <div id="progress-meta"></div>
    ${task.kind==='bin'?'':button('stop',cleaning?'停止处理':'停止扫描','','plain')}
    <small>${cleaning?'停止后，已完成的操作不会撤销。':'本次扫描只读取文件信息，不会删除文件。'}</small>
    </div>`;
}
function paintProgress() {
  const task = state.task;
  if (!task || !$('#progress-label')) return;
  const p = task.progress || {};
  const cleaning = task.action==='clean';
  $('#progress-label').textContent = task.stopping?'正在停止…':(cleaning?'正在处理 · ':'正在扫描 · ')+(p.stage||'准备中');
  $('#progress-path').textContent = p.path || '';
  const bar = $('#progress-value');
  bar.classList.toggle('indeterminate',!p.total);
  bar.style.width = p.total ? Math.min(100,Math.max(1,(p.index/p.total)*100))+'%':'25%';
  const s = (p.total ? `${num(p.index)} / ${num(p.total)} · ` : '') +
    (cleaning ? `已处理 ${num(p.found)} 个文件` : `已检查 ${num(p.visited)} 个文件`);
  $('#progress-meta').textContent = s;
  if ($('[data-do="stop"]')) $('[data-do="stop"]').disabled = !!task.stopping;
}
