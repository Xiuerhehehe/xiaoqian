"""Per-turn memory routing. Hints describe evidence, not facts invented by the model."""
import collections
import ctypes
import datetime as dt
import heapq
import json
import os
import re
import subprocess
import time
from functools import lru_cache
from pathlib import Path
import xq_archive as arc
import xq_memory as mem
import xq_recall as r
import xq_smart as smart

DEVICE=re.compile('配置|显卡|显存|处理器|内存|电脑|设备|跑得动|能跑|带得动|硬件|系统版本|笔记本|cpu|gpu',re.I)
CLOCK=re.compile('几点|几号|日期|星期几|周几|时间|今天|明天|早安|早上好|晚安|新年|过年|春节|元旦|节日')
FAST=re.compile(r'^(?:请|帮我|计算一下|计算|算一下|等于|多少|是|几|[0-9\s+*/%=×÷()（）？?^.,。，-])+$')
SIMPLE=re.compile('^(?:小千|千千|你好|谢谢|好的|辛苦了|好呀|嗨|嗯|早安|早上好|晚安|在吗|[啊呀哇呢！!？?，,。～~\\s])+$')
DATE=re.compile('今天|今日|昨天|昨日|前天|上周|上星期|本周|这周|上个月|上月|本月|这个月|最近一周|近七天|近7天')
RESUME=re.compile(r'(?:接着|继续|接上|延续|沿用|接下来|接回|接着上次|上次的|之前的|那件事|那个方案|上回的|刚才的|上次那|昨天的|刚刚的|没做完|待办|聊到哪|说到哪|进行到哪|做到哪|上次聊|上次说)')
ACTIVITY=re.compile(r'(?:聊|说|做|讨论|问|发|提到|谈|完成|安排|忙|干|计划|研究).{0,6}(?:什么|啥|哪些|哪了|哪儿|哪里|哪一步|哪件)|待办|未完成|没做完')
GENERAL=re.compile(r'(?:工作|任务|事情|事|项目|计划|进度|哪|哪儿|到哪|到哪里|方案|话题|聊天|聊到哪|聊到哪里|聊到|待办|未完成|还没完成|做完|进展|讨论|忙|谈|研究|谈论|做|干|什么|聊|内容|接着|继续|再聊|完成|了|吧|呢|吗|呀|啊|和|咱俩|之前|上次|次|继续做|今天|呢|怎么样|觉得|觉样|到|说|会话|说到|计划|是|就|那|起|来|要|做点|些什么|上|一下|中|这|段|最近|的|用|一|个|还有|都)')
HERE=re.compile('刚才|刚刚|上一条|当前会话|这段对话|本次对话|这个对话')
OTHER=re.compile('其他会话|其它会话|别的会话|上次对话|上一段对话|上个会话|上一次会话|别的对话')
CHECK='任务：核对主体是否相符。分别提取问题所问对象和原话实际对象（注意动物、物品名称），再判断两者是否兼容，具体对象不同则不相符。允许同义词和上位概念。输出 {"问":"对象名","原":"对象名","相符":true或false}。'

@lru_cache(maxsize=1)
def hardware():
    facts=[]
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:
            facts.append(winreg.QueryValueEx(key,'ProcessorNameString')[0].strip()[:75])
        n=ctypes.c_ulonglong()
        if ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(n)):facts.append(f'内存 {n.value/1048576:g} GiB')
    except (AttributeError,ImportError,OSError):pass
    try:
        tool=Path(os.environ['SystemRoot'])/'System32'/'nvidia-smi.exe'
        if tool.is_file():
            out=subprocess.check_output([str(tool),'--query-gpu=name,memory.total','--format=csv,noheader'],timeout=2,creationflags=subprocess.CREATE_NO_WINDOW,stderr=subprocess.DEVNULL)
            facts.append(out.decode().strip()[:100])
    except (OSError,KeyError,UnicodeError,subprocess.SubprocessError):pass
    return '，'.join(facts)

def environment(q,ref,prefs,limit,trace,preview=False):
    if not prefs['environment'] or re.search('(?:不要|别|不用|禁止).{0,8}(?:读|看|用|获取|查).{0,8}(?:环境|设备|配置|硬件)',q):return ''
    now=dt.datetime.now()
    theme=ref.get('theme')
    base=f'Windows 本地离线，小千 4B，窗口 {limit} tokens'
    if theme in ('dark','light'):base+='，网页'+('深色' if theme=='dark' else '浅色')+'主题'
    fields=['运行环境']
    if CLOCK.search(q) or SIMPLE.fullmatch(q):
        base+=now.strftime('，本机时间 %Y-%m-%d %H:%M')+' 星期'+'一二三四五六日'[now.weekday()]
        fields.append('本地时间')
    if DEVICE.search(q) and not preview:
        hw=hardware()
        if hw:
            base+='，'+hw
            fields.append('硬件配置')
    trace['environment']=fields
    return '\n本轮运行信息（仅供回答相关问题，不能访问桌面）：'+base+'。'

def light(q):
    return FAST.fullmatch(q) or SIMPLE.fullmatch(q)

def plan(q,history,attached=False):
    if attached:return ''
    mode=r.intent(q)
    if mode in ('ability','overview') or r.META_QUERY.match(q):return mode
    if (not q or len(q)>450 or '\n' in q or r.NO_LOOKUP.search(q) or mem.NO_SAVE.search(q) or
        mem.EXPLICIT.match(q) or r.MENTION.search(q) or mem.sensitive(q) or mem.INSTRUCTION.search(q)
        or r.CURRENT_SOURCE.search(q)):return mode
    date=DATE.search(q)
    past=r.HAS_PAST.search(q) or date
    if history and HERE.search(q) and not OTHER.search(q) and ACTIVITY.search(q):return ''
    if history and (not past or HERE.search(q)) and not mode:return mode
    if not mode and mem.PREF.match(mem.SALUTE.sub('',q,count=1)) and not mem.ASK.search(q):return ''
    trimmed=DATE.sub('',q)
    topic=r.subject(trimmed)
    general=topic in r.BROAD or (len(topic)<48 and not GENERAL.sub('',topic.replace('哪里','哪').replace('哪儿','哪')))
    if general and ((past and (ACTIVITY.search(q) or RESUME.search(q))) or
                    (not history and RESUME.search(q) and not re.search('以下|如下|这段|下面',q))):
        return 'recent'
    if mode=='search':return mode
    if past and (ACTIVITY.search(q) or r.LOOKUP.search(q) or r.REQUEST_ONLY.search(q) or
                 (RESUME.search(q) and (r.QUESTION.search(q) or r.CONTINUE.search(q)))):return 'search'
    return mode

def when(q):
    if r.META_QUERY.match(q):return None
    match=DATE.search(q)
    if not match:return None
    day=match[0];today=dt.date.today();delta=dt.timedelta
    if day in ('今天','今日','昨天','昨日','前天'):
        date=today-delta(days={'昨天':1,'昨日':1,'前天':2}.get(day,0))
        return date,date
    if day in ('最近一周','近七天','近7天'):return today-delta(days=6),today
    if '月' in day:
        first=today.replace(day=1)
        if day.startswith('上'):
            end=first-delta(days=1)
            return end.replace(day=1),end
        return first,today
    start=today-delta(days=today.weekday())
    if day.startswith('上'):return start-delta(days=7),start-delta(days=1)
    return start,today

def valid_date(sent,period):
    return not period or bool(sent and period[0]<=dt.date.fromtimestamp(sent)<=period[1])

def possible(m,sid,project,query,period):
    if m['project']!=project:return False
    if HERE.search(query) and not OTHER.search(query) and sid!=m['id']:return False
    if OTHER.search(query) and sid==m['id']:return False
    return not period or dt.date.fromtimestamp(m['updated']/1000)>=period[0]

def recent(db,sid,project,q,prefs):
    if not prefs['recall']:return [],'off'
    if not prefs['history']:return [],'disabled'
    if not prefs['recent']:return [],'recentOff'
    period=when(q)
    todo=bool(re.search('没做完|待办|待完成|未完成|没完成',q))
    hits=[]
    limit=15 if not period else 180
    for m in db.list_chats():
        if not possible(m,sid,project,q,period):continue
        if m['id']==sid and not (HERE.search(q) or period):continue
        if limit<=0:break
        limit-=1
        digest=arc.live_digest(db,m)
        # Filter individual timestamps even in conversations spanning multiple days.
        parts=[p for p in digest['parts'] if valid_date(p['sent'],period)]
        if period and not parts:
            for p in arc.documents(db,m['id'],300):
                if valid_date(p['sent'],period):parts.append(p)
                if len(parts)>=3:break
            parts.reverse()
        if not parts:continue
        if todo:
            parts=[p for p in parts if arc.TODO.search(p['text']) and not arc.FINISH.search(p['text'])]
            if not parts or not digest['todo']:continue
        # One item per conversation, anchored at its latest eligible user text.
        p=parts[-1]
        text=' · '.join(r.excerpt(x['text'],'',78) for x in parts[-3:])
        hits.append(dict(id=m['id'],pos=p['pos'],text=text,sent=p['sent'],method='近期摘要'))
        if len(hits)>=5:break
    hits.sort(key=lambda h:h['sent'],reverse=True)
    return hits,'recent' if hits else 'miss'

def describe_recent(hits,q,reason,project):
    if reason=='recentOff':return '近期记忆已关闭。可以打开设置中的「近期会话」，或用「/查历史 关键词」查找原话。'
    if reason=='miss':return '这个范围内还没有找到对应的会话摘要。可以补充一个话题，或用「/查历史 关键词」核对原话。'
    if not hits:return r.describe_search([],reason,q,project)
    if RESUME.search(q) and not ACTIVITY.search(q) and len(hits)==1:return None
    def line(h):
        stamp=dt.datetime.fromtimestamp(h['sent']).strftime('%m月%d日 %H:%M') if h['sent'] else '旧会话'
        return '• '+stamp+'　'+h['text']
    ending='\n你想接着哪一项？' if len(hits)>1 and RESUME.search(q) else ''
    return '我找到了这些会话摘录，记录的是你提过的内容。\n'+'\n'.join(map(line,hits))+ending

def search(vault,sid,project,q,prefs,trace):
    """Lexical evidence first. Semantic matches are suggestions with a real source."""
    if not prefs['recall']:return [],'off'
    if not prefs['history']:return [],'disabled'
    if mem.sensitive(q) or arc.PRIVATE.search(q):return [],'sensitive'
    period=when(q)
    query=DATE.sub('',q) if period else q
    with vault.tx() as db:
        hits,why=r.history_hits(db,sid,project,query,period=period,exclude=arc.PRIVATE)
    if hits:
        for h in hits:h['method']='原文匹配'
        return hits,why
    if why=='empty' or not prefs['semantic'] or mem.INSTRUCTION.search(q):return [],why
    needle=r.subject(query)
    if not needle or needle in r.BROAD:return [],why
    try:
        vector=smart.encoder()(r.META_QUERY.sub('',q))
        results=neighbors(vault,sid,project,q,period,vector,trace)
    except Exception:
        trace['historyError']=True
        return [],why
    for item in results[:3]:
        if prefs['ai']:
            try:
                ok=smart.judge(CHECK,dict(问题=q,原话=item['text']))
                trace['historyJudged']=trace.get('historyJudged',0)+1
                if ok.get('相符') is not True:continue
                item['method']+=' · AI 核对'
            except Exception:
                trace['judgeError']=True
                return [],why
        elif item['similarity']<.66 or r.YESNO.search(q):continue
        return [item],'related'
    return [],why

def neighbors(vault,sid,project,q,period,vector,trace):
    with vault.tx() as db:
        source=[m for m in db.list_chats() if possible(m,sid,project,q,period)]
    start=time.monotonic()
    ranked=[];fallback=32;scanned=0;digest_count=0
    # Search summary and message vectors separately, then combine. A summary can
    # improve rank but cannot by itself establish that a message was sent.
    for m in source:
        if time.monotonic()-start>2.5 or scanned>=16000:
            trace['partialHistory']=True
            break
        chat=m['id']
        with vault.tx() as db:
            upto,_,d=arc.digest(db,chat)
            fresh=arc.extract(db,chat,upto,64,True)[0] if upto<m['size']-1 else []
        if fresh:d=arc.summary(d['parts']+fresh[::-1])
        ds=0.
        if d['text'] and not period:
            if d.get('v'):ds=float(vector@arc.vector(d['v']))
            elif fallback>0:
                ds=float(vector@smart.encoder()(d['text']));fallback-=1
            if ds:digest_count+=1
        def weigh(p):
            nonlocal fallback,scanned
            if not valid_date(p['sent'],period):return
            if p.get('v'):vs=float(vector@arc.vector(p['v']))
            elif fallback>0:
                vs=float(vector@smart.encoder()(p['text']));fallback-=1
            else:
                trace['partialHistory']=True
                return
            scanned+=1
            if vs<.52 and (ds<.62 or vs<.43):return
            score=.82*vs+.18*max(vs,ds)
            hit=dict(id=chat,pos=p['pos'],text=p['text'],similarity=round(vs,3),method='摘要＋消息语义' if ds>vs else '消息语义')
            heapq.heappush(ranked,(score,scanned,hit))
            if len(ranked)>8:heapq.heappop(ranked)
        for p in fresh:weigh(p)
        with vault.tx() as db:
            for p in arc.documents(db,chat,max(0,16000-scanned)):
                weigh(p)
                if time.monotonic()-start>2.5:
                    trace['partialHistory']=True
                    break
    trace.update(historyCompared=scanned,summaryCompared=digest_count)
    out=[];seen=set()
    for _,_,item in sorted(ranked,reverse=True):
        with vault.tx() as db:
            raw=arc.allowed(db.line(item['id'],item['pos']))
        if not raw or raw in seen:continue
        seen.add(raw)
        item['text']=r.excerpt(raw,r.subject(q),240)
        out.append(item)
    return out

def history(vault,sid,project,q,prefs,mode,trace):
    if mode=='recent':
        with vault.tx() as db:hits,reason=recent(db,sid,project,q,prefs)
        fixed=describe_recent(hits,q,reason,project)
    else:
        hits,reason=search(vault,sid,project,q,prefs,trace)
        if reason=='related':
            fixed='我找到一条意思相近的用户消息摘录，但不能仅凭相似度确定就是同一件事。\n「'+hits[0]['text']+'」\n你指的是这条吗？'
        elif not r.CONTINUE.search(q) or r.META_QUERY.match(q) or not hits:
            fixed=r.describe_search(hits,reason,q,project)
            if not r.META_QUERY.match(q):hits=hits[:1]
        else:fixed=None
    return fixed,hits,reason

def priorities(notes,pool):
    # Core is explicit. Project-specific overrides take precedence within a slot.
    core=sorted((x for x in pool if x.get('core')),key=lambda n:(bool(n['project']),n['updated']),reverse=True)
    out=[];seen=set()
    for n in core+notes:
        key=n.get('slot') or n['id']
        if key in seen:continue
        seen.add(key);out.append(n)
    return out

def fit(notes,hits,data,trace):
    """Bound injected memory by the real local tokenizer, never cut a fact in half."""
    import xq_chat as chat
    lengths={}
    def cost(x):
        s=x['text']
        if s not in lengths:lengths[s]=len(chat.tok(json.dumps(s,ensure_ascii=False)))+3
        return lengths[s]
    total=chat.capacity()
    reserved=min(int(data.get('max_out',4096)),8192)
    # Count fresh text, image budget and dialogue separately. Let the normal 80%
    # compressor handle the old turns; avoid sacrificing output to optional data.
    h=data.get('history',[])
    prompt=data.get('text','')
    available=max(0,total-reserved-700)
    if h or data.get('summary') or prompt:
        available-=len(chat.tok(prompt[:64000]+data.get('summary','')+''.join(m['content'] for m in h)))+len(h)*7
    if data.get('files') or data.get('images'):
        available-=sum(min(11500,len(f.get('text',''))) for f in data.get('files',[]))+550*len(data.get('images',[]))
    left=max(0,min(3300,available))
    if h and available<800:left=800
    budgets={'核心':800,'长期':800,'历史':1000 if trace.get('check')=='recent' else 1200,'洞察':500}
    used=collections.Counter()
    keep=[];sources=[]
    def take(x,layer,target):
        nonlocal left
        if left<4 or used[layer]>=budgets[layer]-3 or len(target)>=32:
            trace['trimmed']=True
            return
        n=cost(x)
        if n>left or used[layer]+n>budgets[layer]:
            trace['trimmed']=True
            return
        target.append(x)
        left-=n;used[layer]+=n
    for n in notes:
        if n.get('core'):take(n,'核心',keep)
    for h in hits:take(h,'历史',sources)
    for n in notes:
        if not n.get('core'):take(n,'洞察' if n.get('origin')=='insight' else '长期',keep)
    trace['budget']=dict(used)
    return keep,sources

def references(notes,hits,trace):
    trace['notes']=[dict(id=n['id'],rev=n['rev']) for n in notes]
    trace['hits']=[{k:h[k] for k in ('id','pos','method','similarity') if k in h} for h in hits]
    methods=trace.setdefault('methods',{})
    for n in notes:
        if n.get('core'):methods[n['id']]='核心记忆'
        elif n.get('origin')=='insight':methods[n['id']]='已确认洞察'
        elif n['id'] not in methods:methods[n['id']]='固定' if n['pinned'] else '关键词'
    trace['methods']={n['id']:methods[n['id']] for n in notes}
