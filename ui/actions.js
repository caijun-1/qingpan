'use strict';

function showDialog(title, body, actions = '', style = '') {
  modalState = null;
  modalRequest++;
  dialog.className = style;
  dialog.innerHTML = `<div class="dialog-header"><h2 id="dialog-title">${esc(title)}</h2>
    ${iconButton('dismiss','关闭','close')}</div><div class="dialog-body">${body}</div>
    ${actions?`<div class="dialog-footer">${actions}</div>`:''}`;
  if (!dialog.open) dialog.showModal();
  $('[data-do="dismiss"]',dialog)?.focus({preventScroll:true});
}
dialog.addEventListener('close',()=>{modalState=null; modalRequest++;});
dialog.addEventListener('click', event=>{
  if (event.target !== dialog) return;
  const box = dialog.getBoundingClientRect();
  if (event.clientX<box.left || event.clientX>box.right || event.clientY<box.top || event.clientY>box.bottom) dialog.close();
});
function ask(title, message, action, label, danger = false, attrs='') {
  showDialog(title,`<p class="dialog-description">${esc(message)}</p>`,
    button('dismiss','取消')+button(action,label,'',danger?'danger':'primary',attrs));
}
function openDetails(id) {
  const b = bucket(id);
  if (!b) return;
  const locked = b.risk==='protected';
  const dup = state.page==='duplicates';
  const header = `<div class="detail-intro"><div class="row"><b>${bytes(b.size)} · ${num(b.count)} 个文件</b>
    ${locked?'<span class="risk protected">仅统计</span>':''}</div>
    ${dup?'':`<p>${esc(b.desc)}${b.age?' 已跳过最近 '+b.age+' 天修改的文件。':''}</p>`}</div>`;
  const body = header+(locked ? info('这些数据不会参与清理。你可以打开所在目录自行查看。','lock') :
    (dup?info('默认按修改时间从新到旧排列。勾选需要处理的副本，至少保留一份。','duplicates'):findBar('','size')))+
    '<div class="scroll detail-files" id="modal-files"></div><div class="pager" id="modal-pages"></div>';
  showDialog(b.name,body,(locked?'':`<span id="modal-count"></span>${b.count?button('pick-group',dup?'保留最新一份':'选中整项','','text','id="modal-select"'):''}`)+
    button('dismiss','完成','','primary'),'details');
  modalState = {id,locked,dup,query:'',offset:0,order:dup?'time':'size'};
  loadDetails();
}
async function loadDetails() {
  const req = ++modalRequest;
  if (!modalState) return;
  const {id,locked,dup,query,offset,order} = modalState;
  const list = $('#modal-files');
  try {
    const data = await call('details',current().token,id,offset,query,order);
    if (req !== modalRequest || !list.isConnected) return;
    const paths = data.roots.map((p,i)=>`<button class="root-row" data-do="locate" data-id="${esc(id)}" data-index="${i}" data-root="1">
      ${icon('folder')}<span>${esc(p)}</span>${icon('right',14)}</button>`).join('');
    const where = paths ? `<details class="locations" ${locked||!bucket(id).count?'open':''}>
        <summary>匹配目录 (${data.roots.length})</summary>${paths}</details>`:'';
    list.innerHTML = where+(locked?'':fileRows(data,id,dup));
    list.scrollTop = 0;
    $('#modal-pages').innerHTML = pager(data);
    syncSelection();
  } catch(err) { if (list.isConnected) list.innerHTML = empty(err.message,'','warn'); }
}
function openBin() {
  const bin = state.bin;
  showDialog('回收站',`<div class="bin-amount">${icon('trash',28)}
    <div><b>${bin.available?bytes(bin.size):'暂时不可用'}</b>
    <p>${bin.available?`当前用户 · ${num(bin.count)} 项`:'请在资源管理器中查看'}</p></div></div>
    <p class="dialog-description">这里包括你通过其他应用删除的文件。需要还原时，可在 Windows 回收站中操作。</p>`,
    button('open-bin','打开回收站','folder')+button('empty-bin','清空回收站','trash','danger',
      bin.available && bin.count && !state.task ? '':'disabled'));
}
async function prepare(bin=false) {
  if (state.task || state.launching) return;
  const plan = await call('prepare',bin?'bin':current().token,bin?{}:choicesPayload());
  const danger = plan.mode!=='recycle';
  const label = labels[plan.mode];
  const counts = `${num(plan.count)} ${bin?'项':'个文件'}，合计 ${bytes(plan.size)}`;
  const hint = bin?'会永久删除当前用户回收站中的全部文件，包括由其他软件移入的项目。':
    danger?'永久删除会跳过回收站，操作无法撤销。请先确认已备份重要文件。':
    '可以从 Windows 回收站还原。清空回收站后才会释放磁盘空间。';
  const review = plan.groups.some(g=>g.risk==='review');
  const rows = plan.groups.map(g=>`<div class="confirm-row">
    <span class="ellipsis" title="${esc(g.name)}">${esc(g.name)}</span>
    <span>${num(g.count)} 个</span><b>${bytes(g.size)}</b></div>`).join('');
  const expand = ['large','duplicates'].includes(plan.kind);
  const body = `<p class="confirm-total">${counts}</p>${rows && !expand?`<div class="confirm-list">${rows}</div>`:''}
    ${bin?'':`<details class="review-list" ${expand?'open':''} data-plan="${plan.id}">
      <summary>核对已选文件 (${num(plan.count)})</summary>
      <div id="review-files"></div><div id="review-pages" class="pager"></div></details>`}
    ${review && ['all','ai','dev','project'].includes(plan.kind)?
      info('含手动确认项。请先关闭相关应用，确认不再需要这些数据。','warn','caution'):''}
    ${info(hint,danger?'warn':'shield',danger?'danger-note':'')}
    ${danger?`<label class="ack"><input type="checkbox" data-do="ack">我知道这些文件无法从回收站还原</label>`:''}`;
  showDialog(bin?'确定清空回收站？':label+'？',body,button('dismiss','取消')+
    button('execute',label,danger?'trash':'check',danger?'danger':'primary',
      `data-plan="${esc(plan.id)}" data-mode="${plan.mode}" data-kind="${plan.kind}" ${danger?'disabled':''}`),
      expand?'file-confirm':'');
  const details = $('.review-list',dialog);
  if (details) {
    details.ontoggle = () => {
      if (details.open && details.isConnected && !$('#review-files').hasChildNodes()) loadReview(0).catch(fail);
    };
  }
}
async function loadReview(offset) {
  const box = $('.review-list', dialog);
  const data = await call('review',box.dataset.plan,offset);
  if (!box.isConnected || !dialog.open) return;
  const files = $('#review-files');
  files.innerHTML = data.items.map(f=>`<div><span>${esc(f.path)}</span><b>${bytes(f.size)}</b></div>`).join('');
  files.scrollTop = 0;
  const step = data.items.length;
  $('#review-pages').innerHTML = data.total<=80?'':`<span>${num(data.offset+1)}–${num(data.offset+step)} / ${num(data.total)}</span>
    ${iconButton('review-page','上一页','left',data.offset?`data-offset="${offset-80}"`:'disabled')}
    ${iconButton('review-page','下一页','right',data.offset+step<data.total?`data-offset="${offset+step}"`:'disabled')}`;
}
function receipt(r) {
  const reasons = {locked:'占用或权限不足',changed:'文件已更改或移走',keeper:'保留副本已变化',recycle:'Windows 未能移入回收站'};
  const skipped = Object.entries(r.reasons).filter(([,n])=>n).map(([k,n])=>reasons[k]+' '+num(n)+' 项').join('，');
  const body = `<p class="confirm-total">${labels[r.mode]} · ${num(r.removed)} 项 · ${bytes(r.size)}</p>
    ${r.details.length?`<div class="confirm-list">${r.details.map(g=>`<div class="confirm-row">
    <span>${esc(g.name)}</span><span>${num(g.count)} 个</span><b>${bytes(g.size)}</b></div>`).join('')}</div>`:''}
    ${r.failed?info('跳过 '+num(r.failed)+' 项。'+skipped,'warn','caution'):''}
    ${r.mode==='recycle'?info('文件仍占用空间。可在回收站中还原，或确认无误后再清空。','trash'):''}
    ${r.warning?info(r.warning,'warn','caution'):''}`;
  showDialog(r.cancelled?'已停止处理':r.failed?'处理完成，有项目被跳过':'处理完成',body,
    (r.mode==='recycle'?button('open-bin','打开回收站','folder'):'')+button('dismiss','完成','','primary'));
}

function invalidate() {
  state.scans = {};
  state.choices = {};
  state.filters = {};
}
function forget(page) {
  delete state.scans[page];
  delete state.choices[page];
  delete state.filters[page];
}
function changeDrive(root) {
  if (state.currentDrive!==root) {
    for (const k of ['large','duplicates']) if (!state.folders[k]) forget(k);
    state.currentDrive=root;
  }
}
function syncMachine(result) {
  state.drives = result.drives;
  state.bin = result.bin;
  if (!state.drives.some(d=>d.root===state.currentDrive)) state.currentDrive = state.drives[0]?.root || '';
  state.updated = now();
}
function scanJob() {
  const page = state.page;
  const folder = state.folders[page] || state.currentDrive;
  const minimum = page==='duplicates'?state.settings.duplicate_mb:state.settings.min_mb;
  return startJob('scan',page,()=>call('start_scan',page,folder,minimum,page==='ai'?state.tool:''));
}
async function startJob(action,kind,request) {
  if (state.task || state.launching) return toast('请等待当前任务结束',true);
  state.launching = true;
  let id;
  try {
    id = (await request()).id;
    if (!id) throw new Error('任务启动失败');
    if (dialog.open) dialog.close();
    state.task = {id,action,kind};
  } finally {
    state.launching = false;
  }
  render();
  let response;
  try {
    for (;;) {
      response = await call('status',id);
      if (!response.running) break;
      state.task.progress = response.progress;
      paintProgress();
      await new Promise(resolve=>setTimeout(resolve,180));
    }
  } catch(err) {
    if (action==='clean') invalidate();
    state.task = null;
    render();
    throw err;
  }
  state.task = null;
  if (response.cancelled) {
    render();
    return toast('已停止扫描，没有删除文件');
  }
  const r = response.result;
  if (action==='scan') {
    r.elapsed = response.elapsed;
    state.scans[kind] = r;
    state.choices[kind] = {};
    state.filters[kind] = 'found';
    if (state.settings.delete_mode==='recycle') {
      for (const b of r.buckets) if (b.count && b.risk==='suggested') {
        state.choices[kind][b.id] = {all:true,indices:new Set(),count:b.count,size:b.size};
      }
    }
    if (state.page===kind) {
      state.search = '';
      state.order = 'size';
      state.offset = 0;
    } else toast(pages[kind]+'扫描完成');
    render();
  } else {
    const elapsed = state.scans[kind]?.elapsed;
    if (r.scan) {
      invalidate();
      r.scan.elapsed = elapsed;
      state.scans[kind] = r.scan;
    }
    state.settings = r.settings;
    state.offset = 0;
    syncMachine(r);
    render();
    receipt(r);
  }
}
async function updatePreference(key,value) {
  const numeric = ['age','min_mb','duplicate_mb'].includes(key);
  const newValue = numeric ? Number(value) : value;
  if (newValue===state.settings[key]) return;
  const result = await call('settings','update',{[key]:newValue});
  state.settings = result.settings;
  if (key==='theme') {
    applyTheme();
    if (state.page!=='settings') return;
  }
  if (key==='age') invalidate();
  if (key==='min_mb') forget('large');
  if (key==='duplicate_mb') forget('duplicates');
  if (key==='delete_mode') state.choices = {};
  const scrollTop = $('.settings-scroll')?.scrollTop;
  render();
  if (scrollTop && $('.settings-scroll')) $('.settings-scroll').scrollTop = scrollTop;
}
async function choose(exclude) {
  const result = await call('choose_folder',exclude);
  if (result.cancelled) return;
  if (exclude) {
    state.settings = result.settings;
    invalidate();
    toast('该目录将在后续扫描中跳过');
  } else {
    state.folders[state.page] = result.folder;
    forget(state.page);
  }
  render();
}
async function locate(el) {
  if (!await call('reveal',current().token,el.dataset.id,+el.dataset.index,!!el.dataset.root))
    toast('位置已变化或无法打开',true);
}
function changePage(direction,modal) {
  const target = modal?modalState:state;
  target.offset = Math.max(0,target.offset + direction * 80);
  return modal?loadDetails():loadLarge();
}
async function dispatch(el) {
  const {do:action,page,id,index,value,key} = el.dataset;
  switch(action) {
    case 'nav':
      if (state.task?.kind==='bin') return;
      return go(page==='dev' && state.task?.kind==='project'?'project':page);
    case 'theme': return updatePreference('theme',document.documentElement.dataset.theme==='dark'?'light':'dark');
    case 'minimize': return call('minimize');
    case 'maximize':
      state.maximized = await call('toggle_maximize');
      return controls();
    case 'close':
      if (!await call('close')) toast('正在处理文件，请先停止任务',true);
      return;
    case 'refresh': {
      el.disabled = true;
      try {syncMachine(await call('refresh')); render(); toast('磁盘信息已刷新');}
      finally {el.disabled = false;}
      return;
    }
    case 'drive':
      if (state.task) return go(state.task.kind);
      changeDrive(state.drives[+index].root);
      delete state.folders.large;
      forget('large');
      go('large');
      return scanJob();
    case 'bin':
      syncMachine(await call('refresh'));
      render();
      return openBin();
    case 'open-bin':
      if (!await call('show_bin')) toast('请从桌面打开回收站',true);
      return;
    case 'empty-bin': return prepare(true);
    case 'full':
      go('all');
      return scanJob();
    case 'results': return go('all');
    case 'resume': return go(state.task.kind);
    case 'scan': return scanJob();
    case 'stop':
      if (state.task) {
        state.task.stopping = true;
        paintProgress();
        await call('cancel',state.task.id);
      }
      return;
    case 'filter':
      state.filters[state.page] = value;
      return render();
    case 'pick': pickAll(bucket(id), el.checked); return syncSelection();
    case 'file': return toggleFile(id,+index,+el.dataset.size,el.checked);
    case 'details': return openDetails(id);
    case 'locate': return locate(el);
    case 'pick-group': {
      const b = bucket(modalState.id);
      pickAll(b,state.page==='duplicates'?!selection()[b.id]:selection()[b.id]?.count!==b.count);
      return syncSelection();
    }
    case 'pick-page': {
      const files = $$('[data-do="file"]',el.closest('dialog')||$('#main'));
      const value = !files.every(x=>x.checked);
      for (const box of files) {
        if (box.checked !== value) toggleFile(box.dataset.id,+box.dataset.index,+box.dataset.size,value);
      }
      return;
    }
    case 'recommend': recommended(); return syncSelection();
    case 'newest':
      for (const b of current().buckets) pickAll(b,true);
      return syncSelection();
    case 'clear': state.choices[state.page]={}; return syncSelection();
    case 'next': case 'prev': return changePage(action==='next'?1:-1,!!el.closest('dialog'));
    case 'dismiss': return dialog.close();
    case 'review-page': return loadReview(+el.dataset.offset);
    case 'prepare': return prepare();
    case 'ack':
      $('[data-do="execute"]',dialog).disabled=!el.checked;
      return;
    case 'execute': {
      const {plan,kind,mode} = el.dataset;
      el.disabled = true;
      return startJob('clean',kind,()=>call('execute',plan,mode));
    }
    case 'choose': return choose(false);
    case 'exclude': return choose(true);
    case 'reset-folder':
      delete state.folders[state.page];
      forget(state.page);
      return render();
    case 'remove-exclusion':
      state.settings = (await call('settings','remove_exclusion',state.settings.excluded[+index])).settings;
      invalidate();
      return render();
    case 'pref':
      if (key==='delete_mode' && value==='permanent' && state.settings[key]!==value) {
        return ask('默认永久删除？','所有工具都将默认永久删除所选文件。每次执行时仍需核对，建议优先使用回收站。','allow-permanent','设为永久删除',true);
      }
      return updatePreference(key,value);
    case 'allow-permanent': dialog.close(); return updatePreference('delete_mode','permanent');
    case 'clear-history':
      return ask('清除本地记录？','将清除最近的清理记录并重置累计统计。磁盘文件和回收站不受影响。','reset-history','清除记录',true);
    case 'reset-history':
      state.settings = (await call('settings','clear_history',null)).settings;
      dialog.close();
      return render();
    case 'elevate':
      return ask('以管理员身份重启？','重启后当前扫描结果会清除。只有部分系统目录需要管理员权限。','run-admin','重启');
    case 'run-admin':
      dialog.close();
      if (!await call('elevate')) toast('已取消或无法取得管理员权限',true);
      return;
    case 'retry': return boot();
  }
}

function fail(err) {
  if (dialog.open) {
    const body = $('.dialog-body', dialog);
    $('.inline-error', body)?.remove();
    body.insertAdjacentHTML('afterbegin',info(err.message,'warn','inline-error danger-note'));
    body.scrollTop=0;
  } else toast(err.message,true);
}
document.addEventListener('click', e => {
  const el = e.target.closest('[data-do]');
  if (el && !el.disabled) dispatch(el).catch(fail);
});
document.addEventListener('dblclick', e => {
  if (e.target.closest('#drag')) dispatch($('[data-do="maximize"]')).catch(fail);
  const row = e.target.closest('.file-row');
  if (row && !e.target.closest('button,input')) locate(row).catch(fail);
});
document.addEventListener('change', e=>{
  const el = e.target;
  const key = el.dataset.select;
  if (!key) return;
  if (key==='tool') {
    state.tool = el.value;
    forget('ai');
    render();
  } else if (key==='root') {
    if (el.value === state.folders[state.page]) return;
    changeDrive(el.value);
    delete state.folders[state.page];
    forget(state.page);
    render();
  } else if (key==='order') {
    const modal = !!el.closest('dialog');
    const target = modal?modalState:state;
    target.order = el.value;
    target.offset = 0;
    if (modal) loadDetails(); else loadLarge();
  } else updatePreference(key,el.value).catch(err=>{render();fail(err);});
});
document.addEventListener('input', e=>{
  if (e.target.type!=='search') return;
  const modal = !!e.target.closest('dialog');
  const target = modal?modalState:state;
  target[modal?'query':'search'] = e.target.value;
  target.offset = 0;
  clearTimeout(queryTimer);
  queryTimer = setTimeout(()=>modal?loadDetails():loadLarge(),150);
});
for (const event of ['dragover','drop']) document.addEventListener(event,e=>e.preventDefault());

let initialized = false;
async function boot() {
  if (initialized) return;
  initialized = true;
  try {
    const b = await call('boot');
    Object.assign(state,b);
    syncMachine(b);
    applyTheme();
    render();
  } catch(err) {
    initialized = false;
    $('#main').innerHTML = empty('无法读取磁盘信息',err.message,'warn',button('retry','重试','refresh'));
  }
}
controls();
if (window.pywebview?.api?.boot) boot();
else window.addEventListener('pywebviewready',boot,{once:true});
