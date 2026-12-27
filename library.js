'use strict';
// The local service owns saved threads. Drafts, private threads and pending files stay in RAM.
const lib={sessions:[],notes:[],prefs:{theme:'system'},page:'',filter:'all',term:'',project:'',ok:false};
const drafts=new Map(),colorQuery=matchMedia('(prefers-color-scheme: dark)');
const names={preference:'个人偏好',project:'项目',event:'重要事件',note:'其他'};
const marks={preference:'heart',project:'layers',event:'clock',note:'file'};
const origins={auto:'自动提取',explicit:'对话指定',manual:'手动保存',import:'文件导入',insight:'已确认洞察'};
const pages={memories:'记忆管理',settings:'设置',searchChats:'搜索会话'};
const sheet=$('sheet'),pane=$('pageBody'),menuBox=$('actionMenu');
let toastID=0,searchID=0,menuAnchor=null,libraryBusy=false;
const fmtDate=ms=>new Date(ms).toLocaleDateString('zh-CN',{month:'short',day:'numeric'});
const fullDate=ms=>new Date(ms).toLocaleString('zh-CN',{year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'});
const waitMS=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const allProjects=()=>[...new Set([...lib.sessions,...lib.notes].map(m=>m.project).filter(Boolean))].sort();
function toast(msg,warn=false){
  clearTimeout(toastID);$('toast').textContent=msg;$('toast').classList.toggle('error',warn);$('toast').hidden=false;
  toastID=setTimeout(()=>$('toast').hidden=true,warn?5200:2500)
}
async function api(op,fields={},signal){return (await post('/library',{op,...fields},signal)).json()}
function safe(fn){return async(...args)=>{try{return await fn(...args)}catch(e){
  if(sheet.open&&$('sheetError')){$('sheetError').textContent=e.message;$('sheetError').hidden=false}
  else toast(e.message,true)
}}}
function itemButton(text,ico,click,cls){
  const b=button(text,ico,safe(click),cls);b.type='button';return b
}
function glyph(symbol,label,fn,cls=''){
  const b=itemButton('',symbol,fn,cls);b.title=label;b.setAttribute('aria-label',label);return b
}
function theme(){
  document.body.classList.toggle('dark',lib.prefs.theme==='dark'||(lib.prefs.theme==='system'&&colorQuery.matches))
}
colorQuery.addEventListener('change',theme);
function install(v){
  for(const k of ['sessions','notes','prefs'])if(v[k])lib[k]=v[k];
  lib.ok=true;theme();nav()
}
async function change(op,fields={}){
  if(libraryBusy)throw Error('操作正在保存，请稍候。');
  libraryBusy=true;
  try{const v=await api(op,fields);install(v);return v}finally{libraryBusy=false}
}
function toggleNav(show){
  $('nav').classList.toggle('open',show);$('veil').hidden=!show;hidePanel();closeMenu()
}
$('menu').onclick=$('libMenu').onclick=()=>toggleNav(!$('nav').classList.contains('open'));
$('veil').onclick=()=>toggleNav(false);
matchMedia('(max-width:790px)').addEventListener('change',()=>toggleNav(false));
function saveState(){
  $('auto').textContent=cur.temporary?'临时对话 · 不保存，不读取记忆':
    !lib.ok?'本地记录未连接':cur.failed?'未确认保存，请重新打开会话':
    busy?'正在处理…':(cur.rev?'已保存到本机':'发送后自动保存')+' · 80% 自动压缩';
  $('auto').classList.toggle('private',!!(cur.temporary||cur.failed));
  $('scope').hidden=cur.temporary;
  $('chatActions').hidden=!cur.rev;
  $('scope').querySelector('span').textContent=cur.project||'通用';
  $('scope').classList.toggle('tint',!!cur.project);
  $('scope').title=cur.project?'当前项目 · '+cur.project+'，可参考通用和本项目的记忆':'当前会话仅使用通用记忆。点击选择项目';
  $('headTitle').textContent=cur.temporary?'临时对话':cur.title||'小千 4B';
  $('headTitle').title=$('headTitle').textContent;
  $('q').placeholder=cur.temporary?'临时消息不会保存…':'问问小千，或粘贴截图…';
  $('add').disabled=busy||loading||!lib.ok;
}
function nav(){
  for(const key of Object.keys(pages))$(key).classList.toggle('selected',lib.page===key);
  $('temporary').classList.toggle('selected',!lib.page&&cur.temporary);
  const list=$('list'),old=list.scrollTop;list.replaceChildren();
  const today=new Date();today.setHours(0,0,0,0);
  let group='';
  for(const m of lib.sessions){
    const days=Math.ceil((today-m.updated)/86400000);
    const g=days<=0?'今天':days===1?'昨天':days<=7?'近七天':days<=30?'近一个月':'更早';
    if(g!==group){list.append(node('div','label',g));group=g}
    const wrap=node('div','sideRow'+(!lib.page&&m.id===cur.id?' active':''));
    const b=itemButton(m.title,m.project?'folder':'msg',()=>openThread(m.id),'sideTitle');
    b.title=(m.project?m.project+' · ':'')+m.title+'\n'+fullDate(m.updated);
    if(!lib.page&&m.id===cur.id)b.setAttribute('aria-current','page');
    const dots=glyph('more','会话操作 · '+m.title,e=>threadMenu(e.currentTarget,m),'sideDots');
    wrap.append(b,dots);list.append(wrap)
  }
  if(!lib.sessions.length&&lib.ok)list.append(node('div','label','历史会话'),node('p','sideEmpty','发送消息后，会话会显示在这里。'));
  list.scrollTop=old;saveState()
}
function commitMeta(meta){
  Object.assign(cur,meta,{failed:false});
  lib.sessions=[meta,...lib.sessions.filter(s=>s.id!==meta.id)];nav();$('list').scrollTop=0
}
function keepDraft(){
  if(cur.temporary||!cur.rev)return;
  if(q.value||cur.attachments.length)drafts.set(cur.id,{draft:q.value,attachments:cur.attachments});
  else drafts.delete(cur.id)
}
function chatView(){
  lib.page='';$('chatPane').hidden=false;$('library').hidden=true;pane.replaceChildren();
  toggleNav(false);hidePanel();nav()
}
function choose(c,pos=null){
  cur=Object.assign(empty(),c,drafts.get(c.id)||{});
  chatView();hideMemory();q.value=cur.draft;layout();
  if(cur.limit)$('limit').value=String(cur.limit);
  const mode=$('mode');
  if('plain' in cur)mode.value=cur.plain?'off':cur.variant==='v07'&&mode.querySelector('[value="v07"]')?'v07':'classic';
  userScrolled=false;draw();notice(cur.notice,cur.warn);update();
  $('ratio').textContent='—';$('number').textContent='';$('latest').hidden=true;
  if(pos!==null&&feed.children[pos]){
    const line=feed.children[pos];line.classList.add('foundRow');
    if(line.querySelector('details'))line.querySelector('details').open=true;
    line.scrollIntoView({block:'center'});setTimeout(()=>line.classList.remove('foundRow'),3300)
  }else follow();
  q.focus({preventScroll:true});estimate(0)
}
function mayLeave(){
  return !(cur.temporary&&(cur.rows.length||q.value||cur.attachments.length))||confirm('离开临时对话后，里面的内容会消失。确定离开吗？')
}
function newThread(temporary=false,project=''){
  if(busy||loading||(!temporary&&!lib.ok)||!mayLeave())return;
  keepDraft();choose({...empty(),temporary,project});
  if(temporary)notice('本次内容只保留在这个页面，不会读取或写入长期记忆。')
}
async function openThread(id,pos=null,keepPage=false){
  if(busy||loading||!mayLeave())return;
  loading=true;update();keepDraft();
  try{
    const v=await api('open',{id});
    if(sheet.open)sheet.close();
    if(!keepPage)choose(v.chat,pos);
    const i=lib.sessions.findIndex(m=>m.id===id);
    if(i>=0)Object.assign(lib.sessions[i],{title:v.chat.title,rev:v.chat.rev,updated:v.chat.updated});
    if(v.busy)watchReload(id,v.chat.rev)
  }finally{loading=false;update();estimate(0);nav()}
}
async function syncThread(id,revision){
  const v=await api('open',{id,activate:false});
  if(v.busy){watchReload(id,revision);return}
  if(cur.id!==id||cur.rev!==revision||busy||loading||lib.page||v.chat.rev===revision)return;
  keepDraft();choose(v.chat);install(await api('list'));
  notice('已同步这段会话在本机保存的最新进度。')
}
let watchSeq=0;
async function watchReload(id,revision){
  // A reload during generation can arrive before the first request has disconnected.
  const ticket=++watchSeq;
  for(let n=0;n<150;n++){
    await waitMS(800);
    if(ticket!==watchSeq||cur.id!==id||busy||loading||lib.page||cur.rev!==revision)return;
    try{
      const v=await api('open',{id,activate:false});
      if(v.busy)continue;
      if(ticket===watchSeq&&cur.id===id&&!busy&&!loading&&!lib.page&&cur.rev===revision&&v.chat.rev!==revision){
        keepDraft();choose(v.chat);install(await api('list'))
      }
      break
    }catch{break}
  }
}
async function recoverTurn(ref,stopped){
  try{
    let v;
    for(let i=0;i<45;i++){
      v=await api('list');if(!v.busy)break;
      await waitMS(200)
    }
    install(v);
    const m=v.sessions.find(s=>s.id===ref.id);
    if(!m||m.rev===ref.rev)return;
    const {chat}=await api('open',{id:m.id,activate:false});
    const tail=chat.rows.findLast(r=>r.role==='assistant');
    if(!tail?.text&&stopped){q.value='';layout();cur.attachments=[]}
    Object.assign(cur,chat,{failed:false});
    notice(tail?.stopped?'上次生成中断，已保存进度。可点「继续生成」。':'已载入本机保存的进度。');
    if(v.busy)watchReload(ref.id,chat.rev)
  }catch{
    cur.failed=true;notice('暂时无法确认保存状态，请保留本页，检查本地服务。',true)
  }
}
$('add').onclick=()=>newThread();
$('temporary').onclick=()=>{if(cur.temporary){chatView();q.focus()}else newThread(true)};
$('returnChat').onclick=()=>{chatView();userScrolled=false;follow();estimate(0);q.focus()};
function closeMenu(){
  menuBox.hidden=true;menuBox.replaceChildren();menuAnchor=null
}
function menu(anchor,entries){
  if(menuAnchor===anchor){closeMenu();return}
  const r=anchor.getBoundingClientRect();closeMenu();menuAnchor=anchor;
  for(const [text,id,action,style] of entries){
    const b=itemButton(text,id,async()=>{closeMenu();await action()},style||'');
    menuBox.append(b)
  }
  menuBox.hidden=false;
  menuBox.style.left=Math.max(8,Math.min(innerWidth-menuBox.offsetWidth-9,r.right-menuBox.offsetWidth+12))+'px';
  const y=r.bottom+6;
  menuBox.style.top=Math.max(6,y+menuBox.offsetHeight>innerHeight-7?r.top-menuBox.offsetHeight-6:y)+'px';
  menuBox.firstChild.focus({preventScroll:true})
}
document.addEventListener('pointerdown',e=>{if(!menuBox.hidden&&!menuBox.contains(e.target)&&!menuAnchor?.contains(e.target))closeMenu()});
document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&!sheet.open&&!$('preview').open){if(!menuBox.hidden){const a=menuAnchor;closeMenu();a?.focus()}else toggleNav(false)}
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&!sheet.open&&!busy&&!loading){e.preventDefault();$('searchChats').click()}
});
for(const el of [$('list'),$('libraryScroll'),scrollArea])el.addEventListener('scroll',closeMenu);
window.addEventListener('resize',closeMenu);
function dialog(title,ok,run,destructive=false){
  closeMenu();sheet.replaceChildren();
  const h=node('div','dialogTitle');h.append(node('h2','',title),glyph('x','关闭',()=>sheet.close()));
  h.firstChild.id='sheetTitle';
  const form=node('form','sheetForm'),content=node('div','fields');
  const error=node('small','error');error.id='sheetError';error.hidden=true;
  const foot=node('div','dialogActions');
  const accept=button(ok,null,null,destructive?'dangerFill':'primary');accept.type='submit';
  foot.append(itemButton('取消',null,()=>sheet.close()),accept);
  form.onsubmit=safe(async e=>{
    e.preventDefault();if(accept.disabled)return;accept.disabled=true;
    try{await run();sheet.close()}finally{accept.disabled=false}
  });
  form.append(content,error,foot);sheet.append(h,form);if(!sheet.open)sheet.showModal();
  return content
}
function confirmAction(title,body,ok,run,danger=true){
  const fields=dialog(title,ok,run,danger);fields.append(node('p','explain',body))
}
function inputFor(label,initial='',max=80,placeholder='',multi=false){
  const wrap=node('label','field'),el=node(multi?'textarea':'input','input');
  el.value=initial;el.maxLength=max;el.placeholder=placeholder;
  el.autocomplete='off';el.spellcheck=false;wrap.append(node('span','',label),el);
  return [wrap,el]
}
function projectField(name=''){
  const [wrap,input]=inputFor('所属项目',name,48,'留空为通用，或输入项目名称');
  const list=node('datalist');list.id='projectOptions';
  for(const p of allProjects())list.append(new Option(p,p));
  input.setAttribute('list',list.id);wrap.append(list);
  return [wrap,input]
}
function pickProject(){
  const [field,input]=projectField(cur.project);
  const box=dialog('项目记忆范围',cur.rev?'新建项目对话':'确定',()=>{
    const project=input.value.trim();
    if(cur.rev)newThread(false,project);
    else{cur.project=project;nav();estimate(0)}
  });
  box.append(field,node('small','',cur.rev?'已保存的会话保持原项目。可在这里选择项目，开始另一段对话。':'同名项目可共享项目记忆。其他项目看不到这些记录。通用记忆可跨项目使用。'));
  input.focus()
}
$('scope').onclick=pickProject;
function threadMenu(anchor,m){
  if(busy||loading)return;
  const entries=[
    ['重命名','edit',()=>{
      const [label,input]=inputFor('会话标题',m.title,72);input.required=true;
      dialog('重命名会话','保存',async()=>{
        const v=await change('rename',{id:m.id,rev:m.rev,title:input.value});
        if(cur.id===m.id)commitMeta(v.sessions.find(x=>x.id===m.id));
        if(lib.page==='searchChats')searchResults()
      }).append(label);input.focus();input.select()
    }],
    ['删除会话','trash',()=>confirmAction('删除这段会话？','将删除「'+m.title+'」的消息、摘要和附件预览。单独保存的长期记忆会保留。此操作无法撤销。','删除',async()=>{
      await change('delete',{id:m.id,rev:m.rev});drafts.delete(m.id);
      if(cur.id===m.id){if(lib.sessions.length)await openThread(lib.sessions[0].id);else choose(empty())}
      else if(lib.page==='searchChats')searchResults();
      else if(lib.page==='memories')renderNotes();
      toast('会话已删除')
    }),'danger']
  ];
  if(m.project)entries.splice(1,0,['同项目新对话','folder',()=>newThread(false,m.project)]);
  menu(anchor,entries)
}
$('chatActions').onclick=e=>threadMenu(e.currentTarget,cur);
async function page(name){
  if(busy||loading||libraryBusy)return;
  closeMenu();toggleNav(false);hidePanel();
  const v=await api('list');
  if(busy||loading)return;
  install(v);lib.page=name;$('chatPane').hidden=true;$('library').hidden=false;
  $('pageTitle').textContent=pages[name];$('pageTitle').focus();pane.replaceChildren();
  $('libraryScroll').scrollTop=0;nav();
  if(name==='settings')settingsPage();
  else if(name==='searchChats')searchPage();
  else {lib.term='';lib.filter='all';lib.project='';memoryPage()}
}
for(const name of Object.keys(pages))$(name).onclick=safe(()=>page(name));
function searchField(label,fn){
  const labelEl=node('label','searchField'),input=node('input');
  input.type='search';input.placeholder=label;input.setAttribute('aria-label',label);
  input.autocomplete='off';input.oninput=()=>fn(input.value);
  labelEl.append(icon('search'),input);return labelEl
}
function stateBox(mark,title,subtitle){
  const div=node('div','stateBox');
  div.append(icon(mark),node('b','',title),node('p','',subtitle));return div
}
function searchPage(){
  const shell=searchField('搜索标题、消息、项目或附件名',searchResults);
  shell.id='threadSearch';const results=node('div','results');results.id='threadResults';
  pane.append(shell,results);shell.lastChild.focus();searchResults('')
}
let searchTimer,controller;
function searchResults(value){
  const term=(value??$('threadSearch')?.lastChild.value??'').trim();
  const seq=++searchID;clearTimeout(searchTimer);controller?.abort();
  searchTimer=setTimeout(async()=>{
    const results=$('threadResults');if(!results)return;
    controller=new AbortController();
    try{
      const hits=term?(await api('search',{text:term},controller.signal)).results:lib.sessions;
      if(seq!==searchID||!results.isConnected)return;
      results.replaceChildren();
      if(!hits.length){
        results.append(stateBox('search',term?'没找到匹配的会话':'还没有会话',term?'换个关键词试试。':'普通对话会自动保存在本机。'));return
      }
      results.append(node('small','searchCount',term?'匹配的会话 · '+hits.length+(hits.length===100?'（最多显示 100 条）':''):'最近的会话 · '+hits.length));
      for(const m of hits){
        const b=itemButton('',m.project?'folder':'msg',()=>openThread(m.id,m.pos??null),'result');
        const text=node('div','resultText');text.append(node('b','',m.title));
        if(m.snippet||m.project)text.append(node('small','',(m.project?'「'+m.project+'」 ':'')+(m.snippet||'')));
        b.append(text,node('small','',fmtDate(m.updated)));results.append(b)
      }
    }catch(e){if(e.name!=='AbortError')toast(e.message,true)}
  },term?180:0)
}
function switchRow(id,mark,label,description=''){
  const row=node('div','switchRow');row.append(icon(mark));
  const text=node('div','switchText');text.append(node('b','',label));if(description)text.append(node('small','',description));
  const sw=node('button','switch');sw.id='pref-'+id;sw.type='button';sw.setAttribute('role','switch');sw.setAttribute('aria-label',label);
  sw.setAttribute('aria-checked',String(lib.prefs[id]));
  sw.onclick=safe(async()=>{
    const val=!lib.prefs[id];sw.disabled=true;
    try{
      await change('prefs',{key:id,value:val});sw.setAttribute('aria-checked',String(val));
      if(lib.page==='memories')renderNotes();
      if($('pref-learn'))$('pref-learn').disabled=!lib.prefs.auto;
      if($('pref-history'))$('pref-history').disabled=!lib.prefs.recall;
      if($('pref-semantic'))$('pref-semantic').disabled=!lib.prefs.recall;
      syncSwitches();
      if(id==='auto')toast(val?'已开启自动记忆':'自动提取已关闭，仍可手动记住')
    }finally{sw.disabled=false}
  });
  if(id==='learn')sw.disabled=!lib.prefs.auto;
  if(id==='history'||id==='semantic')sw.disabled=!lib.prefs.recall;
  row.append(text,sw);return row
}
function memoryPage(){
  const nav=node('div','layerNav');nav.id='layerNav';
  for(const [key,label,ico] of [['notes','长期记忆','layers'],['recent','近期会话','clock'],['insights','用户洞察','brain']]){
    const btn=itemButton(label,ico,()=>layerView(key));
    btn.dataset.layer=key;btn.setAttribute('aria-pressed',String(key==='notes'));nav.append(btn)
  }
  const other=node('div','archiveView');other.id='archiveView';other.hidden=true;
  lib.scope=cur.project||'';
  const auto=switchRow('auto','brain','自动记忆');
  auto.classList.add('autoCard');
  const search=searchField('搜索记忆',v=>{lib.term=v;renderNotes()});
  const controls=node('div','memTools');
  const add=itemButton('新增','plus',()=>editMemory(),'primary');add.id='addMemory';
  controls.append(search,add);
  const tabs=node('div','tabs');tabs.id='tabs';
  for(const [id,name] of Object.entries({all:'全部',core:'核心',...names})){
    const b=itemButton(name,null,()=>{lib.filter=id;renderNotes()});
    b.dataset.kind=id;tabs.append(b)
  }
  const results=node('div','notes');results.id='notes';
  const help=node('div','memoryHelp');help.append(icon('lock'),node('span','','仅保存在本机。可以在对话中说「记住，我喜欢简短回答」。'));
  const scope=node('div','scopeInfo');scope.id='scopeInfo';
  const rules=node('details','ruleHelp');
  rules.append(node('summary','','小千怎么决定要不要记住？'),
    node('p','','自动记忆按本地句式识别你发出的短句，例如「小千，我喜欢简短的回答」「我的生日是六月一日」。项目事实只在已选择项目的会话中自动保存。'),
    node('p','','开启 AI 记忆判断和偏好学习后，小千还会检查部分未匹配的个人陈述。明确的长期习惯可自动记住，其他建议需确认。点回复下方的记忆详情可核对来源。'),
    node('p','','一次性任务、普通问句、假设、附件正文和小千的回答不会自动变成长期记忆。你可以点消息下的「存为记忆」自行选择内容。'),
    node('p','','想核对以前的请求，可以问「我之前有没有让你……」，或发送「/查历史 关键词」。只在同一范围内检索已保存的用户消息，临时对话不会参与。'));
  const main=node('div');main.id='longTerm';
  main.append(auto,scope,controls,tabs,results,help,rules);
  pane.append(nav,main,other);renderNotes()
}
function syncSwitches(){
  const p=lib.prefs;
  if($('pref-recent'))$('pref-recent').disabled=!p.recall||!p.history;
  if($('pref-insights'))$('pref-insights').disabled=!p.recall||!p.history||!p.auto||!p.learn
}
let layerSeq=0;
async function layerView(key,refresh=false){
  const target=$('archiveView'),seq=++layerSeq;
  if(!target)return;
  for(const b of $('layerNav').children)b.setAttribute('aria-pressed',String(b.dataset.layer===key));
  $('longTerm').hidden=key!=='notes';target.hidden=key==='notes';
  if(target.hidden)return;
  const insight=key==='insights',p=lib.prefs;
  const disabled=!p.recall||!p.history||(insight?(!p.insights||!p.auto||!p.learn):!p.recent);
  if(disabled||cur.temporary){
    target.replaceChildren(stateBox('lock',cur.temporary?'当前为临时对话':'此功能已暂停',cur.temporary?'请返回普通会话再查看。':insight?'请在设置中开启跨会话记忆、历史消息检索、自动记忆、偏好学习和用户洞察。':'请在设置中开启跨会话记忆、历史消息检索和近期会话。'));
    return
  }
  const top=node('div','layerTop');
  const select=node('select','input');select.setAttribute('aria-label','会话范围');
  select.append(new Option('通用会话',''));
  for(const project of allProjects())select.append(new Option(project,project));
  select.value=lib.scope;
  select.onchange=safe(()=>{lib.scope=select.value;return layerView(key)});
  const run=itemButton(refresh?'整理中…':insight?'立即分析':'更新摘要',insight?'brain':'layers',()=>layerView(key,true),'primary');
  run.disabled=refresh;select.disabled=refresh;
  top.append(select,run);
  const detail=node('p','layerExplain',insight?'从近 90 天内多个会话反复出现的主题整理候选。置信度只反映证据次数和日期。确认前不会用于回答。':'按时间显示最近 15 个有可用摘录的会话。摘要只采用你的消息，点标题回到原会话。');
  const status=node('div','layerStatus',refresh?'正在本机整理，请稍候…':'正在读取…');status.setAttribute('role','status');
  const list=node('div','archiveList');
  target.replaceChildren(top,detail,status,list);
  let data;
  try{data=await api(refresh?'refreshLayers':'layers',{project:lib.scope})}
  catch(e){status.textContent=e.message;return}
  finally{select.disabled=false;run.disabled=false;run.querySelector('span').textContent=insight?'立即分析':'更新摘要'}
  if(seq!==layerSeq||!target.isConnected)return;
  status.textContent=data.issue||(insight?(data.last?'上次分析 '+fullDate(data.last*1000)+' · ':'')+'每 7 天在运行空闲时分析':'已整理 '+data.ready+' 个会话 · '+data.passages+' 条消息')+(data.pending?' · 全部范围尚有 '+data.pending+' 个会话待整理':'');
  if(!data[key].length)list.append(stateBox(insight?'brain':'clock',insight?'暂时没有待确认的洞察':'还没有会话摘要',insight?'同一范围至少需要两个会话涉及同一主题。':'带附件、敏感信息和要求不记录的消息会跳过。'));
  for(const m of data[key]){
    const card=node('article','archiveCard');list.append(card);
    if(!insight){
      const open=itemButton(m.title,'msg',()=>openThread(m.id,m.pos),'archiveOpen');open.title='回到原消息';
      card.append(node('small','',fullDate(m.updated)),open);
      const parts=m.text.split(' · ').filter(s=>s!==m.title&&s!==m.todo);
      if(parts.length)card.append(node('p','',parts.join(' · ')));
      if(m.todo)card.append(node('div','taskHint',m.todo===m.title?'包含计划或待办线索':'计划线索 · '+m.todo));
      continue
    }
    const heading=node('div','insightHeading');
    heading.append(node('strong','',m.topic),node('span','rankTag','置信度 '+m.confidence));
    const refs=node('details','evidence');
    const begin=fmtDate(m.first*1000),end=fmtDate(m.last*1000);
    refs.append(node('summary','',m.count+' 个会话 · '+begin+(begin===end?'':' 至 '+end)+' · 查看依据'));
    for(const src of m.sources){
      const origin=lib.sessions.find(x=>x.id===src.id);
      if(origin)refs.append(itemButton(origin.title,'msg',()=>openThread(src.id,src.pos),'findSource'))
    }
    const actions=node('div','insightActions');
    actions.append(itemButton('确认或修改','check',()=>editMemory(null,{text:m.text,kind:'note',project:m.project,source:m.sources[0].id,pos:m.sources[0].pos,insight:m.id}),'tint'),
      itemButton('忽略此主题',null,()=>confirmAction('忽略这个主题？','此范围将不再建议该主题。历史消息保留。','忽略',async()=>{
        await change('dismissInsight',{project:m.project,insight:m.id});await layerView(key)
      },false)));
    card.append(heading,node('p','',m.text),refs,actions)
  }
  if(!insight)target.append(itemButton('搜索全部会话','search',()=>page('searchChats'),'smallLink'))
}
function renderNotes(){
  const out=$('notes'),tabs=$('tabs');if(!out||!tabs)return;
  const scope=$('scopeInfo'),unavailable=lib.notes.filter(m=>m.project&&m.project!==cur.project).length;
  const privacy=!lib.prefs.recall||cur.temporary;
  scope.classList.toggle('attention',privacy||!!unavailable);
  scope.textContent=cur.temporary?'当前为临时对话，不读取或写入记忆。':
    !lib.prefs.recall?'跨会话记忆已关闭。可在「设置」里开启引用。':
    (cur.project?'当前项目「'+cur.project+'」可参考通用和本项目记忆。':'当前对话只参考通用记忆。')+
    (unavailable?'另有 '+unavailable+' 条仅限其他项目。固定不会改变使用范围。':'');
  for(const b of tabs.querySelectorAll('button'))b.setAttribute('aria-pressed',String(b.dataset.kind===lib.filter));
  const term=lib.term.trim().toLowerCase();
  const visible=lib.notes.filter(m=>(lib.filter==='all'||m.kind===lib.filter||(lib.filter==='core'&&m.core))&&
    (!lib.project||lib.project===m.project)&&(m.text+' '+m.project+' '+names[m.kind]).toLowerCase().includes(term));
  out.replaceChildren();
  const projects=[...new Set(lib.notes.map(m=>m.project).filter(Boolean))];
  if(lib.project&&!projects.includes(lib.project)){lib.project='';return renderNotes()}
  if(projects.length){
    const filter=node('div','scopeFilter'),sel=node('select');sel.setAttribute('aria-label','按项目筛选');
    sel.append(new Option('全部项目范围',''));for(const p of projects)sel.append(new Option(p,p));sel.value=lib.project;
    sel.onchange=()=>{lib.project=sel.value;renderNotes()};filter.append(sel,node('small','',visible.length+' 条记忆'));out.append(filter)
  }else if(lib.project){lib.project='';return renderNotes()}
  if(!visible.length){
    out.append(lib.notes.length?stateBox('search','这里没有匹配的记忆','可以切换分类或修改搜索内容。'):
      stateBox('layers','还没有记忆','点「新增」写下第一条偏好，或在聊天里告诉小千要记住什么。'));return
  }
  for(const m of visible){
    const row=node('div','memoryRow');row.dataset.id=m.id;
    const open=itemButton('',marks[m.kind],()=>editMemory(m),'noteOpen');
    const text=node('div','memoryText');text.append(node('span','',m.text));
    const info=[names[m.kind],m.project?'仅「'+m.project+'」项目':'通用',origins[m.origin],fmtDate(m.updated*1000)];
    text.append(node('small','',info.join(' · ')));open.append(text);row.append(open);
    if(!privacy&&m.project&&m.project!==cur.project)row.append(node('span','unavailable','当前不可用'));
    if(m.core)row.append(node('span','rankTag','核心'));
    if(m.pinned){const pin=icon('pin');pin.classList.add('pinned');row.append(pin)}
    row.append(glyph('more','记忆操作 · '+m.text,e=>noteMenu(e.currentTarget,m),'noteMore'));out.append(row)
  }
}
function sourceFor(m){return m?.source&&lib.sessions.find(s=>s.id===m.source)}
function noteMenu(anchor,m){
  const actions=[
    ['编辑','edit',()=>editMemory(m)],
    [m.core?'取消核心和固定':m.pinned?'取消固定':'固定记忆','pin',async()=>{await change('pin',{id:m.id,rev:m.rev});renderNotes();toast(m.pinned?'已取消固定':'已固定，不会自动遗忘')}],
    ['修改历史','clock',()=>noteVersions(m)]
  ];
  if(sourceFor(m))actions.push(['查看来源','msg',()=>openThread(m.source,m.pos)]);
  if(m.project)actions.push(['在此项目新建对话','folder',()=>newThread(false,m.project)]);
  actions.push(['删除记忆','trash',()=>confirmAction('删除这条记忆？','小千不再从长期记忆中引用它。原会话的文字和摘要仍会保留。','删除',async()=>{
    await change('remove',{id:m.id,rev:m.rev});renderNotes();hideMemory();toast('已删除记忆')
  }),'danger']);
  menu(anchor,actions)
}
async function noteVersions(m){
  const v=await api('versions',{id:m.id});
  const box=dialog('修改历史','完成',()=>{});
  sheet.querySelector('.dialogActions button:first-child').hidden=true;
  box.append(node('small','',v.items.length?'保留最近 5 次修改前的版本。恢复时将一并恢复使用范围和等级。':'暂无可恢复的版本。'));
  for(const ver of v.items){
    const row=node('section','archiveCard');
    row.append(node('small','',fullDate(ver.updated*1000)+' · '+(ver.project||'通用')+' · '+(ver.core?'核心':ver.pinned?'固定':'普通')),
      node('p','',ver.text),itemButton('恢复此版本','clock',()=>confirmAction('确认恢复？','将此版本恢复到'+(ver.project?'项目「'+ver.project+'」':'通用范围')+'，当前版本将保留在修改历史里。','恢复',async()=>{
        await change('restoreVersion',{id:m.id,rev:m.rev,version:ver.rev});renderNotes();toast('已恢复')
      },false),'smallLink'));
    box.append(row)
  }
}
function editMemory(m=null,seed=null){
  const [textField,text]=inputFor('记忆内容',m?.text??seed?.text??'',400,'例如，我希望先听结论，再看详细步骤。',true);text.required=true;
  const kindLabel=node('label','field'),kind=node('select','input');
  for(const [id,name] of Object.entries(names))kind.append(new Option(name,id));
  kind.value=m?.kind||seed?.kind||(names[lib.filter]?lib.filter:'preference');
  kindLabel.append(node('span','','分类'),kind);
  const [proj,project]=projectField(m?.project??seed?.project??lib.project??'');
  let scoped=!!project.value;
  const range=node('div','range'),hint=node('small','rangeHint');
  const general=itemButton('通用',null,()=>setRange(false)),specific=itemButton('仅指定项目',null,()=>setRange(true));
  range.append(general,specific);
  function setRange(next){
    scoped=next;project.required=scoped;proj.hidden=!scoped;
    general.setAttribute('aria-pressed',String(!scoped));specific.setAttribute('aria-pressed',String(scoped));
    hint.textContent=scoped?'只在同名项目内引用，固定后也不会跨项目。':'所有普通会话都可参考，包括各个项目。';
    if(scoped&&project.isConnected)project.focus()
  }
  setRange(scoped);
  if(seed?.insight){specific.disabled=true;general.disabled=true;project.readOnly=true}
  const pinned=node('input');pinned.type='checkbox';pinned.checked=!!m?.pinned;
  const pin=node('label','check');pin.append(pinned,node('span','','固定记忆，优先参考且不自动遗忘'));
  const core=node('input');core.type='checkbox';core.checked=m?!!m.core:lib.filter==='core';
  const coreRow=node('label','check');coreRow.append(core,node('span','','核心记忆，在范围和预算内每轮优先提供，同时固定'));
  core.onchange=()=>{if(core.checked)pinned.checked=true;pinned.disabled=core.checked};core.onchange();
  const box=dialog(m?'编辑记忆':'新增记忆','保存',async()=>{
    if(scoped&&!project.value.trim())throw Error('请输入项目名称，或选择通用。');
    await change(m?'edit':'add',{id:m?.id,rev:m?.rev,text:text.value,kind:kind.value,project:scoped?project.value.trim():'',pinned:pinned.checked,core:core.checked,source:seed?.source,pos:seed?.pos,insight:seed?.insight});
    if(lib.page==='memories'){
      if(!m||lib.filter!=='all'&&lib.filter!==kind.value)lib.filter='all';
      lib.term='';lib.project='';pane.querySelector('input[type=search]').value='';renderNotes()
      if(seed?.insight)await layerView('insights')
    }
    hideMemory();toast(scoped?'已保存，仅此项目可用':'已保存为通用记忆');if(!lib.page)estimate(0)
  });
  const rangeBox=node('div','field');rangeBox.append(node('span','','使用范围'),range);
  const pair=node('div','pair');pair.append(kindLabel,rangeBox);
  box.append(textField,pair,proj,hint,pin,coreRow,node('small','','请勿填写密码、密钥或证件号码。'));
  if(m){
    const source=sourceFor(m);const info=node('div','source');
    info.append(node('small','',origins[m.origin]+' · '+fullDate(m.updated*1000)));
    if(source)info.append(itemButton('来源 · '+source.title,'msg',()=>openThread(source.id,m.pos),'sourceLink'));
    else if(m.source)info.append(node('small','','原会话已删除'));
    box.append(info)
  }
  text.focus()
}
const reasons={
  aiNone:'本地 AI 未判断出值得长期保留的事实。',aiSave:'本地 AI 和习惯用语规则都判断为稳定偏好，采用你的原话。',aiSuggest:'本地 AI 发现可能有用的个人资料。当时仅建议保存，需要你确认。',aiError:'本地 AI 未能完成判断，未自动写入。',
  off:'当时关闭了自动记忆。',learnOff:'当时关闭了偏好学习。',attachment:'这轮带有附件，不从附件或随附文字中自动提取记忆。',
  question:'这是一条提问或查找请求，不自动存为长期记忆。',short:'消息太短，缺少可以保存的完整事实。',
  sensitive:'可能包含敏感信息，已跳过。',optout:'消息中有不保存的要求。',format:'内容不适合直接保存为记忆。',
  project:'这是项目资料。选择所属项目后才能自动记录。',ordinary:'没有识别到明确、可以长期使用的个人信息或偏好。',
  context:'可能是举例、假设、测试或暂时的要求。',task:'这看起来是一次性任务，只保留在会话里。',
  long:'自动提取只处理简短的单句。可选择要保存的部分。',explicit:'你明确要求保存这条信息。',auto:'识别到了稳定的偏好或个人资料。'
};
const outcomes={saved:'已在当时写入长期记忆。',updated:'已更新。',same:'之前已有相同内容，没有重复保存。',review:'和已有记录冲突，曾提示确认替换。',refused:'未通过保存检查。'};
const checks={found:'检索到了已保存的用户原话。',miss:'在当前范围内没有找到匹配的原话。',limited:'本次只查了部分消息，结果可能不完整。',empty:'没有识别出足够的关键词。',disabled:'历史检索当时已关闭。',off:'跨会话记忆当时已关闭。',sensitive:'涉及敏感信息，没有自动检索。'};
Object.assign(checks,{related:'找到相似的消息，需要核对具体内容。',recent:'参考了同一范围的近期会话摘要。',recentOff:'当时已关闭近期会话。'});
function fromMessage(row,pos){
  if(busy||loading||cur.temporary||!cur.rev)return;
  const selection=String(window.getSelection()||'').trim();
  const raw=selection&&row.text.includes(selection)?selection:row.text;
  if(sheet.open)sheet.close();
  editMemory(null,{text:raw.length<=400?raw:'',source:cur.id,pos,project:cur.project,kind:'note'});
  if(raw.length>400){
    const label=sheet.querySelector('textarea');
    label.placeholder='消息超过 400 字，请写下要保存的部分。';
    const original=node('details','longOriginal');
    original.append(node('summary','','查看原消息并复制片段'),node('div','',row.text));
    sheet.querySelector('.fields').prepend(original)
  }
}
async function sourceMessage(hit){
  if(busy||loading)return;
  await openThread(hit.id,hit.pos)
}
async function sourceNote(ref){
  const v=await api('list');install(v);
  const n=v.notes.find(x=>x.id===ref.id);
  if(!n)throw Error('这条记忆已删除或过期。');
  editMemory(n);
  if(n.rev!==ref.rev)sheet.querySelector('.fields').prepend(node('small','changedNote','这条记忆后来改过，当前显示最新内容。'))
}
function traceControls(actions,t,row,pos){
  const notes=t.notes||[],hits=t.hits||[];
  const text=notes.length?'参考记忆 '+notes.length+' 条':t.check==='miss'?'未找到历史消息':'记忆详情';
  const detail=itemButton(text,'layers',()=>traceDialog(t,row,pos),'recallControl');
  detail.title='查看这轮参考的来源和记忆保存情况';detail.disabled=busy||loading;
  if(hits.length){
    const go=itemButton('查看原消息','msg',()=>sourceMessage(hits[0]),'recallControl originalLink');
    go.disabled=busy||loading;actions.append(go)
  }
  actions.append(detail)
  if(t.suggestion&&row?.role==='user'&&!lib.notes.some(m=>m.source===cur.id&&m.pos===pos)){
    const save=itemButton('AI 建议 · 确认保存','plus',()=>editMemory(null,{text:row.text,source:cur.id,pos,project:cur.project,kind:t.suggestion}),'recallControl');
    save.disabled=busy||loading;actions.append(save)
  }
}
function traceDialog(t,row,pos){
  if(busy||loading||cur.temporary)return;
  const box=dialog('本轮记忆','知道了',()=>{});
  sheet.querySelector('.dialogActions button:first-child').hidden=true;
  const count=(t.notes||[]).length;
  const saveInfo=node('section','traceBlock');saveInfo.append(node('b','','当时的保存判断'));
  saveInfo.append(node('p','explain',(reasons[t.reason]||'')+(t.similarReview?'已有相近内容，曾提示核对。':outcomes[t.outcome]||'')));
  if(!t.outcome&&row?.role==='user'&&!row.files?.length&&!['sensitive','optout'].includes(t.reason)){
    saveInfo.append(itemButton('存为记忆','plus',()=>fromMessage(row,pos),'smallLink'))
  }
  box.append(saveInfo);
  const reads=node('section','traceBlock');
  reads.append(node('b','','本轮参考资料'));
  if(t.environment?.length)reads.append(node('p','explain','本轮环境 · '+t.environment.join('、')));
  if(t.budget&&Object.keys(t.budget).length)reads.append(node('p','explain','资料用量约 '+Object.entries(t.budget).map(([k,n])=>k+' '+n+' tok').join(' · ')));
  if(t.trimmed)reads.append(node('p','explain','受本轮上下文预算限制，部分资料未提供给模型。'));
  if(t.encoded!=null)reads.append(node('p','explain','本机语义比对 '+t.encoded+' / '+t.eligible+' 条'+(t.judged!=null?' · AI 复核 '+t.judged+' 条':'')+'。相似度是匹配线索，不代表事实可信度。'))
  else if(t.judged!=null)reads.append(node('p','explain','AI 复核 '+t.judged+' 条。'))
  if(t.vectorError||t.judgeError)reads.append(node('p','explain',(t.vectorError?'语义检索暂不可用。':'')+(t.judgeError?'AI 筛选未完成。':'')+'已使用其他可用方式。'))
  if(!count)reads.append(node('p','explain',t.recall?'没有引用长期记忆。':'当时关闭了跨会话记忆。'));
  for(const [i,n] of (t.notes||[]).entries()){
    const saved=lib.notes.find(x=>x.id===n.id);
    reads.append(itemButton('记忆 '+(i+1)+(t.methods?.[n.id]?' · '+t.methods[n.id]:'')+(saved?' · '+saved.text:' · 查看当前记录'),'layers',()=>sourceNote(n),'findSource'))
  }
  reads.append(node('p','explain',t.check?checks[t.check]:'没有检索其他会话。'));
  if(t.historyCompared!=null)reads.append(node('p','explain','语义比对 '+t.summaryCompared+' 条摘要和 '+t.historyCompared+' 条消息'+(t.historyJudged?' · AI 核对 '+t.historyJudged+' 条':'')+(t.partialHistory?' · 仅查了部分记录':'')));
  if(t.historyError)reads.append(node('p','explain','语义查询暂不可用，只进行了原文查找。'));
  for(const hit of t.hits||[]){
    const m=lib.sessions.find(x=>x.id===hit.id);
    if(hit.method)reads.append(node('small','',hit.method+(hit.similarity?' · 相似度 '+hit.similarity.toFixed(2):'')));
    reads.append(itemButton('查看原消息'+(m?' · '+m.title:''),'msg',()=>sourceMessage(hit),'findSource'))
  }
  box.append(reads,node('small','','这里只显示本轮的判断与来源。记忆可能在后来被修改、撤销或删除。'))
}
function hideMemory(){
  $('memoryNotice').hidden=true;$('memoryNotice').replaceChildren()
}
function memoryNotice(m){
  hideMemory();if(!m)return;
  const area=$('memoryNotice');
  const titles={same:'已有记忆',saved:'已记住',review:'需要确认',updated:'记忆已更新',refused:'未写入记忆'};
  const tag=node('span','memoryAction',titles[m.status]);tag.prepend(icon('layers'));
  const label=node('span','noticeText',m.text);label.title=m.text;
  area.append(tag,label);
  if(m.status==='review'){
    area.append(itemButton('对比并确认',null,()=>{
      const box=dialog(m.similar?'这两条记忆是否相同？':'更新这条记忆？','替换',async()=>{
        const result=await change('replace',{token:m.token});memoryNotice(result.memory);estimate(0)
      });
      box.append(node('small','','原记忆'),node('div','compare',m.previous),node('small','','新记忆'),node('div','compare fresh',m.text),
        node('small','','只有选择替换才会更新。固定状态将保留。'))
      if(m.similar)box.append(itemButton('作为另一条记忆保存','plus',()=>{
        sheet.close();hideMemory();editMemory(null,{text:m.text,kind:m.kind,project:m.project})
      },'smallLink'))
    },'tint'))
  }else if(m.token){
    area.append(itemButton('撤销',null,async()=>{
      await change('undo',{token:m.token});hideMemory();estimate(0);toast('已撤销这次记忆更改，聊天原文保留')
    }))
  }
  if(m.id)area.append(itemButton('查看',null,async()=>{
    await page('memories');
    const row=Array.from($('notes')?.children||[]).find(r=>r.dataset.id===m.id);
    if(row){row.classList.add('foundRow');row.scrollIntoView({block:'center'});setTimeout(()=>row.classList.remove('foundRow'),2800)}
  }));
  area.append(glyph('x','关闭记忆提示',hideMemory));area.hidden=false
}
function settingsPage(){
  const label=(text)=>node('h3','sectionLabel',text);
  const choices=node('div','themes');
  for(const [k,text] of Object.entries({light:'浅色',dark:'深色',system:'跟随系统'})){
    const b=itemButton('',null,async()=>{
      await change('prefs',{key:'theme',value:k});
      for(const el of choices.children)el.setAttribute('aria-pressed',String(el===b))
    },'themeChoice '+k);
    b.setAttribute('aria-pressed',String(lib.prefs.theme===k));
    const preview=node('div','swatch');preview.append(node('i'),node('i'),node('i'),node('i'),node('i'),icon('check'));
    b.append(preview,node('span','',text));choices.append(b)
  }
  const switches=node('div','switches');
  switches.append(
    switchRow('environment','clock','环境感知','按需提供本机时间、主题、系统和硬件配置。临时对话不使用，不读取桌面或定位。'),
    switchRow('auto','brain','自动记忆','从你明确说出的偏好、事件和项目信息中提取。关闭后仍可说「记住……」。'),
    switchRow('recall','layers','跨会话记忆','回答时参考通用记忆和同项目记忆。关闭后也会暂停历史消息检索，已有记录保留。'),
    switchRow('semantic','search','语义检索','在本机比较长期记忆、历史消息和会话摘要的含义。关闭后只用原文查历史。'),
    switchRow('ai','brain','AI 记忆判断','由小千筛选相关资料。自动记忆和偏好学习同时开启时，还会判断部分个人陈述是否值得保存。可能稍慢。'),
    switchRow('history','search','历史消息检索','你追问以前聊过的事时，在同项目内查找已发送的原话。通用会话只查通用会话。可单独关闭。'),
    switchRow('recent','clock','近期会话','问「上次聊到哪了」时，从同一范围的用户消息摘录中接续。需开启历史消息检索。'),
    switchRow('insights','brain','用户洞察','在本机归纳反复出现的主题，确认后才用于回答。需开启历史消息检索、自动记忆和偏好学习。'),
    switchRow('learn','heart','偏好学习','自动识别称呼、语言和回答风格等偏好。不会用聊天内容训练模型。'),
    switchRow('notify','msg','记忆更新提示','自动保存后显示查看和撤销入口。替换冲突信息始终需要确认。'),
    switchRow('forget','clock','自动遗忘','清理 90 天未使用的自动记忆。手动保存、明确指定、导入和固定的记忆保留。')
  );
  const transfer=node('div','storageActions');
  transfer.append(
    itemButton('导出记忆','download',()=>confirmAction('导出为明文文件？','导出的 JSON 包含记忆内容、分类和项目名称，不含会话原文。文件没有加密，请妥善保管。','导出',async()=>{
      const v=await api('export');
      const data={format:v.format,items:v.items};
      const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
      const a=node('a');a.href=url;a.download='小千记忆-'+new Date().toISOString().slice(0,10)+'.json';a.click();
      setTimeout(()=>URL.revokeObjectURL(url),15000)
    },false)),
    itemButton('导入记忆','upload',()=>$('importFile').click()),
    itemButton('清空记忆','trash',()=>confirmAction('清空全部长期记忆？','固定的记忆也会被删除，无法撤销。会话原文不变。','确认清空',async()=>{
      await change('clearNotes',{confirm:'clearNotes'});hideMemory();toast('长期记忆已清空')
    }),'danger'),
    itemButton('清空会话','trash',()=>confirmAction('清空所有普通会话？','此操作将删除全部会话、附件预览和摘要，无法撤销。单独保存的长期记忆会保留。','确认清空',async()=>{
      await change('clearChats',{confirm:'clearChats'});drafts.clear();
      if(!cur.temporary){cur=empty();q.value='';hideMemory();notice();draw();tray();layout();saveState()}
      toast('历史会话已清空')
    }),'danger')
  );
  pane.append(label('外观主题'),choices,label('记忆与偏好'),switches,label('本地数据'),
    node('p','explain','普通会话和记忆使用当前 Windows 账户加密保存在本机。发送后保存文字、附件名、送入模型的文档片段和图片缩略图。未发送的草稿与临时对话不会写入记录。'),
    transfer,node('small','pathNote','数据目录　%USERPROFILE%\\AppData\\LocalLow\\XiaoQian\\data'))
  syncSwitches()
}
$('importFile').onchange=safe(async()=>{
  const file=$('importFile').files[0];$('importFile').value='';if(!file)return;
  if(file.size>4*1024*1024)throw Error('记忆文件不能超过 4 MiB。');
  let data;
  try{data=JSON.parse(await file.text())}catch{throw Error('文件格式无效，请选择小千导出的 JSON。')}
  if(data?.format!=='xiaoqian-memory-1'||!Array.isArray(data.items))throw Error('请选择小千导出的记忆文件。');
  confirmAction('导入 '+data.items.length+' 条记忆？','请只导入你信任的记录。重复、冲突、敏感或格式异常的内容将跳过，不会覆盖原有记忆。','导入',async()=>{
    const v=await change('import',{file:data});toast('已导入 '+v.added+' 条，跳过 '+v.skipped+' 条')
  },false)
});
async function startup(){
  update();q.disabled=true;
  let initial;
  try{
    initial=await api('boot');install(initial);
    loading=false;choose(initial.chat||empty());
    if(initial.busy&&initial.chat)watchReload(cur.id,cur.rev)
  }catch(e){
    loading=false;lib.ok=false;choose({...empty(),temporary:true});
    notice('未能打开本地记录。当前仅可临时聊天，请勿删除数据文件。'+e.message,true)
  }finally{
    q.disabled=false;update();q.focus({preventScroll:true})
  }
}
startup();
