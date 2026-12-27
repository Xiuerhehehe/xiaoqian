'use strict';
const $=id=>document.getElementById(id);
const icons={
  search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0Zm-2.2 5.3L21 21',
  layers:'M12 2.8 2 8l10 5.2L22 8 12 2.8ZM2 12.3l10 5.2 10-5.2M2 16.5l10 5.2 10-5.2',
  settings:'m10 3 .5-1h3l.6 2.4 2.2 1.2 2.4-.7 2 2.6-1.4 2.2.3 2.3 2 1.7-1 3.2h-2.7l-1.7 1.6-.4 2.6-3.2.8-1.6-2-2.4-.6-2.3 1-2.2-2.4 1.2-2.4-.5-2.3-2.4-1.5.7-3.3 2.7-.2L7.4 6l.1-2.3L10 3ZM15.4 12a3.4 3.4 0 1 1-6.8 0 3.4 3.4 0 1 1 6.8 0Z',
  incognito:'M4 9a8.4 8.4 0 0 1 4-5m4-1a8.4 8.4 0 0 1 6.5 3m2 4a8.4 8.4 0 0 1-1.5 7m-3 2.4A9 9 0 0 1 9 20l-6 1 1.7-5A9 9 0 0 1 3.5 13M8 12h.1m3.9 0h.1m3.9 0h.1',
  more:'M4.5 12h.1m7.4 0h.1m7.4 0h.1',
  folder:'M3 6a2 2 0 0 1 2-2h4l2.5 3H19a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z',
  back:'M20 12H4m7-7-7 7 7 7',edit:'M4 16 16 4l4 4L8 20l-5 1 1-5Zm10-10 4 4',
  pin:'M8 3h8l-1 3v4l4 4v1H5v-1l4-4V6L8 3Zm4 12v6',
  check:'m5 12 4 4L19 6',clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0Zm-9-5v5l4 2',
  heart:'M12 20 4 12a5.4 5.4 0 1 1 8-7 5.4 5.4 0 1 1 8 7l-8 8Z',
  brain:'M12 6a3 3 0 0 0-6-1 4 4 0 0 0-2 7 4 4 0 0 0 2 7 3 3 0 0 0 6-1V6Zm0 0a3 3 0 0 1 6-1 4 4 0 0 1 2 7 4 4 0 0 1-2 7 3 3 0 0 1-6-1M4 12h3m10 0h3M9 8l3 2m0 5 3-2',
  download:'M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4',upload:'M12 15V3m-5 5 5-5 5 5M4 16v4h16v-4',
  plus:'M12 4v16M4 12h16',x:'m6 6 12 12M18 6 6 18',theme:'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M12 3v18M8 5v14M5 8v8',
  trash:'M3 6h18M8 6V3h8v3M5 6l1 15h12l1-15M10 10v7M14 10v7',
  clip:'M21 11 12 20a6.3 6.3 0 0 1-9-9l9-9a4.3 4.3 0 0 1 6 6l-9 9a2.12 2.12 0 0 1-3-3l8-8',
  send:'M12 20V4m-7 7 7-7 7 7',stop:'M6 6h12v12H6z',down:'M12 4v16m-7-7 7 7 7-7',
  menu:'M3 5h18M3 12h18M3 19h18',lock:'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 14v3',
  msg:'M5 4h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-5 3v-4a2 2 0 0 1-1-2V6a2 2 0 0 1 2-2zM7 11h.1m4.9 0h.1m4.9 0h.1',
  copy:'M9 9h12v12H9zM5 15H3V3h12v2',file:'M5 3h9l5 5v13H5zM14 3v6h5M9 13h6M9 17h5',
  compact:'M3 4l6 6M3 10h6V4m12 16-6-6m6 0h-6v6M21 4l-6 6m0-6v6h6M3 20l6-6m-6 0h6v6'
};
function node(tag,cls='',s){const n=document.createElement(tag);if(cls)n.className=cls;if(s!=null)n.textContent=s;return n}
function icon(id){
  const ns='http://www.w3.org/2000/svg',s=document.createElementNS(ns,'svg'),p=document.createElementNS(ns,'path');
  for(const [k,v] of Object.entries({viewBox:'0 0 24 24',fill:id==='stop'?'currentColor':'none',stroke:'currentColor','stroke-width':'1.7','stroke-linejoin':'round','stroke-linecap':'round',class:'icon','aria-hidden':'true'}))s.setAttribute(k,v);
  p.setAttribute('d',icons[id]);if(id==='more')p.setAttribute('stroke-width','4');s.append(p);return s;
}
document.querySelectorAll('[data-icon]').forEach(i=>i.append(icon(i.dataset.icon)));
function button(label,id,click,cls=''){let n=node('button',cls);if(id)n.append(icon(id));if(label)n.append(node('span','',label));n.onclick=click;return n}
const fmt=n=>Number(n).toLocaleString('en-US');
const key=document.querySelector('meta[name=session-key]').content;
const empty=()=>({id:crypto.randomUUID().replaceAll('-',''),rev:0,project:'',temporary:false,history:[],summary:'',rows:[],draft:'',attachments:[],usage:{input:0,output:0,cached:0},meter:null,notice:'',warn:false});
let cur=empty(),busy=false,loading=true,job=null,rev=0,timer=null,peek=null,userScrolled=false;
const q=$('q'),scrollArea=$('scroll'),feed=$('feed');
const compactCommand=s=>/^(?:\/(?:compact|compress|压缩|压缩上下文)|压缩上下文|压缩)$/i.test(s.trim());
function notice(s='',warn=false){
  cur.notice=s;cur.warn=warn;$('notice').textContent=s;$('notice').classList.toggle('warn',warn);$('notice').hidden=!s;
}
function layout(){q.style.height='auto';q.style.height=Math.min(q.scrollHeight+4,200)+'px';cur.draft=q.value}
function follow(){if(!userScrolled)scrollArea.scrollTop=scrollArea.scrollHeight}
scrollArea.onscroll=()=>{userScrolled=scrollArea.scrollHeight-scrollArea.clientHeight-scrollArea.scrollTop>80;$('latest').hidden=!userScrolled};
$('latest').onclick=()=>{userScrolled=false;follow()};
document.body.classList.toggle('dark',matchMedia('(prefers-color-scheme: dark)').matches);
function copyControl(text){
  let b=button('复制','copy',async()=>{
    try{await navigator.clipboard.writeText(text);b.lastChild.textContent='已复制'}catch{b.lastChild.textContent='请手动复制'}
    setTimeout(()=>b.lastChild.textContent='复制',1400)
  });return b
}
function prose(text){
  const p=node('div','prose');
  for(const line of text.split(/(\*\*[^*\n]+?\*\*|\x60[^\x60\n]+\x60)/)){
    if(line.startsWith('**')&&line.endsWith('**')&&line.length>4)p.append(node('strong','',line.slice(2,-2)));
    else if(line.startsWith('\x60')&&line.endsWith('\x60')&&line.length>2)p.append(node('code','',line.slice(1,-1)));
    else p.append(document.createTextNode(line))
  }
  return p
}
function renderAnswer(host,text){
  const frag=document.createDocumentFragment();
  const re=/(?:^|\n)\x60{3}([^\n\x60]{0,60})\n([\s\S]*?)(?:\n\x60{3}(?=\s|$)|$)/g;
  let at=0,m;
  while((m=re.exec(text))){
    if(m.index>at)frag.append(prose(text.slice(at,m.index).trimEnd()));
    let box=node('div','pre'),head=node('div','codehead');
    head.append(node('b','',m[1].trim()||'代码'),copyControl(m[2]));
    box.append(head,node('pre','',m[2]));frag.append(box);at=re.lastIndex;
  }
  if(at<text.length)frag.append(prose(text.slice(at).replace(/^\n/,'')));
  host.replaceChildren(frag);
}
function chip(f,remove){
  let a=node('div','chip'),t=node('span','',f.name);a.title=f.name;
  if(f.image){
    const img=new Image();img.src=f.image;img.alt=f.name;
    img.onclick=()=>{$('large').src=f.image;$('preview').showModal()};a.append(img);
  }else a.append(icon('file'));
  t.append(node('small','',f.image?f.note:fmt(f.chars)+' 字符 · '+f.note));a.append(t);
  if(remove){let b=button('','x',remove);b.setAttribute('aria-label','移除 '+f.name);b.disabled=busy||loading;a.append(b)}
  return a
}
$('dismiss').onclick=()=>$('preview').close();
function tray(){
  $('tray').replaceChildren(...cur.attachments.map((f,i)=>chip(f,()=>{if(!busy&&!loading){cur.attachments.splice(i,1);tray();estimate(0);notice()}})));
}
function draw(){
  nav();feed.replaceChildren();$('home').hidden=cur.rows.length>0;
  for(const [pos,r] of cur.rows.entries()){
    if(r.role==='summary'){
      const box=node('div','summary-line'),d=node('details');
      d.append(node('summary','',r.legacy?'查看旧版会话摘要':(r.manual?'手动':'自动')+'压缩 · '+fmt(r.before)+' → '+fmt(r.after)+' tok · 查看'+r.method),prose(r.text));box.append(d);feed.append(box);continue
    }
    const row=node('div','row '+r.role),t=node('div','txt');
    if(r.role==='assistant'){
      const img=new Image();img.src='/avatar.png';img.className='face';img.alt='小千';row.append(img);
      let content=node('div','answer');t.append(content);renderAnswer(content,r.text);
      if(r.pending&&!r.text)content.append(node('small','info','正在思考…'));
      if(!r.pending&&!r.text&&r.stopped)content.append(node('small','info','上次生成已中断。'));
      if(!r.pending&&(r.text||r.cut)){
        let a=node('div','actions');if(r.text)a.append(copyControl(r.text));
        if(r.count)a.append(node('span','',fmt(r.count)+' tok'));
        if(!cur.temporary&&r.trace)traceControls(a,r.trace,cur.rows[pos-1],pos-1);
        if(r.cut&&cur.history.length&&cur.rows.findLast(x=>x.role==='assistant')===r){
          a.append(button('继续生成',null,()=>send('continue'),'tint'),node('span','',r.stopped?'已暂停':'已到本次长度上限'))
        }
        t.append(a);
      }
    }else{
      if(r.files?.length){let fs=node('div','attached');fs.append(...r.files.map(f=>chip(f)));t.append(fs)}
      t.append(document.createTextNode(r.text));
      if(r.notes?.length)t.append(node('small','info','\n'+r.notes.join(' · ')));
      if(!cur.temporary&&cur.rev&&r.text&&!r.files?.length&&!r.text.includes('【附件资料')){
        const star=itemButton('存为记忆','layers',()=>fromMessage(r,pos),'saveMessage');
        star.title='选择要保存的文字、分类与范围';star.disabled=busy||loading;row.append(star)
      }
    }
    row.append(t);feed.append(row)
  }
  follow()
}
function update(){
  for(const b of feed.querySelectorAll('.saveMessage,.recallControl'))b.disabled=busy||loading;
  for(const id of ['add','temporary','searchChats','memories','settings','scope','chatActions','attach','limit','mode','compress'])$(id).disabled=busy||loading;
  $('compress').disabled=busy||loading||!cur.history.length;
  $('go').disabled=loading;
  $('go').replaceChildren(icon(busy?'stop':'send'));
  $('go').title=busy?'停止生成':'发送';$('go').setAttribute('aria-label',$('go').title);
  tray();saveState()
}
function meter(info,kind=''){
  cur.meter=info;
  let {used,limit}=info,percent=used*100/limit;
  const pct=(percent<80?Math.min(79.9,percent):percent).toFixed(1).replace(/\.0$/,'')+'%';
  $('ctx').classList.toggle('high',percent>=80);$('ctx').style.setProperty('--pct',Math.min(100,percent)+'%');
  $('fill').style.width=Math.min(100,percent)+'%';
  $('ratio').textContent=pct;$('panelPercent').textContent=pct;
  $('number').textContent=fmt(used)+' / '+fmt(limit);
  $('meter').title='上下文已用 '+pct+' · '+fmt(used)+' / '+fmt(limit)+' tok，点击查看详情';
  $('usedLabel').textContent=kind||'当前使用';
  $('used').textContent=fmt(used)+' / '+fmt(limit)+' tok';$('free').textContent=fmt(Math.max(0,limit-used))+' tok';
  $('advice').textContent=percent>=80?'发送时会优先压缩早期对话。单次超长输入可能需要拆分。':info.willSearch?'发送时会检索历史消息，匹配的摘录将在发送后计入上下文。':'含人设、相关记忆、摘要、当前对话和待发送内容。回复长度会按剩余空间调整。';
  const v=cur.usage;
  $('tin').textContent=fmt(v.input)+' tok';$('tout').textContent=fmt(v.output)+' tok';
  $('total').textContent=fmt(v.input+v.output)+' tok';
  $('cache').textContent=fmt(v.cached)+' tok'+(v.input?' · '+(100*v.cached/v.input).toFixed(1)+'%':'');
  $('compress').disabled=busy||loading||!cur.history.length;
}
function hidePanel(){$('panel').hidden=true;$('meter').setAttribute('aria-expanded','false')}
$('meter').onclick=()=>{if(!$('panel').hidden)return hidePanel();$('panel').hidden=false;$('meter').setAttribute('aria-expanded','true')};
document.addEventListener('click',e=>{if(!$('ctx').contains(e.target))hidePanel()});
document.addEventListener('keydown',e=>{if(e.key==='Escape')hidePanel()});
$('compress').onclick=()=>send('compact');
function payload(draft=true){
  const files=draft?cur.attachments.filter(x=>!x.image):[],images=draft?cur.attachments.filter(x=>x.image).map(x=>x.image):[];
  const session={id:cur.id,rev:cur.rev,project:cur.project,temporary:cur.temporary,theme:document.body.classList.contains('dark')?'dark':'light',pictureNames:draft?cur.attachments.filter(f=>f.image).map(f=>f.name):[]};
  return {session,history:cur.history,summary:cur.summary,text:draft?q.value.trim():'',files,images,max_out:Number($('limit').value),plain:$('mode').value==='off',variant:$('mode').value==='v07'?'v07':'classic'}
}
async function post(path,obj,signal,file=false){
  const headers={'X-Local':key,'Content-Type':file?'application/octet-stream':'application/json'};
  if(file)headers['X-Name']=encodeURIComponent(obj.name);
  const res=await fetch(path,{method:'POST',headers,body:file?obj:JSON.stringify(obj),signal});
  if(!res.ok){let d=await res.json().catch(()=>({}));throw Error(d.error||'服务暂时不可用，请稍后重试。')}
  return res
}
function estimate(ms=340){
  clearTimeout(timer);peek?.abort();const id=++rev;
  if(busy||loading)return;
  timer=setTimeout(async()=>{
    const c=new AbortController();peek=c;
    try{
      let d=payload(!compactCommand(q.value)),v=await (await post('/estimate',d,c.signal)).json();
      if(id!==rev||busy)return;
      if(v.revision&&v.revision!==cur.rev){
        await syncThread(cur.id,cur.rev);
        return
      }
      meter(v,(d.text||d.files.length||d.images.length)?'含待发送内容':'当前使用');
      if(v.notes.length)notice(v.notes.join(' · ')+'。长文件已按问题选段。',true)
      else if(cur.notice.includes('长文件已按问题选段'))notice()
    }catch(e){if(id===rev&&e.name!=='AbortError')notice(e.message,true)}
  },ms)
}
const fileExt='.txt,.md,.markdown,.rst,.pdf,.docx,.xlsx,.pptx,.csv,.tsv,.json,.jsonl,.xml,.html,.htm,.css,.js,.jsx,.ts,.tsx,.py,.pyw,.ipynb,.java,.c,.h,.cpp,.cc,.hpp,.cs,.go,.rs,.swift,.kt,.scala,.php,.lua,.rb,.sql,.sh,.ps1,.bat,.cmd,.ini,.cfg,.conf,.yaml,.yml,.toml,.vue,.tex,.srt,.vtt,.diff,.patch,.log,.mjs,.cjs,.r,.dart';
$('file').accept='image/png,image/jpeg,image/webp,image/gif,image/bmp,'+fileExt;
$('attach').onclick=()=>$('file').click();
$('attach').title='添加图片、PDF、Word、Excel、PPT、文本或代码 · 每个文件最多 16 MiB';
async function toImage(f){
  let im;
  try{
    im=await createImageBitmap(f);
    const scale=Math.min(1,1280/Math.max(im.width,im.height)),canvas=document.createElement('canvas');
    canvas.width=Math.max(1,Math.round(im.width*scale));canvas.height=Math.max(1,Math.round(im.height*scale));
    let g=canvas.getContext('2d');g.fillStyle='#fff';g.fillRect(0,0,canvas.width,canvas.height);g.drawImage(im,0,0,canvas.width,canvas.height);
    return {name:f.name||'粘贴的图片',image:canvas.toDataURL('image/jpeg',.86),note:canvas.width+' × '+canvas.height}
  }catch{throw Error('图片读取失败，请重新选择 PNG 或 JPG。')}finally{im?.close()}
}
async function addFiles(arr){
  if(!arr.length)return;
  if(busy||loading){notice('请等当前任务结束后再添加。',true);return}
  loading=true;update();const errors=[];let notes=[];
  try{
    for(const f of arr.slice(0,9)){
      notice('正在本地读取 '+f.name+'…');
      try{
        if(f.size>16*1024*1024)throw Error('单个文件最多 16 MiB。');
        const image=/^image\/(png|jpeg|webp|gif|bmp)$/i.test(f.type)||/\.(jpe?g|png|webp|gif|bmp)$/i.test(f.name);
        if(image&&cur.attachments.filter(i=>i.image).length>=4)throw Error('最多添加 4 张图片。');
        if(!image&&cur.attachments.filter(i=>!i.image).length>=5)throw Error('最多添加 5 份文档。');
        let a=image?await toImage(f):await (await post('/file',f,undefined,true)).json();
        cur.attachments.push(a);if(a.partial||a.note.includes('跳过'))notes.push(a.name+' '+a.note);tray()
      }catch(e){errors.push(f.name+' · '+e.message)}
    }
    if(arr.length>9)errors.push('每次最多接收 9 个附件。');
    notice(errors.concat(notes).join('  '),!!errors.length||!!notes.length)
  }finally{loading=false;update();estimate(0);q.focus()}
}
$('file').onchange=()=>{const files=[...$('file').files];$('file').value='';addFiles(files)};
document.addEventListener('paste',e=>{
  if($('chatPane').hidden||$('sheet').open)return;
  const f=[...(e.clipboardData?.files||[])];
  if(f.length){e.preventDefault();addFiles(f)}
});
let dragDepth=0;
document.addEventListener('dragenter',e=>{if(!$('chatPane').hidden&&!$('sheet').open&&e.dataTransfer.types.includes('Files')){dragDepth++;$('drop').hidden=false}});
document.addEventListener('dragover',e=>{if(e.dataTransfer.types.includes('Files'))e.preventDefault()});
document.addEventListener('dragleave',()=>{if(--dragDepth<=0){dragDepth=0;$('drop').hidden=true}});
document.addEventListener('drop',e=>{e.preventDefault();dragDepth=0;$('drop').hidden=true;if(!$('chatPane').hidden&&!$('sheet').open)addFiles([...e.dataTransfer.files])});
q.oninput=()=>{layout();estimate()};
$('mode').onchange=()=>estimate(0);
q.onkeydown=e=>{if(!busy&&!loading&&!e.isComposing&&e.key==='Enter'&&!e.shiftKey){e.preventDefault();send()}};
$('go').onclick=()=>busy?job?.abort():send();
function account(u){if(u)for(const k of ['input','output','cached'])cur.usage[k]+=u[k]||0}
async function chunks(res,cb){
  const reader=res.body.pipeThrough(new TextDecoderStream()).getReader();
  let leftover='';
  for(;;){
    const {done,value}=await reader.read();if(done)break;
    const parts=(leftover+value).split('\n');leftover=parts.pop();
    for(const line of parts)if(line)cb(JSON.parse(line))
  }
}
async function send(action='chat'){
  if(busy||loading||$('chatPane').hidden||$('sheet').open)return;
  hidePanel();
  let cmd=action==='chat'&&compactCommand(q.value);
  if(cmd)action='compact';
  const compact=action==='compact',cont=action==='continue';
  const d=payload(!compact&&!cont);d.action=action;
  if(compact&&!cur.history.length){notice('还没有需要压缩的对话。');return}
  if(!compact&&!cont&&!d.text&&!cur.attachments.length){q.focus();return}
  busy=true;job=new AbortController();clearTimeout(timer);peek?.abort();rev++;hideMemory();
  const firstLen=cur.rows.length,files=cur.attachments;
  const user={role:'user',text:d.text||(d.files.length?'请阅读附件并概括主要内容。':'请描述图片内容。'),files:files.map(({text,...meta})=>meta)};
  const prior=cur.rows.findLast(r=>r.role==='assistant');
  const answer=cont?prior:{role:'assistant',text:'',count:0};
  if(cont&&!prior){busy=false;return}
  const initial=answer?.text||'',prevCount=answer?.count||0;
  if(!compact&&!cont){cur.rows.push(user,answer);cur.attachments=[]}
  if(!compact)answer.pending=true;
  if(action==='chat'||cmd){q.value='';layout()}
  update();userScrolled=false;draw();
  notice(compact?'正在压缩上下文…':'正在读取上下文…');
  let view=feed.querySelectorAll('.answer');view=view[view.length-1];
  let final=null,frame=0,startInfo=null,bits=0,realUsage=null,doneReply=false;
  function render(){
    frame=0;
    if(view&&!compact){renderAnswer(view,answer.text);follow()}
    if(startInfo)meter({...startInfo,used:startInfo.used+bits},'生成中 · 估算')
  }
  try{
    const res=await post('/stream',d,job.signal);
    await chunks(res,p=>{
      if(p.event==='error')throw Error(p.message);
      if(p.event==='checkpoint')commitMeta(p.session);
      if(p.event==='progress')notice(p.text);
      if(p.event==='compressed')notice('已压缩 '+fmt(p.before)+' → '+fmt(p.after)+' tok');
      if(p.event==='start'){
        startInfo=p;user.notes=p.notes;meter(p,'本轮输入');
        notice('小千正在回复…'+(p.max_out<d.max_out?' · 剩余空间可生成 '+fmt(p.max_out)+' tok':''))
      }
      if(p.event==='delta'){
        answer.text+=p.text;bits++;if(!frame)frame=requestAnimationFrame(render);
      }
      if(p.event==='generated'){
        doneReply=true;realUsage=p.usage;bits=p.usage.output;answer.cut=p.cut;notice('正在整理上下文…')
      }
      if(p.event==='done')final=p
    });
    if(!final)throw Error('本次连接中断。');
    cur.history=final.history;cur.summary=final.summary;account(final.usage);
    for(const event of final.events)account(event.usage);
    if(final.totals)cur.usage=final.totals;
    if(final.session)commitMeta(final.session);
    if(final.memory)memoryNotice(final.memory);
    if(!compact)Object.assign(answer,{pending:false,count:prevCount+final.usage.output,cut:final.cut,stopped:false,text:initial+final.reply,trace:final.trace||answer.trace});
    if(final.events.length){
      const last=final.events.at(-1);cur.rows.push({...last,role:'summary',text:final.summary})
    }
    meter(final);
    notice(final.cut?'已到单次回复上限，可点击「继续生成」接着写。':final.events.length?'压缩完成，原始消息仍可查看。':'')
  }catch(e){
    const stopped=e.name==='AbortError';
    if(!compact&&answer.text.length>initial.length){
      answer.pending=false;answer.cut=!doneReply||answer.cut;answer.stopped=!doneReply;answer.count=prevCount+(realUsage?.output||bits);
      account(realUsage);
      if(cont)cur.history.at(-1).content=answer.text;
      else cur.history.push({role:'user',content:user.text},{role:'assistant',content:answer.text});
      notice(doneReply?'回复已保留，可稍后手动压缩。':'已保留部分回复，可继续生成。',!stopped)
    }else{
      cur.rows.length=firstLen;
      if(cont)answer.pending=false;
      if(!compact&&!cont){cur.attachments=files;q.value=d.text+(q.value?'\n'+q.value:'');layout()}
      notice(stopped?'已停止，原有上下文保持不变。':e.message,true)
    }
    if(!cur.temporary&&(stopped||cur.rev!==d.session.rev||answer?.text?.length>initial.length))await recoverTurn(d.session,stopped);
  }finally{
    if(frame)cancelAnimationFrame(frame);
    busy=false;job=null;update();draw();if(!final||final.memory||q.value||cur.attachments.length)estimate(100);q.focus({preventScroll:true})
  }
}
